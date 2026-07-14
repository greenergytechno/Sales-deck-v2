"""
drift_healer.py
---------------
Applies the autonomous decisions from drift_detector — this is the step that
makes the pipeline actually *self*-healing instead of merely drift-aware.

Decision -> action
------------------
  AUTO_HEAL (rename)   learn the new column name as an alias, written to a
                       `learned_aliases.json` OVERLAY that the ETL merges on top
                       of etl_config.yaml at load time. The overlay is used (not
                       a rewrite of the YAML) so the hand-written config and its
                       comments are never clobbered, and learned knowledge is
                       auditable in one place.
  AUTO_HEAL (sheet)    learn a renamed sheet name as a sheet alias.
  AUTO_ADD_COLUMN      emit a nullable `ALTER TABLE ... ADD COLUMN` migration
                       (executed if DB_URL is set, otherwise written to a .sql
                       file). Additive + reversible, so it is safe to auto-apply.
  QUARANTINE           record the unresolved drift in `quarantine_log.json` for
                       human review; the good sheets/columns still load.

After healing, the caller re-registers the accepted shape as the new baseline so
the same drift is not re-flagged next run. Quarantined items stay open in the log.

Everything is idempotent and reversible: the overlay and migrations are additive,
and the quarantine log is append-only.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import re
from typing import Optional

logger = logging.getLogger(__name__)

# Map a profiled dtype to a conservative, nullable PostgreSQL column type.
_PG_TYPE = {
    "integer": "BIGINT",
    "numeric": "NUMERIC",
    "date": "DATE",
    "boolean": "BOOLEAN",
    "text": "TEXT",
    "empty": "TEXT",
}


def _slug(name: str) -> str:
    """Turn an Excel header into a safe snake_case column identifier."""
    s = re.sub(r"[^0-9a-zA-Z]+", "_", str(name).strip().lower()).strip("_")
    return s or "unnamed_column"


def _load_json(path: str, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def _save_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def learn_alias(overlay_path: str, sheet_id: str, old_name: str, new_name: str,
                *, kind: str = "column") -> None:
    """Append a learned alias to the overlay (merged onto etl_config at load)."""
    overlay = _load_json(overlay_path, {})
    entry = overlay.setdefault(sheet_id, {"column_aliases": {}, "sheet_aliases": []})
    if kind == "sheet":
        if new_name not in entry["sheet_aliases"]:
            entry["sheet_aliases"].append(new_name)
    else:
        aliases = entry["column_aliases"].setdefault(old_name, [])
        if new_name not in aliases:
            aliases.append(new_name)
    _save_json(overlay_path, overlay)


def emit_migration(migrations_dir: str, table: str, column: str, dtype: str,
                   *, db_url: Optional[str] = None) -> str:
    """Write a nullable ADD COLUMN migration; execute it too if db_url is set."""
    col = _slug(column)
    pg_type = _PG_TYPE.get(dtype, "TEXT")
    stmt = f'ALTER TABLE {table} ADD COLUMN IF NOT EXISTS "{col}" {pg_type};'

    os.makedirs(migrations_dir, exist_ok=True)
    path = os.path.join(migrations_dir, "auto_add_columns.sql")
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"-- {datetime.date.today()}  new column '{column}' ({dtype}) on {table}\n{stmt}\n")

    if db_url:
        try:
            from sqlalchemy import create_engine, text
            eng = create_engine(db_url)
            with eng.begin() as conn:
                conn.execute(text(stmt))
            logger.info("Executed migration: %s", stmt)
        except Exception as e:                       # never let a live-DB failure crash ingestion
            logger.warning("Migration written but not executed (%s): %s", e, stmt)
    return stmt


def quarantine(log_path: str, sheet_id: str, kind: str, detail: str, action: str) -> None:
    """Append an unresolved drift for human review (append-only audit)."""
    log = _load_json(log_path, [])
    log.append({
        "logged_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "sheet_id": sheet_id,
        "kind": kind,
        "detail": detail,
        "suggested_action": action,
        "status": "OPEN",
    })
    _save_json(log_path, log)


def heal(sheet_id: str, table: str, drifts: list, out_dir: str,
         *, db_url: Optional[str] = None) -> dict:
    """
    Apply every drift's decision and return a summary of actions taken.

    out_dir holds the self-healing state: learned_aliases.json, the migrations/
    folder, and quarantine_log.json.
    """
    overlay_path = os.path.join(out_dir, "learned_aliases.json")
    migrations_dir = os.path.join(out_dir, "migrations")
    quarantine_path = os.path.join(out_dir, "quarantine_log.json")

    actions = {"aliases_learned": [], "columns_added": [], "quarantined": [], "noop": []}

    for d in drifts:
        if d.decision == "AUTO_HEAL" and d.kind == "COLUMN_RENAMED":
            learn_alias(overlay_path, sheet_id, d.meta["old"], d.meta["new"])
            actions["aliases_learned"].append(f"{d.meta['old']} → {d.meta['new']}")

        elif d.decision == "AUTO_HEAL" and d.kind == "SHEET_RENAMED":
            learn_alias(overlay_path, sheet_id, "", d.detail, kind="sheet")
            actions["aliases_learned"].append(f"sheet alias: {d.detail}")

        elif d.decision == "AUTO_ADD_COLUMN":
            stmt = emit_migration(migrations_dir, table, d.meta["column"], d.meta["dtype"], db_url=db_url)
            actions["columns_added"].append(stmt)

        elif d.decision == "QUARANTINE":
            quarantine(quarantine_path, sheet_id, d.kind, d.detail, d.action)
            actions["quarantined"].append(d.detail)

        else:  # AUTO_HEAL for reorder / header move / type widening — nothing to apply
            actions["noop"].append(d.kind)

    return actions
