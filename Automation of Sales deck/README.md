# Sales Deck Automation — Greenergy Sales Dashboard

An end-to-end pipeline that turns a periodically-updated Excel workbook
(`claude book for etl.xlsx`) into a live, queryable sales dashboard with a
natural-language chatbot.

```
 Excel drop ─▶ ETL (auto-detect & load) ─▶ PostgreSQL ─▶ FastAPI ─▶ Dashboard UI
                                                │              │
                                                └─ Claude NL→SQL chatbot ◀─┘
```

Drop a new version of the workbook into a watched folder and the data is
extracted, transformed, deduplicated and loaded automatically. The dashboard
then serves pre-built panels (MTD/YTD, top customers, OMC payment status, AR
aging…) and lets anyone ask questions in plain English — the chatbot writes the
SQL, runs it under a read-only role, and picks a chart.

---

## What's in this repository

| Path | What it is |
|------|-----------|
| [`sales_etl_architecture.md`](sales_etl_architecture.md) | The design doc — ETL pipeline, DB design, chatbot architecture. **Read this first.** |
| [`sales_dashboard_schema.sql`](sales_dashboard_schema.sql) | Full PostgreSQL schema (tables, partitions, indexes, views, materialised views). |
| [`seed_named_queries.sql`](seed_named_queries.sql) | Seed data for the chatbot's pre-registered dashboard queries. |
| [`sample_data.sql`](sample_data.sql) | Optional demo data so every panel populates without the workbook. |
| [`etl/`](etl/) | The ETL pipeline — config-driven, auto-detects sheets/headers/columns, watches a folder. |
| [`backend/`](backend/) | FastAPI app + the Claude NL→SQL chatbot package. |
| [`dashboard/`](dashboard/) | Single-file GBRPL-style dashboard (Chart.js) + a floating chatbot widget. |
| [`docs/`](docs/) | Setup guide, API reference, and how the chatbot works. |
| `claude book for etl.xlsx` | The source workbook (sample data). |

The ETL pipeline and schema were the first build; the **backend, chatbot,
dashboard, and named-query seed are the serving layer** that completes the
architecture described in the design doc.

---

## Architecture at a glance

1. **ETL** ([`etl/`](etl/)) — `file_watcher.py` watches a folder; on a new
   `.xlsx` it runs `etl_engine.py`, which reads each sheet, auto-detects the
   header row, maps columns by name (resilient to reordering/renames via
   `etl_config.yaml`), derives fields (fiscal year, week/day), splits
   `SALE DATA` into invoice header + lines, and upserts into PostgreSQL.
   Materialised views are refreshed and every run is logged to `etl_runs`.

2. **Database** ([`sales_dashboard_schema.sql`](sales_dashboard_schema.sql)) —
   PostgreSQL with `sales_invoices` LIST-partitioned by fiscal year,
   pre-aggregated materialised views (`mv_monthly_sales`,
   `mv_customer_revenue`, `mv_omc_aging`) for fast reads, and a read-only role
   (`chatbot_reader`) for the chatbot.

3. **Backend** ([`backend/`](backend/)) — FastAPI. Serves the dashboard panels
   from pre-registered "named queries" (no LLM needed) and a `/api/chat`
   endpoint that uses Claude to translate questions into SQL. Generated SQL
   passes a guard (SELECT-only, no destructive keywords, row + time caps)
   before running on the read-only connection.

4. **Dashboard** ([`dashboard/`](dashboard/)) — a static page that renders KPI
   cards and charts and provides the chat box.

See [`docs/CHATBOT.md`](docs/CHATBOT.md) for the NL→SQL flow and its three
layers of SQL safety.

---

## Quickstart

Prerequisites: **PostgreSQL 15+**, **Python 3.10+**, and an **Anthropic API key**.

```bash
cd "Automation of Sales deck"

# 1. Create the database + schema + named-query seed
createdb salesdb
psql salesdb -f sales_dashboard_schema.sql
psql salesdb -f seed_named_queries.sql

# Optional: load demo data so every panel populates immediately
psql salesdb -f sample_data.sql

# 2. Create the read-only chatbot role (see sales_etl_architecture.md §4.5)
psql salesdb -c "CREATE ROLE chatbot_reader LOGIN PASSWORD 'change_me';
                 GRANT CONNECT ON DATABASE salesdb TO chatbot_reader;
                 GRANT USAGE ON SCHEMA public TO chatbot_reader;
                 GRANT SELECT ON ALL TABLES IN SCHEMA public TO chatbot_reader;
                 ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO chatbot_reader;"

# 3. Load the workbook
cd etl
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # set DB_URL and WATCH_FOLDER
export DB_URL="postgresql://localhost:5432/salesdb"
python file_watcher.py --run-once "../claude book for etl.xlsx"
deactivate && cd ..

# 4. Run the backend + dashboard
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # set ANTHROPIC_API_KEY, DB_URL, CHATBOT_DB_URL
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000/** for the dashboard. The full, annotated version
of these steps is in [`docs/SETUP.md`](docs/SETUP.md).

To keep the database current automatically, run the watcher instead of
`--run-once`:

```bash
cd etl && python file_watcher.py        # watches the folders in etl_config.yaml
```

---

## API summary

| Method & path | Purpose |
|---------------|---------|
| `GET  /api/health` | Liveness + DB/model status + fiscal years that have data |
| `GET  /api/sales-dashboard?fiscal_year=2025-26` | Full GBRPL-style report payload (all panels) |
| `GET  /api/timeline?granularity=daily\|weekly\|monthly` | Series for the sidebar comparison |
| `POST /api/refresh` | **Re-ingest the Excel workbook** and refresh the views (the UI's Refresh button) |
| `POST /api/chat` | Natural-language question → SQL → result + chart |
| `GET  /api/queries` / `POST /api/queries/{name}` | List / run pre-registered named queries |
| `POST /api/etl/run?file_path=…` | Trigger an ETL load of a specific file (admin) |

The dashboard ([`dashboard/index.html`](dashboard/index.html)) is a single-page
**website**:

- a **sidebar** with a Daily / Weekly / Monthly **timeline comparison** (period
  totals with ▲/▼ deltas),
- **individual KPI cards** that reveal a detail breakdown **on hover**,
- a **Refresh** button (top-right) that re-reads the workbook and reloads,
- a **floating chatbot bubble** (bottom-right — hover or click to open),
- and an FY selector that **auto-defaults to the latest year that has data**.

Full request/response shapes: [`docs/API.md`](docs/API.md).

---

## Security notes

- The chatbot connects with a **read-only PostgreSQL role**; even a jailbroken
  prompt cannot write.
- Generated SQL is validated (`backend/chatbot/sql_guard.py`) — SELECT/WITH
  only, no stacked statements, no destructive keywords, automatic `LIMIT`, and
  a per-query `statement_timeout`.
- Named-query parameters are **bound**, never string-concatenated.
- Secrets live in `.env` (git-ignored); only `.env.example` is committed.

---

## Extending

Adding a sheet, column, product, or OMC rarely needs code changes — see
[`sales_etl_architecture.md` §6](sales_etl_architecture.md) and the comment
header in [`etl/etl_config.yaml`](etl/etl_config.yaml). To add a dashboard
panel, insert a row into `chatbot_named_queries` (see
[`seed_named_queries.sql`](seed_named_queries.sql)) and add its name to
`DASHBOARD_PANELS` in [`backend/main.py`](backend/main.py).
