"""
db_loader.py
------------
Handles all database operations: upsert, insert-only, and
post-load tasks (materialised view refresh, audit logging).
"""

from __future__ import annotations
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Engine factory
# ---------------------------------------------------------------------------

def get_engine(db_url: str, pool_size: int = 5, connect_timeout: int = 10) -> Engine:
    return create_engine(
        db_url,
        pool_size=pool_size,
        pool_timeout=connect_timeout,
        pool_pre_ping=True,
        echo=False,
    )


# ---------------------------------------------------------------------------
# Schema introspection / self-healing helpers
# ---------------------------------------------------------------------------

import re as _re


def get_table_columns(conn, table: str, schema: str = "public") -> set[str]:
    """Return the set of column names that currently exist on a table."""
    rows = conn.execute(text("""
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = :s AND table_name = :t
    """), {"s": schema, "t": table}).scalars().all()
    return set(rows)


def table_exists(conn, table: str, schema: str = "public") -> bool:
    return bool(conn.execute(text("""
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = :s AND table_name = :t
    """), {"s": schema, "t": table}).first())


def sanitize_ident(name: str) -> str:
    """Make an arbitrary sheet/column name a safe lower_snake_case SQL identifier."""
    s = _re.sub(r"[^0-9a-zA-Z]+", "_", str(name).strip().lower()).strip("_")
    if not s:
        s = "col"
    if s[0].isdigit():
        s = "c_" + s
    return s[:60]


def add_missing_columns(conn, table: str, df: pd.DataFrame, schema: str = "public") -> list[str]:
    """
    ALTER TABLE … ADD COLUMN (TEXT) for any DataFrame column not yet on the table.
    TEXT is used so no value can ever fail to insert. Returns the names added.
    """
    existing = get_table_columns(conn, table, schema)
    added = []
    for col in df.columns:
        if col not in existing:
            conn.execute(text(f'ALTER TABLE {schema}."{table}" ADD COLUMN IF NOT EXISTS "{col}" TEXT'))
            added.append(col)
    return added


def create_auto_table(conn, table: str, df: pd.DataFrame, schema: str = "public") -> None:
    """
    Create a generic table for an auto-discovered sheet: an id, every DataFrame
    column as TEXT (so nothing can fail to load), plus raw_source + loaded_at.
    """
    cols = ", ".join(f'"{c}" TEXT' for c in df.columns)
    conn.execute(text(f"""
        CREATE TABLE IF NOT EXISTS {schema}."{table}" (
            id BIGSERIAL PRIMARY KEY,
            {cols}{',' if cols else ''}
            raw_source JSONB,
            loaded_at TIMESTAMPTZ DEFAULT NOW()
        )
    """))


def log_drift(engine: Engine, sheet_name: str, table_name: str,
              drift_type: str, detail: str, schema: str = "public") -> None:
    """Record a detected schema change. Never raises (drift logging is best-effort)."""
    try:
        with engine.begin() as conn:
            conn.execute(text(f"""
                INSERT INTO {schema}.etl_schema_drift (sheet_name, table_name, drift_type, detail)
                VALUES (:sheet, :table, :type, :detail)
            """), {"sheet": sheet_name, "table": table_name, "type": drift_type, "detail": detail})
    except Exception as e:
        logger.warning("Could not log schema drift (%s/%s): %s", sheet_name, drift_type, e)


# ---------------------------------------------------------------------------
# Core upsert / insert
# ---------------------------------------------------------------------------

def load_dataframe(
    engine: Engine,
    df: pd.DataFrame,
    table: str,
    dedup_key: list[str],
    on_conflict: str = "update",    # "update" | "nothing" | "insert_new"
    schema: str = "public",
    raw_rows: Optional[list[dict]] = None,   # original rows for raw_source JSONB
    auto_add: bool = False,                  # ALTER TABLE to absorb new columns
) -> dict[str, int]:
    """
    Load a DataFrame into a PostgreSQL table.

    Self-healing: columns the target table does not have are dropped (not fatal)
    unless `auto_add` is set, in which case they are added as TEXT. This means a
    sheet gaining or losing a column never breaks the load.

    on_conflict
    -----------
    update      : INSERT … ON CONFLICT (key) DO UPDATE SET …
    nothing     : INSERT … ON CONFLICT DO NOTHING
    insert_new  : plain INSERT — always adds a new row (snapshot tables)
    """
    if df.empty:
        logger.warning("Empty DataFrame for table '%s' — nothing to load", table)
        return {"inserted": 0, "updated": 0, "skipped": 0}

    df = df.copy()

    # Attach raw_source JSON if raw rows provided (NaN/Inf → null: Postgres
    # JSONB rejects them even though json.dumps emits them).
    if raw_rows and len(raw_rows) == len(df):
        def _json_safe(v):
            if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
                return None
            return v
        df["raw_source"] = [
            json.dumps({k: _json_safe(v) for k, v in r.items()}, default=str)
            for r in raw_rows
        ]

    df = _sanitise_df(df)
    counts = {"inserted": 0, "updated": 0, "skipped": 0}

    with engine.begin() as conn:
        if auto_add:
            add_missing_columns(conn, table, df, schema)

        # Self-heal: a workbook can introduce an item group the reference table
        # has never seen (e.g. "Maize"); seed it so the FK never aborts a load.
        if "item_group_name" in df.columns:
            groups = {str(g).strip() for g in df["item_group_name"].dropna().unique() if str(g).strip()}
            for g in sorted(groups):
                conn.execute(
                    text(f'INSERT INTO {schema}.item_groups (item_group_name) '
                         'VALUES (:g) ON CONFLICT (item_group_name) DO NOTHING'),
                    {"g": g},
                )

        # Align with the table: only write columns that actually exist.
        existing = get_table_columns(conn, table, schema)
        keep = [c for c in df.columns if c in existing]
        dropped = [c for c in df.columns if c not in existing]
        if dropped:
            logger.info("Table '%s': %d column(s) not in table, skipped: %s",
                        table, len(dropped), dropped)
        if not keep:
            logger.warning("Table '%s': no matching columns to load", table)
            return counts
        df = df[keep]

        dk = [k for k in dedup_key if k in keep]
        if on_conflict == "replace":
            # Current-snapshot tables: wipe and reload so the table always mirrors
            # the latest workbook exactly — idempotent, no stale or duplicate rows.
            conn.execute(text(f'TRUNCATE {schema}."{table}"'))
            df.to_sql(table, conn, schema=schema, if_exists="append", index=False, method="multi", chunksize=500)
            counts["inserted"] = len(df)
        elif on_conflict == "insert_new" or not dk:
            # Snapshot-history tables: keep one snapshot per date. Re-running the
            # ETL on the same day replaces that day's snapshot instead of stacking
            # a second copy (which doubled the "latest snapshot" panels).
            if "snapshot_date" in existing:
                if "snapshot_date" in df.columns:
                    snap_dates = [pd.Timestamp(d).date() for d in df["snapshot_date"].dropna().unique()]
                else:
                    # Column is filled by the DB default (CURRENT_DATE) on insert.
                    snap_dates = [datetime.now(timezone.utc).astimezone().date()]
                if snap_dates:
                    conn.execute(
                        text(f'DELETE FROM {schema}."{table}" WHERE snapshot_date = ANY(:d)'),
                        {"d": list(snap_dates)},
                    )
            df.to_sql(table, conn, schema=schema, if_exists="append", index=False, method="multi", chunksize=500)
            counts["inserted"] = len(df)
        elif on_conflict in ("update", "nothing"):
            counts = _upsert(conn, df, table, schema, dk, on_conflict)

    logger.info(
        "Table '%s': inserted=%d updated=%d skipped=%d",
        table, counts["inserted"], counts["updated"], counts["skipped"],
    )
    return counts


def _upsert(conn, df: pd.DataFrame, table: str, schema: str, dedup_key: list[str], on_conflict: str) -> dict:
    """
    Chunked upsert via PostgreSQL INSERT … ON CONFLICT.
    Uses a temp table to batch the operation efficiently.
    """
    temp_table = f"_etl_tmp_{table}"
    full_table = f"{schema}.{table}"

    # Dedup the batch on the conflict key so a single INSERT can't try to UPDATE
    # the same target row twice (ON CONFLICT … DO UPDATE limitation).
    dk = [k for k in dedup_key if k in df.columns]
    if dk:
        df = df.drop_duplicates(subset=dk, keep="last")

    # Write to temp table
    df.to_sql(temp_table, conn, schema=schema, if_exists="replace", index=False, method="multi", chunksize=500)

    columns = list(df.columns)
    non_key_cols = [c for c in columns if c not in dedup_key]
    col_list = ", ".join(f'"{c}"' for c in columns)
    key_list = ", ".join(f'"{k}"' for k in dedup_key)

    if on_conflict == "update" and non_key_cols:
        update_clause = ", ".join(f'"{c}" = EXCLUDED."{c}"' for c in non_key_cols)
        sql = f"""
            INSERT INTO {full_table} ({col_list})
            SELECT {col_list} FROM {schema}."{temp_table}"
            ON CONFLICT ({key_list})
            DO UPDATE SET {update_clause}
        """
    else:
        sql = f"""
            INSERT INTO {full_table} ({col_list})
            SELECT {col_list} FROM {schema}."{temp_table}"
            ON CONFLICT ({key_list}) DO NOTHING
        """

    result = conn.execute(text(sql))
    conn.execute(text(f'DROP TABLE IF EXISTS {schema}."{temp_table}"'))

    # rowcount reflects rows actually written (inserts + updates)
    return {"inserted": result.rowcount, "updated": 0, "skipped": 0}


def _sanitise_df(df: pd.DataFrame) -> pd.DataFrame:
    """Replace NaN/NaT/inf with None for clean DB insertion."""
    import numpy as np
    return df.where(pd.notna(df), other=None).replace({np.inf: None, -np.inf: None})


# ---------------------------------------------------------------------------
# Split-target loader (sales_invoices → header + lines)
# ---------------------------------------------------------------------------

def load_split_targets(
    engine: Engine,
    df: pd.DataFrame,
    split_targets: dict,
    schema: str = "public",
) -> dict[str, dict]:
    """
    For SALE DATA which splits into sales_invoices (header) + sales_invoice_lines (lines).
    1. Upsert headers → get back id mapping
    2. Attach invoice_id to each line row
    3. Upsert lines
    """
    results: dict[str, dict] = {}
    header_cfg = split_targets["header"]
    lines_cfg = split_targets["lines"]

    # --- HEADER ---
    header_cols = [c for c in header_cfg["columns"] if c in df.columns]
    header_df = df[header_cols].drop_duplicates(subset=header_cfg["dedup_key"])

    results["header"] = load_dataframe(
        engine, header_df,
        table=header_cfg["table"],
        dedup_key=header_cfg["dedup_key"],
        on_conflict=header_cfg.get("on_conflict", "update"),
        schema=schema,
    )

    # Fetch the invoice id mapping: (invoice_number, fiscal_year) → id,
    # so each line can be linked back to its just-upserted header row.
    join_keys = lines_cfg["join_key"]
    key_cols = ", ".join(f'"{k}"' for k in join_keys)
    with engine.connect() as conn:
        id_rows = conn.execute(
            text(f'SELECT id, {key_cols} FROM {schema}.{header_cfg["table"]}')
        ).mappings().all()

    id_map = {tuple(str(r[k]) for k in join_keys): r["id"] for r in id_rows}

    # --- LINES ---
    lines_cols = [c for c in lines_cfg["columns"] if c in df.columns]
    lines_df = df[lines_cols + join_keys].copy()
    lines_df["invoice_id"] = lines_df.apply(
        lambda row: id_map.get(tuple(str(row[k]) for k in join_keys)), axis=1
    )
    lines_df = lines_df.dropna(subset=["invoice_id"])

    # Drop the linking keys, but KEEP fiscal_year — it's a real NOT NULL column
    # on the lines table (carried for fast partitioned joins).
    drop_keys = [k for k in join_keys if k != "fiscal_year"]
    lines_df = lines_df.drop(columns=drop_keys, errors="ignore")

    # De-duplicate on the upsert key so a single statement can't try to update
    # the same target row twice (ON CONFLICT … DO UPDATE limitation).
    dedup_cols = [c for c in lines_cfg.get("dedup_key", []) if c in lines_df.columns]
    if dedup_cols:
        lines_df = lines_df.drop_duplicates(subset=dedup_cols, keep="last")

    results["lines"] = load_dataframe(
        engine, lines_df,
        table=lines_cfg["table"],
        dedup_key=lines_cfg["dedup_key"],
        on_conflict=lines_cfg.get("on_conflict", "update"),
        schema=schema,
    )

    return results


# ---------------------------------------------------------------------------
# Post-load tasks
# ---------------------------------------------------------------------------

MATERIALISED_VIEWS = [
    "mv_monthly_sales",
    "mv_customer_revenue",
    "mv_omc_aging",
]


def refresh_materialised_views(engine: Engine, schema: str = "public") -> None:
    """Refresh all materialised views concurrently after a successful load."""
    with engine.begin() as conn:
        for mv in MATERIALISED_VIEWS:
            try:
                conn.execute(text(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {schema}.{mv}"))
                logger.info("Refreshed MV: %s", mv)
            except SQLAlchemyError as e:
                logger.warning("Could not refresh MV %s: %s", mv, e)


# ---------------------------------------------------------------------------
# ETL audit logging
# ---------------------------------------------------------------------------

def log_etl_run(
    engine: Engine,
    source_file: str,
    sheet_name: str,
    target_table: str,
    rows_read: int,
    rows_inserted: int,
    rows_updated: int,
    rows_skipped: int,
    status: str,
    error_message: Optional[str],
    run_duration_sec: float,
    schema: str = "public",
) -> int:
    """Insert a row into etl_runs and return the new run id."""
    sql = text(f"""
        INSERT INTO {schema}.etl_runs
            (source_file, sheet_name, target_table, rows_read,
             rows_inserted, rows_updated, rows_skipped,
             status, error_message, run_duration_sec)
        VALUES
            (:source_file, :sheet_name, :target_table, :rows_read,
             :rows_inserted, :rows_updated, :rows_skipped,
             :status, :error_message, :run_duration_sec)
        RETURNING id
    """)
    with engine.begin() as conn:
        row = conn.execute(sql, {
            "source_file": source_file,
            "sheet_name": sheet_name,
            "target_table": target_table,
            "rows_read": rows_read,
            "rows_inserted": rows_inserted,
            "rows_updated": rows_updated,
            "rows_skipped": rows_skipped,
            "status": status,
            "error_message": error_message,
            "run_duration_sec": round(run_duration_sec, 2),
        }).fetchone()
    return row[0] if row else -1


def log_etl_errors(
    engine: Engine,
    etl_run_id: int,
    errors: list[dict],
    schema: str = "public",
) -> None:
    if not errors:
        return
    with engine.begin() as conn:
        for err in errors:
            conn.execute(
                text(f"""
                    INSERT INTO {schema}.etl_errors (etl_run_id, row_number, raw_data, error_message)
                    VALUES (:run_id, :row_number, :raw_data, :error_message)
                """),
                {
                    "run_id": etl_run_id,
                    "row_number": err.get("row_number"),
                    "raw_data": json.dumps(err.get("raw_data", {}), default=str),
                    "error_message": err.get("error_message", ""),
                }
            )
