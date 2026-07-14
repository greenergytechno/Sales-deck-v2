"""
etl_agent.py
------------
AI agent that MONITORS the ETL pipeline. It runs after each pipeline run, looks
at what happened (failed sheets, schema drift the self-healing layer detected,
auto-discovered sheets), asks Claude to diagnose each issue and recommend an
action, and writes everything to the `etl_agent_log` logbook.

The pipeline itself is unchanged — this agent observes and records on top. It is
best-effort: if the Anthropic API isn't configured it falls back to a rule-based
assessment so the logbook is always populated and the run never breaks.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import text
from sqlalchemy.engine import Engine

from llm import LLM

logger = logging.getLogger(__name__)

# Where the monitor writes its logbook FILE (in addition to the DB table). This
# is the artifact the user inspects instead of a dashboard panel — a JSON array
# of every change / issue the agent handled. Override with AGENT_LOG_FILE.
_AGENT_LOG_FILE = os.environ.get("AGENT_LOG_FILE") or str(
    Path(__file__).resolve().parent.parent / "logs" / "etl_agent_log.json"
)
_MAX_FILE_ENTRIES = 2000


def _append_file_log(entry: dict) -> None:
    """Append one monitor entry to the JSON logbook file (best-effort, atomic)."""
    try:
        path = Path(_AGENT_LOG_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        data: list = []
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8") or "[]")
                if not isinstance(data, list):
                    data = []
            except Exception:
                data = []
        data.append(entry)
        if len(data) > _MAX_FILE_ENTRIES:
            data = data[-_MAX_FILE_ENTRIES:]
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        os.replace(tmp, path)                    # atomic swap
    except Exception as e:
        logger.warning("ETL agent: could not write JSON logbook file: %s", e)

_SYSTEM = """\
You are an ETL reliability monitor for a sales-analytics pipeline that loads an
Excel workbook into PostgreSQL. A self-healing layer already auto-handles many
changes (it learns renamed columns, adds new columns, auto-loads new sheets, and
quarantines risky type changes). Your job is to review each run's issues and, for
EACH one, give a short diagnosis and the recommended action.

For every issue return:
  severity            : "info" (handled / benign), "warning" (handled but review),
                        or "critical" (load failed / data at risk)
  issue_type          : load_error | rename | new_column | new_sheet |
                        type_mismatch | data_quality | other
  diagnosis           : one or two plain sentences on what happened and why
  recommended_action  : the concrete next step (or "none needed")
  action_taken        : auto_healed | quarantined | logged | needs_review

Be concise and specific. If the self-healing layer already resolved it, say so
and use action_taken "auto_healed".
"""

_SCHEMA = {
    "type": "object",
    "properties": {
        "assessments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ref": {"type": "string", "description": "echo the issue's ref id"},
                    "severity": {"type": "string", "enum": ["info", "warning", "critical"]},
                    "issue_type": {"type": "string"},
                    "diagnosis": {"type": "string"},
                    "recommended_action": {"type": "string"},
                    "action_taken": {
                        "type": "string",
                        "enum": ["auto_healed", "quarantined", "logged", "needs_review"],
                    },
                },
                "required": ["ref", "severity", "issue_type", "diagnosis",
                             "recommended_action", "action_taken"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["assessments"],
    "additionalProperties": False,
}


class ETLMonitorAgent:
    def __init__(self, engine: Engine, model: str | None = None):
        self.engine = engine
        self.llm = LLM(model=model)
        self.model = self.llm.model

    # ------------------------------------------------------------------

    def analyze_run(self, run_summary: dict, schema: str = "public") -> dict:
        """Review one ETL run and record findings. Never raises."""
        try:
            issues = self._collect_issues(run_summary, schema)
            if not issues:
                self._log(None, None, "healthy", "info", None,
                          "Pipeline run completed with no errors or schema drift.",
                          "none needed", "logged", schema)
                return {"issues": 0, "logged": 1}

            assessments = self._assess(issues)
            for iss in issues:
                a = assessments.get(iss["ref"], _fallback(iss))
                self._log(
                    iss.get("run_id"), iss.get("sheet"),
                    a.get("issue_type", iss.get("type", "other")),
                    a.get("severity", "warning"),
                    iss.get("error"),
                    a.get("diagnosis", ""),
                    a.get("recommended_action", ""),
                    a.get("action_taken", "needs_review"),
                    schema,
                )
            return {"issues": len(issues), "logged": len(issues),
                    "ai": self.llm.available()}
        except Exception as e:                       # monitoring must never break the run
            logger.exception("ETL agent failed")
            return {"error": str(e)}

    # ------------------------------------------------------------------

    def _collect_issues(self, run_summary: dict, schema: str) -> list[dict]:
        issues: list[dict] = []
        # 1) sheets that failed to load
        for sid, res in (run_summary.get("sheets") or {}).items():
            if isinstance(res, dict) and res.get("status") == "FAILED":
                issues.append({"ref": f"load_{sid}", "sheet": sid, "type": "load_error",
                               "error": (res.get("error") or "")[:1000],
                               "detail": "Sheet failed to load."})
        # 2) newly auto-discovered sheets
        for name, res in (run_summary.get("auto_sheets") or {}).items():
            if isinstance(res, dict) and res.get("status") == "SUCCESS":
                issues.append({"ref": f"newsheet_{name}", "sheet": name, "type": "new_sheet",
                               "error": None,
                               "detail": f"New sheet auto-loaded into {res.get('table')} "
                                         f"({res.get('rows_inserted')} rows)."})
        # 3) schema drift recorded by the self-healing layer in the last few minutes
        try:
            with self.engine.connect() as conn:
                rows = conn.execute(text(f"""
                    SELECT sheet_name, drift_type, detail
                    FROM {schema}.etl_schema_drift
                    WHERE run_timestamp > NOW() - INTERVAL '5 minutes'
                    ORDER BY id DESC LIMIT 40
                """)).mappings().all()
            for r in rows:
                if r["drift_type"] == "new_sheet":
                    continue   # already covered above
                issues.append({"ref": f"drift_{r['sheet_name']}_{r['drift_type']}",
                               "sheet": r["sheet_name"], "type": r["drift_type"],
                               "error": None, "detail": r["detail"] or ""})
        except Exception as e:
            logger.warning("ETL agent: could not read drift log: %s", e)
        # de-dup by ref
        seen, uniq = set(), []
        for i in issues:
            if i["ref"] not in seen:
                seen.add(i["ref"]); uniq.append(i)
        return uniq

    def _assess(self, issues: list[dict]) -> dict[str, dict]:
        if not self.llm.available():
            return {}
        payload = [{"ref": i["ref"], "sheet": i["sheet"], "type": i["type"],
                    "detail": i.get("detail", ""), "error": i.get("error")} for i in issues]
        try:
            data = self.llm.generate_json(
                _SYSTEM,
                [{"role": "user",
                  "content": "Assess each pipeline issue:\n" + json.dumps(payload, indent=2)}],
                _SCHEMA, max_tokens=2000,
            )
            return {a["ref"]: a for a in data.get("assessments", [])}
        except Exception as e:
            logger.warning("ETL agent: LLM assessment failed (%s) — using fallback", e)
            return {}

    def _log(self, run_id, sheet, issue_type, severity, error, diagnosis,
             action, action_taken, schema):
        model = self.model if self.llm.available() else "rule-based"
        try:
            with self.engine.begin() as conn:
                conn.execute(text(f"""
                    INSERT INTO {schema}.etl_agent_log
                      (run_id, sheet_name, issue_type, severity, error_message,
                       diagnosis, recommended_action, action_taken, model)
                    VALUES (:run_id, :sheet, :it, :sev, :err, :diag, :rec, :act, :model)
                """), {"run_id": run_id, "sheet": sheet, "it": issue_type, "sev": severity,
                       "err": error, "diag": diagnosis, "rec": action, "act": action_taken,
                       "model": model})
        except Exception as e:
            logger.warning("ETL agent: could not write logbook: %s", e)

        # Also record it to the JSON logbook file (the artifact the user reviews
        # instead of a dashboard panel). Independent of the DB write above.
        _append_file_log({
            "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
            "run_id": run_id,
            "sheet_name": sheet,
            "issue_type": issue_type,
            "severity": severity,
            "error_message": error,
            "diagnosis": diagnosis,
            "recommended_action": action,
            "action_taken": action_taken,
            "model": model,
        })


def _fallback(issue: dict) -> dict:
    """Rule-based assessment when the LLM is unavailable."""
    t = issue.get("type", "other")
    detail = issue.get("detail", "")
    if t == "load_error":
        return {"issue_type": "load_error", "severity": "critical",
                "diagnosis": "A sheet failed to load: " + (issue.get("error") or "")[:200],
                "recommended_action": "Inspect the sheet structure / mapping for this sheet.",
                "action_taken": "needs_review"}
    if t == "new_sheet":
        return {"issue_type": "new_sheet", "severity": "info",
                "diagnosis": detail, "recommended_action": "Review the auto-loaded table in Data Explorer.",
                "action_taken": "logged"}
    if t == "self_healing":
        quarantined = "quarantined=0" not in detail
        return {"issue_type": "type_mismatch" if quarantined else "rename",
                "severity": "warning" if quarantined else "info",
                "diagnosis": "Self-healing acted on detected drift: " + detail,
                "recommended_action": "Review quarantined changes if any." if quarantined else "none needed",
                "action_taken": "quarantined" if quarantined else "auto_healed"}
    return {"issue_type": t, "severity": "warning", "diagnosis": detail,
            "recommended_action": "Review.", "action_taken": "logged"}
