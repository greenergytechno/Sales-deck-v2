"""
config.py
---------
Backend settings, loaded from environment variables (with a .env file in dev).

Two database URLs are supported:
  • DB_URL          — full-access connection used by the ETL pipeline / admin.
  • CHATBOT_DB_URL  — read-only role (chatbot_reader) used to serve the chatbot.
                      Falls back to DB_URL if unset (fine for local dev).
"""

from __future__ import annotations

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv
    # Load backend/.env by absolute path so it works regardless of the process's
    # current working directory (e.g. when launched by a process manager).
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:        # python-dotenv optional in production
    pass


def _default_workbook() -> str:
    """The Excel workbook the Refresh button re-ingests, if WORKBOOK_PATH unset."""
    here = os.path.dirname(os.path.abspath(__file__))
    candidate = os.path.normpath(os.path.join(here, "..", "claude book for etl.xlsx"))
    return candidate


@dataclass(frozen=True)
class Settings:
    db_url: str
    chatbot_db_url: str
    schema: str
    default_fiscal_year: str
    max_rows: int
    statement_timeout_ms: int
    model: str
    llm_provider: str
    cors_origins: list[str]
    workbook_path: str

    @classmethod
    def from_env(cls) -> "Settings":
        db_url = os.environ.get("DB_URL", "")
        chatbot_db_url = os.environ.get("CHATBOT_DB_URL") or db_url
        origins = os.environ.get("CORS_ORIGINS", "*")
        return cls(
            db_url=db_url,
            chatbot_db_url=chatbot_db_url,
            schema=os.environ.get("DB_SCHEMA", "public"),
            default_fiscal_year=os.environ.get("DEFAULT_FISCAL_YEAR", "2026-27"),
            max_rows=int(os.environ.get("CHATBOT_MAX_ROWS", "1000")),
            statement_timeout_ms=int(os.environ.get("CHATBOT_TIMEOUT_MS", "10000")),
            model=os.environ.get("LLM_MODEL") or os.environ.get("ANTHROPIC_MODEL", "claude-opus-4-8"),
            llm_provider=os.environ.get("LLM_PROVIDER", "anthropic"),
            cors_origins=[o.strip() for o in origins.split(",") if o.strip()],
            workbook_path=os.environ.get("WORKBOOK_PATH", _default_workbook()),
        )


settings = Settings.from_env()
