"""
service.py
----------
The chatbot orchestrator. Ties the pieces together into one call:

    question ──▶ NL→SQL (Claude) ──▶ SQL guard ──▶ read-only execute ──▶ chart spec

It also short-circuits to a pre-registered named query when the question maps
cleanly to one, avoiding an LLM round-trip for the common dashboard questions.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy.engine import Engine

from .nl_to_sql import NLToSQL
from .sql_guard import validate_sql
from .query_runner import run_select
from .visualizer import build_chart_spec

logger = logging.getLogger(__name__)


@dataclass
class ChatbotConfig:
    default_fiscal_year: str = "2025-26"
    schema: str = "public"
    max_rows: int = 1000
    statement_timeout_ms: int = 10_000
    model: Optional[str] = None        # None → NLToSQL default


@dataclass
class Answer:
    ok: bool
    question: str
    explanation: str = ""
    sql: str = ""
    result: dict[str, Any] = field(default_factory=dict)
    chart: dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None


class ChatbotService:
    def __init__(self, engine: Engine, config: ChatbotConfig | None = None):
        self.engine = engine
        self.config = config or ChatbotConfig()
        nl_kwargs: dict[str, Any] = {"default_fiscal_year": self.config.default_fiscal_year}
        if self.config.model:
            nl_kwargs["model"] = self.config.model
        self.nl = NLToSQL(**nl_kwargs)

    # ------------------------------------------------------------------
    # Free-text question → answer
    # ------------------------------------------------------------------

    def ask(self, question: str, history: Optional[list[dict]] = None) -> Answer:
        question = (question or "").strip()
        if not question:
            return Answer(ok=False, question=question, error="Empty question.")

        # 1. Generate SQL via Claude.
        try:
            nl = self.nl.generate(question, history=history)
        except Exception as e:                       # API/network failure
            logger.exception("NL→SQL generation failed")
            return Answer(ok=False, question=question, error=f"Could not generate a query: {e}")

        if not nl.answerable or not nl.sql.strip():
            return Answer(
                ok=False,
                question=question,
                explanation=nl.explanation,
                error="I can't answer that from the available sales data.",
            )

        # Guard → execute, with automatic self-correction: if the SQL is rejected
        # or fails to run (e.g. the model hallucinated a column), feed the exact
        # error back to the model and let it repair the query. This makes a single
        # bad column recoverable instead of failing the whole question.
        last_err = ""
        last_sql = nl.sql
        max_attempts = 3                       # initial try + up to 2 repairs
        for attempt in range(max_attempts):
            last_sql = nl.sql
            guard = validate_sql(nl.sql, max_rows=self.config.max_rows)
            if guard.ok:
                try:
                    result = run_select(
                        self.engine,
                        guard.sql,
                        max_rows=self.config.max_rows,
                        statement_timeout_ms=self.config.statement_timeout_ms,
                    )
                    # Success → build the chart spec and return.
                    chart = build_chart_spec(
                        result["columns"],
                        result["rows"],
                        title=nl.explanation or question,
                        hint=nl.chart_type,
                    )
                    return Answer(
                        ok=True,
                        question=question,
                        explanation=nl.explanation,
                        sql=guard.sql,
                        result=result,
                        chart=chart,
                    )
                except Exception as e:                     # execution error → repairable
                    last_err = str(e).splitlines()[0][:400]
                    last_sql = guard.sql
                    logger.warning("Query attempt %d failed: %s", attempt + 1, last_err)
            else:                                          # guard rejection → repairable
                last_err = f"rejected by the read-only safety check: {guard.reason}"
                logger.warning("SQL rejected on attempt %d: %s", attempt + 1, guard.reason)

            # Ask the model to repair, if we still have attempts and an LLM.
            if attempt < max_attempts - 1 and self.nl.available():
                try:
                    nl = self.nl.fix(question, last_sql, last_err, history=history)
                except Exception as e:
                    logger.warning("Self-correction call failed: %s", e)
                    break
                if not nl.answerable or not nl.sql.strip():
                    break
            else:
                break

        logger.warning("Question failed after %d attempts: %r", max_attempts, question)
        return Answer(
            ok=False,
            question=question,
            explanation=nl.explanation,
            sql=last_sql,
            error=f"The query could not be run: {last_err}",
        )
