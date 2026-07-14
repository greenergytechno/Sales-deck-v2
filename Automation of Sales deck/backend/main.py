"""
main.py
-------
FastAPI application serving the Sales Dashboard:

  GET  /api/health                  liveness + config summary
  POST /api/chat                    natural-language Q&A (Claude NL→SQL)
  GET  /api/queries                 list pre-registered named queries
  POST /api/queries/{name}          run a named query with params
  GET  /api/dashboard               bundle of standard panels for a fiscal year
  POST /api/etl/run                 trigger an ETL load of a given .xlsx (admin)
  GET  /                            the static dashboard UI

Run (from the backend/ directory):
    uvicorn main:app --reload --port 8000
"""

from __future__ import annotations

import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, text

from config import settings
from models import (
    ChatRequest, ChatResponse,
    NamedQueryRequest, NamedQueryInfo, NamedQueryResponse,
    ETLRunResponse,
)
from chatbot import ChatbotService, ChatbotConfig
from chatbot.named_queries import run_named_query, list_named_queries
from dashboard_data import build_sales_dashboard, build_timeline
import explorer
from etl_agent import ETLMonitorAgent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger("api")

# Standard dashboard panels surfaced by GET /api/dashboard (in display order).
DASHBOARD_PANELS = [
    "mtd_ytd_summary",
    "monthly_by_product",
    "top_customers",
    "omc_payment_status",
    "ar_aging_latest",
    "daily_trend",
]

_state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not settings.chatbot_db_url:
        logger.warning("CHATBOT_DB_URL / DB_URL not set — DB endpoints will fail until configured.")
    # Read-only engine for the chatbot + dashboard reads.
    read_engine = create_engine(settings.chatbot_db_url, pool_pre_ping=True) if settings.chatbot_db_url else None
    _state["read_engine"] = read_engine
    _state["chatbot"] = (
        ChatbotService(
            read_engine,
            ChatbotConfig(
                default_fiscal_year=settings.default_fiscal_year,
                schema=settings.schema,
                max_rows=settings.max_rows,
                statement_timeout_ms=settings.statement_timeout_ms,
                model=settings.model,
            ),
        )
        if read_engine is not None
        else None
    )
    # Full-access engine for writes (request logbook + agent logbook).
    write_engine = create_engine(settings.db_url, pool_pre_ping=True) if settings.db_url else None
    _state["write_engine"] = write_engine
    yield
    if read_engine is not None:
        read_engine.dispose()
    if write_engine is not None:
        write_engine.dispose()


app = FastAPI(title="Sales Dashboard API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_logbook(request: Request, call_next):
    """Record every API request (and the chatbot's question/SQL/rows) to the
    api_request_log logbook. Best-effort — never blocks or fails a request."""
    import time as _t
    start = _t.perf_counter()
    request.state.log_extra = {}
    status = 500
    err = None
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    except Exception as e:
        err = str(e)
        raise
    finally:
        try:
            path = request.url.path
            if path.startswith("/api/"):   # only log API calls, not static assets
                dur = int((_t.perf_counter() - start) * 1000)
                ex = getattr(request.state, "log_extra", {}) or {}
                eng = _state.get("write_engine")
                if eng is not None:
                    with eng.begin() as conn:
                        conn.execute(text("""
                            INSERT INTO api_request_log
                              (method, path, query, question, generated_sql, row_count,
                               status_code, duration_ms, client, error)
                            VALUES (:m,:p,:q,:qq,:sql,:rc,:sc,:d,:cl,:err)
                        """), {
                            "m": request.method, "p": path,
                            "q": str(request.url.query)[:1000] or None,
                            "qq": ex.get("question"), "sql": ex.get("sql"),
                            "rc": ex.get("row_count"), "sc": status, "d": dur,
                            "cl": (request.client.host if request.client else None),
                            "err": (ex.get("error") or err),
                        })
        except Exception as e:
            logger.warning("request logbook write failed: %s", e)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _read_engine():
    eng = _state.get("read_engine")
    if eng is None:
        raise HTTPException(503, "Database is not configured (set DB_URL / CHATBOT_DB_URL).")
    return eng


def _chatbot() -> ChatbotService:
    bot = _state.get("chatbot")
    if bot is None:
        raise HTTPException(503, "Chatbot is not available (database not configured).")
    return bot


def _write_engine():
    eng = _state.get("write_engine")
    if eng is None:
        raise HTTPException(503, "Database is not configured (set DB_URL).")
    return eng


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health():
    db_ok = False
    fiscal_years: list[str] = []
    eng = _state.get("read_engine")
    if eng is not None:
        try:
            with eng.connect() as conn:
                conn.execute(text("SELECT 1"))
                db_ok = True
                # Fiscal years that actually have data — the UI defaults to the
                # latest of these so panels are never blank when data exists.
                rows = conn.execute(text("""
                    SELECT DISTINCT fiscal_year FROM (
                        SELECT fiscal_year FROM sales_invoices
                        UNION SELECT fiscal_year FROM omc_sales
                        UNION SELECT fiscal_year FROM mytd_daily
                        UNION
                        -- Daily Sales Report (SALES 24-25 / legacy_sales) has no
                        -- fiscal_year column; derive it from the transaction date
                        -- so the selector reflects that sheet's dates too
                        -- (fiscal year runs Apr–Mar).
                        SELECT sy::text || '-' || lpad(((sy + 1) % 100)::text, 2, '0')
                        FROM (
                            SELECT DISTINCT
                                CASE WHEN EXTRACT(MONTH FROM date) >= 4
                                     THEN EXTRACT(YEAR FROM date)::int
                                     ELSE EXTRACT(YEAR FROM date)::int - 1 END AS sy
                            FROM legacy_sales
                            WHERE date IS NOT NULL AND date <= CURRENT_DATE
                        ) lf
                    ) y
                    WHERE fiscal_year IS NOT NULL
                    ORDER BY fiscal_year DESC
                """)).scalars().all()
                fiscal_years = [r for r in rows]
        except Exception as e:                       # don't leak connection strings
            logger.warning("Health DB check failed: %s", e)
    return {
        "status": "ok",
        "database_connected": db_ok,
        "llm_provider": settings.llm_provider,
        "model": settings.model,
        "default_fiscal_year": (fiscal_years[0] if fiscal_years else settings.default_fiscal_year),
        "fiscal_years": fiscal_years,
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest, request: Request):
    history = [t.model_dump() for t in req.history] if req.history else None
    answer = _chatbot().ask(req.question, history=history)
    # Record what the user asked, the exact SQL fetched, and how many rows came
    # back — so the request logbook shows precisely what the API returned.
    request.state.log_extra = {
        "question": answer.question,
        "sql": answer.sql,
        "row_count": (answer.result or {}).get("row_count") if answer.result else None,
        "error": answer.error,
    }
    return ChatResponse(
        ok=answer.ok,
        question=answer.question,
        explanation=answer.explanation,
        sql=answer.sql,
        result=answer.result or None,
        chart=answer.chart or None,
        error=answer.error,
    )


@app.get("/api/queries", response_model=list[NamedQueryInfo])
def queries():
    return list_named_queries(_read_engine(), schema=settings.schema)


@app.post("/api/queries/{query_name}", response_model=NamedQueryResponse)
def run_query(query_name: str, req: NamedQueryRequest):
    try:
        out = run_named_query(
            _read_engine(),
            query_name,
            params=req.params,
            schema=settings.schema,
            max_rows=settings.max_rows,
            statement_timeout_ms=settings.statement_timeout_ms,
        )
    except ValueError as e:                           # unknown query / missing param
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.exception("Named query failed")
        return NamedQueryResponse(ok=False, query_name=query_name, error=str(e))

    return NamedQueryResponse(
        ok=True,
        query_name=out["query_name"],
        description=out["description"],
        sql=out["sql"],
        result=out["result"],
        chart=out["chart"],
    )


@app.get("/api/dashboard")
def dashboard(fiscal_year: str | None = None):
    """Run all standard panels for a fiscal year in one call (best-effort)."""
    fy = fiscal_year or settings.default_fiscal_year
    engine = _read_engine()
    panels = {}
    for name in DASHBOARD_PANELS:
        try:
            # Only pass fiscal_year to panels that declare it (run_named_query
            # validates against the template's param list).
            out = run_named_query(
                engine, name, params={"fiscal_year": fy},
                schema=settings.schema, max_rows=settings.max_rows,
                statement_timeout_ms=settings.statement_timeout_ms,
            )
            panels[name] = {"ok": True, "chart": out["chart"], "description": out["description"]}
        except Exception as e:
            panels[name] = {"ok": False, "error": str(e)}
    return {"fiscal_year": fy, "panels": panels}


@app.get("/api/sales-dashboard")
def sales_dashboard(fiscal_year: str | None = None):
    """Full GBRPL-style report payload (all panels) for one fiscal year."""
    fy = fiscal_year or settings.default_fiscal_year
    return build_sales_dashboard(_read_engine(), fy, schema=settings.schema)


@app.get("/api/tables")
def tables():
    """Catalogue of every table the ETL produced (curated + auto-discovered)."""
    return explorer.list_tables(_read_engine(), schema=settings.schema)


@app.get("/api/table/{name}")
def table_rows(name: str, limit: int = 100):
    """Browse the rows of one table."""
    try:
        return explorer.get_table(_read_engine(), name, schema=settings.schema, limit=min(limit, 1000))
    except ValueError as e:
        raise HTTPException(404, str(e))


@app.get("/api/drift")
def drift(limit: int = 50):
    """Recent schema-drift events from the self-healing ETL."""
    return explorer.list_drift(_read_engine(), schema=settings.schema, limit=min(limit, 200))


@app.get("/api/etl/agent-log")
def agent_log(limit: int = 50):
    """The AI ETL-monitor agent's logbook — diagnosed issues + actions."""
    with _read_engine().connect() as conn:
        rows = conn.execute(text(f"""
            SELECT ts, sheet_name, issue_type, severity, error_message,
                   diagnosis, recommended_action, action_taken, model
            FROM {settings.schema}.etl_agent_log
            ORDER BY id DESC LIMIT :lim
        """), {"lim": min(limit, 200)}).mappings().all()
    return [{**r, "ts": r["ts"].isoformat() if r["ts"] else None} for r in rows]


@app.get("/api/requests-log")
def requests_log(limit: int = 100):
    """The request logbook — every user/API request and what it fetched."""
    with _read_engine().connect() as conn:
        rows = conn.execute(text(f"""
            SELECT ts, method, path, question, generated_sql, row_count,
                   status_code, duration_ms, client, error
            FROM {settings.schema}.api_request_log
            ORDER BY id DESC LIMIT :lim
        """), {"lim": min(limit, 500)}).mappings().all()
    return [{**r, "ts": r["ts"].isoformat() if r["ts"] else None} for r in rows]


@app.post("/api/etl/analyze")
def etl_analyze():
    """Manually run the AI monitor over the most recent pipeline run."""
    agent = ETLMonitorAgent(_write_engine(), model=settings.model)
    # Re-derive a lightweight summary from the latest etl_runs rows.
    with _write_engine().connect() as conn:
        recent = conn.execute(text("""
            SELECT sheet_name, status, error_message FROM etl_runs
            WHERE run_timestamp > NOW() - INTERVAL '10 minutes'
        """)).mappings().all()
    summary = {"sheets": {r["sheet_name"]: {"status": r["status"], "error": r["error_message"]}
                          for r in recent}}
    return agent.analyze_run(summary, schema=settings.schema)


@app.get("/api/timeline")
def timeline(granularity: str = "daily", fiscal_year: str | None = None):
    """Daily / weekly / monthly sales series for the sidebar comparison."""
    fy = fiscal_year or settings.default_fiscal_year
    if granularity not in ("daily", "weekly", "monthly"):
        raise HTTPException(400, "granularity must be daily, weekly, or monthly")
    return build_timeline(_read_engine(), fy, granularity, schema=settings.schema)


# Live progress of the most recent workbook refresh, polled by the dashboard's
# progress bar. Updated in-place by the ETL engine's progress callback.
_refresh_progress: dict = {"running": False, "done": 0, "total": 0, "stage": "idle", "pct": 0}


def _run_etl(file_path: str, progress=None) -> dict:
    """Shared ETL invocation used by /api/refresh and /api/etl/run."""
    if not settings.db_url:
        raise HTTPException(503, "ETL not available: DB_URL is not configured.")
    p = Path(file_path)
    if not p.is_file():
        raise HTTPException(400, f"Workbook not found: {file_path}")

    etl_dir = str((Path(__file__).resolve().parent.parent / "etl"))
    if etl_dir not in sys.path:
        sys.path.insert(0, etl_dir)
    try:
        from etl_engine import ETLEngine  # type: ignore
    except Exception as e:
        raise HTTPException(500, f"Could not load ETL engine: {e}")

    os.environ.setdefault("DB_URL", settings.db_url)
    config_path = str(Path(etl_dir) / "etl_config.yaml")
    engine = ETLEngine.from_config(config_path)
    return engine.run(str(p.resolve()), progress=progress)


@app.get("/api/etl/progress")
def etl_progress():
    """Progress of the current/last workbook refresh (for the sidebar bar)."""
    return dict(_refresh_progress)


@app.post("/api/refresh", response_model=ETLRunResponse)
def refresh():
    """
    Re-ingest the configured workbook (WORKBOOK_PATH) end-to-end: read every
    sheet, transform, upsert, and refresh materialised views — then the
    dashboard reloads with the latest numbers. Wired to the UI's Refresh button.
    """
    def _cb(done: int, total: int, stage: str) -> None:
        _refresh_progress.update({
            "running": True, "done": done, "total": total, "stage": stage,
            "pct": int(done / total * 100) if total else 0,
        })

    _refresh_progress.update({"running": True, "done": 0, "total": 0,
                              "stage": "starting", "pct": 1})
    try:
        summary = _run_etl(settings.workbook_path, progress=_cb)
    except HTTPException:
        _refresh_progress.update({"running": False, "stage": "error"})
        raise
    except Exception as e:
        _refresh_progress.update({"running": False, "stage": "error"})
        logger.exception("Refresh failed")
        return ETLRunResponse(ok=False, error=str(e))
    finally:
        _refresh_progress.update({"running": False})

    # AI monitor reviews this run and records its findings to the agent logbook.
    try:
        we = _state.get("write_engine")
        if we is not None:
            agent_result = ETLMonitorAgent(we, model=settings.model).analyze_run(summary, schema=settings.schema)
            summary["agent"] = agent_result
    except Exception as e:
        logger.warning("ETL monitor agent failed: %s", e)

    return ETLRunResponse(
        ok="error" not in summary,
        summary={"workbook": settings.workbook_path, **summary},
        error=summary.get("error"),
    )


@app.post("/api/etl/run", response_model=ETLRunResponse)
def etl_run(file_path: str):
    """
    Trigger an ETL load of a single .xlsx file (admin/manual backfill).
    Uses the full-access DB_URL, not the read-only chatbot role.
    """
    try:
        summary = _run_etl(file_path)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("ETL run failed")
        return ETLRunResponse(ok=False, error=str(e))
    return ETLRunResponse(ok="error" not in summary, summary=summary, error=summary.get("error"))


# ---------------------------------------------------------------------------
# Static dashboard UI
# ---------------------------------------------------------------------------

_DASHBOARD_DIR = (Path(__file__).resolve().parent.parent / "dashboard")
if _DASHBOARD_DIR.is_dir():
    app.mount("/dashboard", StaticFiles(directory=str(_DASHBOARD_DIR), html=True), name="dashboard")

    @app.get("/")
    def index():
        return FileResponse(str(_DASHBOARD_DIR / "index.html"))
