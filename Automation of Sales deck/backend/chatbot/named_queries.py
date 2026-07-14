"""
named_queries.py
----------------
Runs the pre-registered SQL templates stored in `chatbot_named_queries`.

These bypass the LLM entirely: the dashboard's standard panels (MTD/YTD,
top customers, OMC status, ...) call these by name. Because the SQL is stored
server-side and parameters are bound (never concatenated), they are both fast
and injection-safe.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .query_runner import run_select
from .visualizer import build_chart_spec

logger = logging.getLogger(__name__)


@dataclass
class NamedQuery:
    query_name: str
    description: str
    sql_template: str
    param_names: list[str]
    visualization_type: str


def load_named_query(engine: Engine, query_name: str, schema: str = "public") -> Optional[NamedQuery]:
    """Fetch a single named query definition, or None if not found."""
    sql = text(
        f"SELECT query_name, description, sql_template, param_names, visualization_type "
        f"FROM {schema}.chatbot_named_queries WHERE query_name = :name"
    )
    with engine.connect() as conn:
        row = conn.execute(sql, {"name": query_name}).mappings().first()
    if not row:
        return None
    return NamedQuery(
        query_name=row["query_name"],
        description=row["description"],
        sql_template=row["sql_template"],
        param_names=list(row["param_names"] or []),
        visualization_type=row["visualization_type"],
    )


def list_named_queries(engine: Engine, schema: str = "public") -> list[dict[str, Any]]:
    """Return the catalogue of available named queries (for the UI / API)."""
    sql = text(
        f"SELECT query_name, description, param_names, visualization_type "
        f"FROM {schema}.chatbot_named_queries ORDER BY query_name"
    )
    with engine.connect() as conn:
        rows = conn.execute(sql).mappings().all()
    return [
        {
            "query_name": r["query_name"],
            "description": r["description"],
            "param_names": list(r["param_names"] or []),
            "visualization_type": r["visualization_type"],
        }
        for r in rows
    ]


def run_named_query(
    engine: Engine,
    query_name: str,
    params: dict[str, Any] | None = None,
    schema: str = "public",
    max_rows: int = 1000,
    statement_timeout_ms: int = 10_000,
) -> dict[str, Any]:
    """
    Execute a named query and return a full chatbot answer payload:
        { "query_name", "sql", "result": {...}, "chart": {...} }

    Raises ValueError if the query is unknown or a required param is missing.
    """
    params = params or {}
    nq = load_named_query(engine, query_name, schema)
    if nq is None:
        raise ValueError(f"Unknown named query: {query_name!r}")

    missing = [p for p in nq.param_names if p not in params]
    if missing:
        raise ValueError(f"Missing parameters for '{query_name}': {missing}")

    # Only pass the parameters the template declares — avoids surprising binds.
    bound = {p: params[p] for p in nq.param_names}

    result = run_select(
        engine,
        nq.sql_template,
        params=bound,
        max_rows=max_rows,
        statement_timeout_ms=statement_timeout_ms,
    )
    chart = build_chart_spec(
        result["columns"],
        result["rows"],
        title=nq.description,
        hint=nq.visualization_type,
    )
    return {
        "query_name": nq.query_name,
        "description": nq.description,
        "sql": nq.sql_template.strip(),
        "result": result,
        "chart": chart,
    }
