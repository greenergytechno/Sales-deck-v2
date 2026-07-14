"""
etl_engine.py
-------------
Core ETL engine.  Reads the YAML config, opens any Excel file,
auto-detects sheets and headers, transforms data, and loads to DB.

Usage
-----
    engine = ETLEngine.from_config("etl_config.yaml")
    engine.run("/path/to/new_file.xlsx")
"""

from __future__ import annotations
import logging
import os
import time
from pathlib import Path
from typing import Any, Optional

import openpyxl
import yaml

from sheet_detector import find_sheet, find_header_row, resolve_columns, sheet_to_dataframe
from transformer import transform_dataframe
from db_loader import (
    get_engine,
    load_dataframe,
    load_split_targets,
    refresh_materialised_views,
    log_etl_run,
    log_etl_errors,
    create_auto_table,
    log_drift,
    sanitize_ident,
    table_exists,
)
import json

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Config loader
# ---------------------------------------------------------------------------

def load_config(config_path: str) -> dict:
    """Load YAML config, expanding environment variables."""
    with open(config_path, "r", encoding="utf-8") as f:
        raw = f.read()

    # Expand ${ENV_VAR} placeholders
    import re
    def replace_env(match):
        var = match.group(1)
        value = os.environ.get(var, "")
        if not value:
            logger.warning("Environment variable '%s' is not set", var)
        return value

    expanded = re.sub(r"\$\{(\w+)\}", replace_env, raw)
    return yaml.safe_load(expanded)


# ---------------------------------------------------------------------------
# ETL Engine
# ---------------------------------------------------------------------------

class ETLEngine:

    def __init__(self, config: dict):
        self.config = config
        self.db_cfg = config["database"]
        self.engine = get_engine(
            self.db_cfg["url"],
            pool_size=self.db_cfg.get("pool_size", 5),
            connect_timeout=self.db_cfg.get("connect_timeout", 10),
        )
        self.schema = self.db_cfg.get("schema", "public")
        self.sheets_cfg: list[dict] = config.get("sheets", [])

        # Self-healing: merge previously-learned aliases onto the config and open
        # the schema registry. Entirely optional and best-effort — a failure here
        # must never stop a normal load.
        self.sh_cfg: dict = config.get("self_healing", {}) or {}
        self.sh_enabled: bool = bool(self.sh_cfg.get("enabled", True))
        self.sh_registry = self.sh_state_dir = self.sh_overlay = None
        if self.sh_enabled:
            try:
                from self_healing_hook import setup_self_healing
                self.sh_registry, self.sh_state_dir, self.sh_overlay = setup_self_healing(
                    self.config, self.sh_cfg
                )
            except Exception as e:
                logger.warning("Self-healing disabled (setup failed): %s", e)
                self.sh_enabled = False

    @classmethod
    def from_config(cls, config_path: str) -> "ETLEngine":
        config = load_config(config_path)
        return cls(config)

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    def run(self, file_path: str, progress=None) -> dict[str, Any]:
        """
        Process a single Excel file.
        Returns a summary dict of results per sheet.

        `progress` (optional) is a callback progress(done, total, stage) invoked
        after each sheet and at completion, so a UI can show how far the refresh
        has got. It is best-effort — any error in the callback is swallowed.
        """
        file_path = str(Path(file_path).resolve())
        logger.info("Starting ETL run for: %s", file_path)

        # total stages = enabled configured sheets + 1 (auto-discovery + view refresh)
        total = sum(1 for c in self.sheets_cfg if c.get("enabled", True)) + 1
        done = 0

        def _emit(stage: str) -> None:
            if progress:
                try:
                    progress(done, total, stage)
                except Exception:                    # never let UI progress break the ETL
                    pass

        _emit("starting")

        try:
            wb = openpyxl.load_workbook(file_path, data_only=True, read_only=False)
        except Exception as e:
            logger.error("Cannot open file '%s': %s", file_path, e)
            return {"error": str(e)}

        summary: dict[str, Any] = {"file": file_path, "sheets": {}}

        for sheet_cfg in self.sheets_cfg:
            if not sheet_cfg.get("enabled", True):
                logger.info("Sheet '%s' disabled in config — skipping", sheet_cfg["id"])
                continue

            sheet_result = self._process_sheet(wb, file_path, sheet_cfg)
            summary["sheets"][sheet_cfg["id"]] = sheet_result
            done += 1
            _emit(str(sheet_cfg.get("id", "sheet")))

        # Self-healing: pick up any sheet that isn't in the config at all.
        try:
            summary["auto_sheets"] = self._auto_discover(wb)
        except Exception as e:
            logger.warning("Auto-discovery failed: %s", e)
            summary["auto_sheets"] = {}

        # Refresh materialised views once after all sheets loaded
        try:
            refresh_materialised_views(self.engine, self.schema)
        except Exception as e:
            logger.warning("MV refresh failed: %s", e)

        done = total
        _emit("done")
        logger.info("ETL run complete: %s", summary)
        return summary

    # ------------------------------------------------------------------
    # Self-healing: auto-discover & load sheets not present in the config
    # ------------------------------------------------------------------

    def _configured_sheet_names(self) -> set[str]:
        names: set[str] = set()
        for cfg in self.sheets_cfg:
            names.add(str(cfg.get("sheet_name", "")).strip().lower())
            for a in cfg.get("sheet_name_aliases", []) or []:
                names.add(str(a).strip().lower())
        return names

    def _auto_discover(self, wb: openpyxl.Workbook) -> dict:
        configured = self._configured_sheet_names()
        results: dict[str, Any] = {}
        for sheet_name in wb.sheetnames:
            if sheet_name.strip().lower() in configured:
                continue
            results[sheet_name] = self._load_generic_sheet(wb[sheet_name], sheet_name)
        return results

    def _load_generic_sheet(self, ws, sheet_name: str) -> dict:
        """Load an unknown sheet generically — header auto-detected, all columns
        as TEXT, full row kept as raw_source. Never breaks the run."""
        try:
            header_idx = find_header_row(ws, strategy="first_nonempty", search_rows=20, fallback_row=0)
            df = sheet_to_dataframe(ws, header_row_idx=header_idx)
            if df.empty:
                return {"status": "SKIPPED", "reason": "no data"}

            # Sanitise column names → unique SQL identifiers.
            seen: dict[str, int] = {}
            new_cols = []
            for c in df.columns:
                base = sanitize_ident(c)
                if base in seen:
                    seen[base] += 1
                    base = f"{base}_{seen[base]}"
                else:
                    seen[base] = 0
                new_cols.append(base)
            # NaN/Inf are valid in json.dumps output but rejected by Postgres
            # JSONB — null them so raw_source never aborts an auto-load.
            def _json_safe(v):
                if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
                    return None
                return v
            raw_records = [json.dumps({str(k): _json_safe(v) for k, v in r.items()}, default=str)
                           for _, r in df.iterrows()]
            df.columns = new_cols
            df["raw_source"] = raw_records

            table = "auto_" + sanitize_ident(sheet_name)
            from sqlalchemy import text as _text
            with self.engine.begin() as conn:
                existed = table_exists(conn, table, self.schema)
                create_auto_table(conn, table, df.drop(columns=["raw_source"]), self.schema)
                # Full refresh each run → idempotent for generic sheets.
                conn.execute(_text(f'TRUNCATE {self.schema}."{table}"'))

            counts = load_dataframe(
                self.engine, df, table=table, dedup_key=[],
                on_conflict="insert_new", schema=self.schema, auto_add=True,
            )
            if not existed:
                log_drift(self.engine, sheet_name, table, "new_sheet",
                          f"Auto-loaded {counts.get('inserted',0)} rows, {len(new_cols)} columns",
                          self.schema)
            logger.info("Auto-loaded sheet '%s' → %s (%d rows)", sheet_name, table, counts.get("inserted", 0))
            return {"status": "SUCCESS", "table": table, "rows_inserted": counts.get("inserted", 0)}
        except Exception as e:
            logger.error("Auto-load failed for sheet '%s': %s", sheet_name, e)
            return {"status": "FAILED", "error": str(e)}

    # ------------------------------------------------------------------
    # Process one sheet
    # ------------------------------------------------------------------

    def _process_sheet(self, wb: openpyxl.Workbook, file_path: str, sheet_cfg: dict) -> dict:
        start_time = time.perf_counter()
        sheet_id = sheet_cfg["id"]
        logger.info("Processing sheet: %s", sheet_id)

        # 1. Find the worksheet
        ws = find_sheet(
            wb,
            sheet_cfg["sheet_name"],
            sheet_cfg.get("sheet_name_aliases", []),
        )
        if ws is None:
            msg = f"Sheet '{sheet_cfg['sheet_name']}' not found in workbook"
            logger.error(msg)
            return {"status": "SKIPPED", "reason": msg}

        # 1b. Self-heal: detect schema drift, learn renamed columns, add new
        #     columns, quarantine breaking changes — and adapt THIS run's column
        #     config in place so renamed columns still resolve. Best-effort.
        drift_summary = None
        if self.sh_enabled and self.sh_registry is not None:
            try:
                from self_healing_hook import apply_self_healing
                drift_summary = apply_self_healing(
                    ws, sheet_cfg,
                    registry=self.sh_registry,
                    state_dir=self.sh_state_dir,
                    overlay_path=self.sh_overlay,
                    db_url=self.db_cfg.get("url"),
                )
                if drift_summary and drift_summary.get("drift_count"):
                    logger.info("Self-healing on '%s': %s", sheet_id, drift_summary)
                    log_drift(
                        self.engine, ws.title, sheet_id, "self_healing",
                        f"drift={drift_summary['drift_count']} "
                        f"aliases_learned={drift_summary.get('aliases_learned', 0)} "
                        f"columns_added={drift_summary.get('columns_added', 0)} "
                        f"quarantined={drift_summary.get('quarantined', 0)}",
                        self.schema,
                    )
            except Exception as e:
                logger.warning("Self-healing skipped for sheet '%s': %s", sheet_id, e)

        # 2. Detect header row
        hd = sheet_cfg.get("header_detection", {})
        header_row_idx = find_header_row(
            ws,
            strategy=hd.get("strategy", "keyword"),
            keyword=hd.get("keyword"),
            search_rows=hd.get("search_rows", 15),
            fallback_row=hd.get("fallback_row", 0),
        )

        # 3. Load into DataFrame
        df = sheet_to_dataframe(
            ws,
            header_row_idx=header_row_idx,
            skip_rows_after_header=sheet_cfg.get("skip_rows_after_header", 0),
            skip_if_empty_columns=sheet_cfg.get("skip_if_empty_columns"),
            stop_on_keyword=sheet_cfg.get("stop_on_keyword"),
        )

        if df.empty:
            return {"status": "SKIPPED", "reason": "No data rows found"}

        rows_read = len(df)

        # 4. Resolve column positions (flexible — by name, not index)
        col_mapping = resolve_columns(list(df.columns), sheet_cfg.get("columns", []))

        # 5. Transform (rename + type cast + derived columns)
        try:
            transformed = transform_dataframe(
                df,
                column_configs=sheet_cfg.get("columns", []),
                col_mapping=col_mapping,
                derived_configs=sheet_cfg.get("derived_columns", []),
            )
        except Exception as e:
            logger.error("Transform failed for sheet '%s': %s", sheet_id, e)
            self._write_audit(file_path, ws.title, sheet_id, rows_read, 0, 0, 0,
                              "FAILED", str(e), time.perf_counter() - start_time)
            return {"status": "FAILED", "error": str(e)}

        # 6. Load to DB
        counts = {"inserted": 0, "updated": 0, "skipped": 0}
        try:
            split_targets = sheet_cfg.get("split_targets")
            if split_targets:
                # SALE DATA: header + lines split
                results = load_split_targets(
                    self.engine, transformed, split_targets, self.schema
                )
                counts["inserted"] = sum(r.get("inserted", 0) for r in results.values())
                counts["updated"] = sum(r.get("updated", 0) for r in results.values())
            else:
                target = sheet_cfg.get("target", {})
                counts = load_dataframe(
                    self.engine,
                    transformed,
                    table=target["table"],
                    dedup_key=target.get("dedup_key", []),
                    on_conflict=target.get("on_conflict", "update"),
                    schema=self.schema,
                )

            status = "SUCCESS"
            error_msg = None

        except Exception as e:
            logger.error("DB load failed for sheet '%s': %s", sheet_id, e)
            status = "FAILED"
            error_msg = str(e)

        duration = time.perf_counter() - start_time
        self._write_audit(
            file_path, ws.title,
            (sheet_cfg.get("split_targets", {}) or sheet_cfg.get("target", {})),
            rows_read,
            counts.get("inserted", 0),
            counts.get("updated", 0),
            counts.get("skipped", 0),
            status, error_msg, duration,
        )

        return {
            "status": status,
            "rows_read": rows_read,
            "rows_inserted": counts.get("inserted", 0),
            "rows_updated": counts.get("updated", 0),
            "duration_sec": round(duration, 2),
            "self_healing": drift_summary,
        }

    def _write_audit(self, file_path, sheet_name, target, rows_read,
                     inserted, updated, skipped, status, error_msg, duration):
        try:
            if isinstance(target, str):
                table_name = target
            elif isinstance(target, dict) and "table" in target:
                table_name = target["table"]
            elif isinstance(target, dict) and "header" in target:
                # split_targets — name it after both destination tables
                h = (target.get("header") or {}).get("table", "header")
                ln = (target.get("lines") or {}).get("table", "lines")
                table_name = f"{h}+{ln}"
            else:
                table_name = str(target)
            table_name = table_name[:100]   # column is VARCHAR(100)
            log_etl_run(
                self.engine,
                source_file=file_path,
                sheet_name=sheet_name,
                target_table=table_name,
                rows_read=rows_read,
                rows_inserted=inserted,
                rows_updated=updated,
                rows_skipped=skipped,
                status=status,
                error_message=error_msg,
                run_duration_sec=duration,
                schema=self.schema,
            )
        except Exception as e:
            logger.warning("Could not write ETL audit log: %s", e)
