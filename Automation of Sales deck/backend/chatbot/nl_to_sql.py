"""
nl_to_sql.py
------------
Natural-language → PostgreSQL SELECT using the Claude API.

The LLM is grounded with the schema context from `schema_context.py` and asked
to return a structured object (answerable flag + SQL + explanation + suggested
chart type) via the Messages API's structured-output format, so the result is
always machine-parseable.

The generated SQL is NOT trusted — it is handed to `sql_guard.validate_sql`
before it ever reaches the database.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Optional

from llm import LLM

from .schema_context import build_schema_prompt

logger = logging.getLogger(__name__)

DEFAULT_MODEL = os.environ.get("LLM_MODEL") or os.environ.get("ANTHROPIC_MODEL", "claude-opus-4-8")

# Structured-output schema the model must fill.
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "answerable": {
            "type": "boolean",
            "description": "True if the question can be answered from the schema.",
        },
        "sql": {
            "type": "string",
            "description": "A single PostgreSQL SELECT statement (empty if not answerable).",
        },
        "explanation": {
            "type": "string",
            "description": "One-sentence, business-friendly description of what the query returns.",
        },
        "chart_type": {
            "type": "string",
            "enum": [
                "bar", "line", "donut", "kpi", "table",
                "stacked_bar", "grouped_bar", "progress",
            ],
            "description": "Best visualization for the result shape.",
        },
    },
    "required": ["answerable", "sql", "explanation", "chart_type"],
    "additionalProperties": False,
}


@dataclass
class NLResult:
    answerable: bool
    sql: str
    explanation: str
    chart_type: str


class NLToSQL:
    """Translates questions into SQL via the configured LLM provider."""

    def __init__(
        self,
        default_fiscal_year: str,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        # Provider + key come from LLM_PROVIDER / *_API_KEY env vars (see llm.py).
        self.llm = LLM(model=model)
        self.model = self.llm.model
        self.default_fiscal_year = default_fiscal_year
        self._system_prompt = build_schema_prompt(default_fiscal_year)

    def available(self) -> bool:
        return self.llm.available()

    def generate(
        self,
        question: str,
        history: Optional[list[dict]] = None,
    ) -> NLResult:
        """
        Translate a natural-language question into a SELECT statement.

        `history` is an optional list of prior {"role", "content"} turns so the
        model can resolve follow-ups ("...and for last year?").
        """
        messages: list[dict] = list(history or [])
        messages.append({"role": "user", "content": question})

        try:
            data = self.llm.generate_json(
                self._system_prompt, messages, _RESPONSE_SCHEMA, max_tokens=2000
            )
        except (json.JSONDecodeError, ValueError) as e:
            logger.error("Model returned non-JSON output: %s", e)
            return NLResult(
                answerable=False, sql="",
                explanation="Could not interpret the question.", chart_type="table",
            )

        return NLResult(
            answerable=bool(data.get("answerable", False)),
            sql=str(data.get("sql", "") or ""),
            explanation=str(data.get("explanation", "") or ""),
            chart_type=str(data.get("chart_type", "table") or "table"),
        )

    def fix(
        self,
        question: str,
        failed_sql: str,
        error: str,
        history: Optional[list[dict]] = None,
    ) -> NLResult:
        """
        Repair a SELECT that failed to run (or was rejected), given the exact
        error. The model sees its previous attempt and the error, then returns a
        corrected query in the same structured shape. Used by the service to
        retry automatically so a single hallucinated column doesn't fail the ask.
        """
        messages: list[dict] = list(history or [])
        messages.append({"role": "user", "content": question})
        messages.append({"role": "assistant", "content": failed_sql or "(no query)"})
        messages.append({"role": "user", "content": (
            "That query did not run. PostgreSQL / validation reported:\n"
            f"{error}\n\n"
            "Rewrite it as ONE corrected SELECT that will run. Use ONLY columns "
            "that are listed for the object you select from — do not invent "
            "columns and do not assume a column from one view exists on another. "
            "If the needed column lives on a different object, select from that "
            "object instead. Return the same structured fields."
        )})
        try:
            data = self.llm.generate_json(
                self._system_prompt, messages, _RESPONSE_SCHEMA, max_tokens=2000
            )
        except (json.JSONDecodeError, ValueError) as e:
            logger.error("Model returned non-JSON during SQL repair: %s", e)
            return NLResult(False, "", "Could not repair the query.", "table")

        return NLResult(
            answerable=bool(data.get("answerable", False)),
            sql=str(data.get("sql", "") or ""),
            explanation=str(data.get("explanation", "") or ""),
            chart_type=str(data.get("chart_type", "table") or "table"),
        )
