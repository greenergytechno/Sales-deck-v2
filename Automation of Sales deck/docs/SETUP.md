# Setup Guide

Step-by-step setup for the Sales Dashboard, from an empty PostgreSQL instance to
a running dashboard with the NL chatbot. Estimated time: ~15 minutes.

## Prerequisites

| Requirement | Notes |
|-------------|-------|
| PostgreSQL 15+ | TimescaleDB optional (only for very large datasets) |
| Python 3.10+ | For both the ETL pipeline and the backend |
| Anthropic API key | For the chatbot — get one at https://console.anthropic.com |
| `psql` / `createdb` | The standard Postgres client tools |

---

## 1. Create the database and schema

```bash
createdb salesdb

# Tables, partitions, indexes, views, materialised views
psql salesdb -f sales_dashboard_schema.sql

# Pre-registered chatbot/dashboard queries
psql salesdb -f seed_named_queries.sql

# Optional — demo data (FY 2026-27) so the dashboard shows numbers without the
# workbook. The June daily figures match the reference report.
psql salesdb -f sample_data.sql
```

Verify:

```bash
psql salesdb -c "\dt"          # should list sales_invoices, omc_sales, ...
psql salesdb -c "SELECT query_name FROM chatbot_named_queries ORDER BY query_name;"
```

You should see 9 named queries (`ar_aging_latest`, `daily_trend`,
`monthly_by_product`, `mtd_ytd_summary`, …).

---

## 2. Create the read-only chatbot role

The chatbot connects as a least-privilege role so it can only read. This is the
first of three safety layers (see [CHATBOT.md](CHATBOT.md)).

```sql
CREATE ROLE chatbot_reader LOGIN PASSWORD 'change_me_to_a_strong_password';
GRANT CONNECT ON DATABASE salesdb TO chatbot_reader;
GRANT USAGE ON SCHEMA public TO chatbot_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO chatbot_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO chatbot_reader;
```

Run it with `psql salesdb -f -` or paste into a `psql salesdb` session.

---

## 3. Load the workbook (ETL)

```bash
cd etl
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `etl/.env`:

```
DB_URL=postgresql://localhost:5432/salesdb
WATCH_FOLDER=/absolute/path/to/the/folder/you/drop/xlsx/into
```

Then do a one-off load of the sample workbook:

```bash
export $(grep -v '^#' .env | xargs)        # or use direnv / your shell of choice
python file_watcher.py --run-once "../claude book for etl.xlsx"
```

The log prints a per-sheet summary (`rows_read`, `rows_inserted`, …). Confirm
the data landed:

```bash
psql salesdb -c "SELECT fiscal_year, COUNT(*) FROM sales_invoices GROUP BY 1 ORDER BY 1;"
psql salesdb -c "SELECT * FROM etl_runs ORDER BY id DESC LIMIT 5;"
```

### Run the watcher continuously (optional)

To auto-load every time the workbook changes:

```bash
python file_watcher.py        # watches the paths in etl_config.yaml
```

It debounces rapid saves and only re-runs when the file content actually
changes (MD5). Logs go to stdout and `etl_watcher.log`.

> **Adapting to Excel changes** — if a column is renamed or a sheet is added,
> you usually only edit [`etl/etl_config.yaml`](../etl/etl_config.yaml); the
> header comment there explains each case.

---

## 4. Run the backend + dashboard

Use a **separate** virtualenv from the ETL one (different dependency set).

```bash
cd ../backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env`:

```
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-opus-4-8
DB_URL=postgresql://localhost:5432/salesdb
CHATBOT_DB_URL=postgresql://chatbot_reader:change_me_to_a_strong_password@localhost:5432/salesdb
DEFAULT_FISCAL_YEAR=2026-27
# Workbook the dashboard's Refresh button re-ingests:
WORKBOOK_PATH=/absolute/path/to/claude book for etl.xlsx
```

> The FY selector auto-defaults to the latest year that has data, so
> `DEFAULT_FISCAL_YEAR` only matters when the database is empty.

> **Re-running the schema** — `sales_dashboard_schema.sql` includes the unique
> indexes the ETL upserts require and a materialised-view fix. If you set the DB
> up from an earlier copy, drop and re-create it (or apply the new
> `CREATE UNIQUE INDEX` / `mv_monthly_sales` definitions) before loading data,
> or the workbook load will fail.

Start the server:

```bash
uvicorn main:app --reload --port 8000
```

- Dashboard UI: **http://localhost:8000/**
- Interactive API docs (Swagger): **http://localhost:8000/docs**
- Health check: **http://localhost:8000/api/health**

A healthy response looks like:

```json
{ "status": "ok", "database_connected": true,
  "model": "claude-opus-4-8", "default_fiscal_year": "2025-26" }
```

---

## 5. Smoke test

```bash
# The full report payload that the dashboard renders (no LLM needed)
curl -s "http://localhost:8000/api/sales-dashboard?fiscal_year=2026-27" \
  | python3 -c "import sys,json;d=json.load(sys.stdin);print({k:v['ok'] for k,v in d['panels'].items()})"

# A pre-registered dashboard query (no LLM, no API key needed)
curl -s -X POST http://localhost:8000/api/queries/top_customers \
  -H 'Content-Type: application/json' \
  -d '{"params": {"fiscal_year": "2025-26"}}' | jq '.result.row_count'

# The natural-language chatbot (uses the Anthropic API)
curl -s -X POST http://localhost:8000/api/chat \
  -H 'Content-Type: application/json' \
  -d '{"question": "Top 10 customers by invoice value this year"}' | jq '{ok, sql, explanation}'
```

If `/api/chat` returns an authentication error, check `ANTHROPIC_API_KEY`. If it
returns "database not configured", check `CHATBOT_DB_URL`/`DB_URL`.

---

## Troubleshooting

| Symptom | Likely cause / fix |
|---------|--------------------|
| `503 Database is not configured` | `DB_URL`/`CHATBOT_DB_URL` not set in `backend/.env` |
| `/api/chat` → auth error | `ANTHROPIC_API_KEY` missing or invalid |
| Chatbot answers "can't answer that" | Question outside the schema, or no data loaded for that year |
| `REFRESH MATERIALIZED VIEW ... CONCURRENTLY` fails on first load | MVs need a unique index + an initial non-concurrent refresh; re-run the load or `REFRESH MATERIALIZED VIEW mv_monthly_sales;` once |
| Empty dashboard panels | No rows for the selected fiscal year — pick another year or load data |
| ETL: "Sheet not found" | Sheet renamed — add the old/new name to `sheet_name_aliases` in `etl_config.yaml` |

---

## Production notes

- Put the API behind a reverse proxy (nginx/Caddy) and set `CORS_ORIGINS` to
  your dashboard's real origin instead of `*`.
- Run `uvicorn` under a process manager (systemd, supervisor) or with
  `--workers N`; the app is stateless apart from the DB connection pool.
- Keep `ANTHROPIC_API_KEY` and the DB password in your secrets manager, not in
  a committed file.
- The ETL watcher and the API are independent processes — run them separately.
