"""
explorer.py
-----------
Generic "Data Explorer" — lists every table the ETL has produced (curated +
auto-discovered) and lets the dashboard browse any of them, plus the schema-drift
feed. This is what makes "everything is displayed": a brand-new sheet that the
self-healing ETL auto-loads into an `auto_*` table shows up here with no code change.

Read-only: table names are validated against the catalogue before querying, so a
name can never be injected into SQL.
"""

from __future__ import annotations

import datetime
import decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

# Internal/plumbing tables hidden from the explorer by default.
_HIDDEN = {"etl_errors"}


def _norm(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    return v


def list_tables(engine: Engine, schema: str = "public") -> list[dict]:
    """Every base table (minus temp/internal) with its row count and columns."""
    out = []
    with engine.connect() as conn:
        names = conn.execute(text("""
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = :s AND table_type = 'BASE TABLE'
              AND table_name NOT LIKE '\\_etl\\_tmp\\_%'
            ORDER BY table_name
        """), {"s": schema}).scalars().all()
        for t in names:
            if t in _HIDDEN:
                continue
            cols = conn.execute(text("""
                SELECT column_name FROM information_schema.columns
                WHERE table_schema = :s AND table_name = :t
                ORDER BY ordinal_position
            """), {"s": schema, "t": t}).scalars().all()
            try:
                n = conn.execute(text(f'SELECT count(*) FROM {schema}."{t}"')).scalar()
            except Exception:
                n = None
            out.append({
                "name": t,
                "rows": n,
                "columns": [c for c in cols],
                "auto": t.startswith("auto_"),
            })
    return out


def get_table(engine: Engine, name: str, schema: str = "public", limit: int = 100) -> dict:
    """Rows of one table (validated against the catalogue first)."""
    with engine.connect() as conn:
        ok = conn.execute(text("""
            SELECT 1 FROM information_schema.tables
            WHERE table_schema = :s AND table_name = :t AND table_type = 'BASE TABLE'
        """), {"s": schema, "t": name}).first()
        if not ok:
            raise ValueError(f"Unknown table: {name!r}")
        conn.execute(text("SET statement_timeout = 10000"))
        conn.execute(text("SET default_transaction_read_only = on"))
        res = conn.execute(text(f'SELECT * FROM {schema}."{name}" LIMIT :lim'), {"lim": int(limit)})
        cols = list(res.keys())
        rows = [[_norm(v) for v in r] for r in res]
    return {"name": name, "columns": cols, "rows": rows, "row_count": len(rows)}


def list_drift(engine: Engine, schema: str = "public", limit: int = 50) -> list[dict]:
    """Recent schema-drift events (new sheets, learned renames, new columns…)."""
    try:
        with engine.connect() as conn:
            rows = conn.execute(text(f"""
                SELECT run_timestamp, sheet_name, table_name, drift_type, detail
                FROM {schema}.etl_schema_drift
                ORDER BY id DESC LIMIT :lim
            """), {"lim": int(limit)}).mappings().all()
        return [{
            "ts": r["run_timestamp"].isoformat() if r["run_timestamp"] else None,
            "sheet": r["sheet_name"], "table": r["table_name"],
            "type": r["drift_type"], "detail": r["detail"],
        } for r in rows]
    except Exception:
        return []
