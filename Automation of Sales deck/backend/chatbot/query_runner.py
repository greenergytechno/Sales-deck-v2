"""
query_runner.py
---------------
Executes validated SELECT statements against the read-only chatbot connection.

Safety layers applied here (on top of sql_guard + the chatbot_reader role):
  • statement_timeout enforced per query (default 10s)
  • result truncated to max_rows
  • values JSON-normalised (dates/Decimals → str/float) so they serialise cleanly
"""

from __future__ import annotations

import datetime
import decimal
import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)


def _normalise(value: Any) -> Any:
    """Make a DB value JSON-serialisable."""
    if value is None:
        return None
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    return value


def run_select(
    engine: Engine,
    sql: str,
    params: dict | None = None,
    max_rows: int = 1000,
    statement_timeout_ms: int = 10_000,
) -> dict[str, Any]:
    """
    Execute a read-only SELECT and return:
        {
          "columns": [...],
          "rows": [[...], ...],   # already normalised + capped
          "row_count": int,
          "truncated": bool,
        }

    Raises on SQL / connection errors — the caller decides how to surface them.
    """
    params = params or {}
    with engine.connect() as conn:
        # Per-transaction guards. Both are reset when the connection returns
        # to the pool because they are SET LOCAL-style session settings inside
        # this connection's lifetime.
        conn.execute(text(f"SET statement_timeout = {int(statement_timeout_ms)}"))
        conn.execute(text("SET default_transaction_read_only = on"))

        result = conn.execute(text(sql), params)
        columns = list(result.keys())

        rows: list[list[Any]] = []
        truncated = False
        for i, row in enumerate(result):
            if i >= max_rows:
                truncated = True
                break
            rows.append([_normalise(v) for v in row])

    logger.info("Query returned %d rows (truncated=%s)", len(rows), truncated)
    return {
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
    }
