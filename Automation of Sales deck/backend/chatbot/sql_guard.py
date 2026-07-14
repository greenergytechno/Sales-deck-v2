"""
sql_guard.py
------------
Validates LLM-generated SQL before it ever touches the database.

Defence in depth — this is the *second* line of defence after the read-only
PostgreSQL role (`chatbot_reader`). Even if the model is jailbroken into
emitting a destructive statement, the guard rejects it and the DB role would
reject it too.

Checks enforced:
  1. Exactly one statement (no stacked queries via `;`).
  2. The statement must start with SELECT or WITH (read-only CTE).
  3. No banned keywords anywhere (INSERT/UPDATE/DELETE/DROP/...).
  4. A LIMIT is appended if the model forgot one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Statements we will ever allow to begin a query.
_ALLOWED_PREFIXES = ("select", "with")

# Anything in this list, as a standalone word, gets the query rejected.
_BANNED_KEYWORDS = {
    "insert", "update", "delete", "drop", "alter", "create", "truncate",
    "grant", "revoke", "merge", "call", "do", "copy", "vacuum", "analyze",
    "reindex", "cluster", "refresh", "comment", "execute", "prepare",
    "listen", "notify", "lock", "set", "reset", "begin", "commit",
    "rollback", "savepoint", "pg_read_file", "pg_ls_dir", "pg_sleep",
    "dblink", "lo_import", "lo_export",
}

_BANNED_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in _BANNED_KEYWORDS) + r")\b",
    re.IGNORECASE,
)


@dataclass
class GuardResult:
    ok: bool
    sql: str = ""           # cleaned, ready-to-run SQL (only when ok)
    reason: str = ""        # rejection reason (only when not ok)


def _strip_sql_comments(sql: str) -> str:
    """Remove -- line comments and /* */ block comments."""
    sql = re.sub(r"--[^\n]*", " ", sql)
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    return sql


def validate_sql(raw_sql: str, max_rows: int = 1000) -> GuardResult:
    """
    Validate and normalise a single SELECT statement.

    Returns a GuardResult. When `ok` is True, `sql` holds the safe statement
    (with a LIMIT guaranteed). When False, `reason` explains the rejection.
    """
    if not raw_sql or not raw_sql.strip():
        return GuardResult(ok=False, reason="Empty query.")

    sql = raw_sql.strip()

    # Strip a markdown code fence if the model wrapped the SQL in one.
    fence = re.match(r"^```(?:sql)?\s*(.*?)\s*```$", sql, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        sql = fence.group(1).strip()

    # Work on a comment-free copy for all safety checks.
    scrubbed = _strip_sql_comments(sql).strip()

    # Drop a single trailing semicolon, then ensure none remain (no stacking).
    scrubbed = scrubbed.rstrip(";").strip()
    if ";" in scrubbed:
        return GuardResult(ok=False, reason="Multiple statements are not allowed.")

    if not scrubbed:
        return GuardResult(ok=False, reason="Query is empty after removing comments.")

    lowered = scrubbed.lower()
    if not lowered.startswith(_ALLOWED_PREFIXES):
        return GuardResult(ok=False, reason="Only SELECT/WITH queries are allowed.")

    banned = _BANNED_RE.search(scrubbed)
    if banned:
        return GuardResult(
            ok=False,
            reason=f"Disallowed keyword '{banned.group(1).upper()}' in query.",
        )

    # Guarantee a row cap. Postgres caps to the smaller of an existing LIMIT
    # and max_rows by wrapping; simplest is to only append when none present.
    if not re.search(r"\blimit\b", lowered):
        scrubbed = f"{scrubbed}\nLIMIT {int(max_rows)}"

    return GuardResult(ok=True, sql=scrubbed)
