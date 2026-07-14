# GSAP — Greenergy Sales Analytics Platform (project context)

Excel → ETL → PostgreSQL → FastAPI → HTML dashboard, with a self-healing ETL and an NL→SQL chatbot.
The pipeline replicates how the source workbook `DB_Sales.xlsx` wires its own Excel dashboards
(raw sheets → hidden pivots → helper sheets → cross-sheet cell links), but against Postgres.

Everything below was verified end-to-end on 2026-07-08; the full findings are in
`docs/GSAP_Pipeline_Verification_Report_v1.0.docx`.

## Directory map

| Path | What it is |
|---|---|
| `DB_Sales.xlsx` | THE source workbook (17 sheets, live data through 09-Jun-2026). The only linked workbook. |
| `claude book for etl.xlsx` | Old trimmed copy — DELINKED. Do not re-point the pipeline at it. |
| `etl/` | Python ETL: `etl_engine.py` (orchestrator), `etl_config.yaml` (all sheet→table mappings), `db_loader.py`, `transformer.py`, `sheet_detector.py`, self-healing modules (`drift_*`, `self_healing_hook.py`, state in `etl/self_healing/`) |
| `backend/` | FastAPI app (`main.py`), dashboard payload builder (`dashboard_data.py`), chatbot, explorer. Config from `backend/.env`. Recreate `backend/.venv` on a new machine. |
| `dashboard/index.html` | Single-page dashboard (open directly in a browser; it calls `http://localhost:8000`). |
| `sales_dashboard_schema.sql` | Full DB schema (run once on a fresh DB). `seed_named_queries.sql` seeds chatbot queries. |
| `docs/` | GSAP documentation package (**written in PROPOSAL voice for stakeholders** — they have not been told V1 is built) + the as-built verification report. |

## Setting up on a new machine

1. **Postgres 17**, then: `createdb salesdb` and run `sales_dashboard_schema.sql` + `seed_named_queries.sql`.
   **On this (new) machine Postgres runs on the default port 5432**, and `backend/.env` has already
   been pre-set to 5432 for both `DB_URL` and `CHATBOT_DB_URL` (the old machine used 5433 — flip it
   back only if you ever return there). Also check the DB user in `DB_URL` matches an existing role
   on the new machine, and create the read-only role `chatbot_reader` if the schema didn't.
2. **Python venv**: `python3 -m venv backend/.venv && backend/.venv/bin/pip install -r backend/requirements.txt -r etl/requirements.txt`
   (venvs never survive a machine move — always recreate).
3. **Edit `backend/.env`** — three things matter:
   - `DB_URL=postgresql://<user>@127.0.0.1:5432/salesdb` (and the same port in `CHATBOT_DB_URL`)
   - `WORKBOOK_PATH=<ABSOLUTE path to DB_Sales.xlsx on the new machine>` ← must be updated, it is machine-specific
   - `GROQ_API_KEY` (chatbot; dashboard works without it)
4. **First data load** (also add one row per table check):
   ```bash
   cd "Automation of Sales deck"
   DB_URL=postgresql://<user>@127.0.0.1:5432/salesdb backend/.venv/bin/python - <<'EOF'
   import sys, os; sys.path.insert(0, os.path.abspath("etl"))
   from etl_engine import ETLEngine
   print(ETLEngine.from_config("etl/etl_config.yaml").run(os.path.abspath("DB_Sales.xlsx")))
   EOF
   ```
5. **Run**: `cd backend && .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000`
   then open `dashboard/index.html`. The Refresh button re-runs the ETL end-to-end.

No DB dump is needed when moving — every table is rebuilt from the workbook by one ETL run
(only `etl_runs` history and chatbot session logs are lost, which is fine).

## Wiring map (Excel → ETL id → table → dashboard)

| Excel (sheet · range) | ETL extraction | Table (rows) | Dashboard KPI/panel |
|---|---|---|---|
| `Sale24-25` B3:X — REMARK/Date/Qty/Gross | `sales_2425` | `legacy_sales` (2,540) | Today's Sales KPI, Daily Sales table, 5-day trend (FY 2024-25) |
| `sale data` A1:BD — invoice export | `sale_data` (split) | `sales_invoices` (10,164) + `sales_invoice_lines` (12,277) | Daily Sales for FY 2025-26/2026-27 (item groups), chatbot |
| `M-YTD` A29:C — daily series | `mytd` | `mytd_daily` (396) | MTD/YTD KPIs, Monthly table, Timeline widget |
| `M-YTD` S5:U17 — product pivot | `mytd_products` | `mytd_products` (11) | Product MTD/YTD table |
| `other` B2:Y — AR aging detail | `receivables` | `receivables_aging` (190/snapshot) | OMC Pending KPI + aging table |
| `other` AA5:AH11 — category pivot | `other_pending` | `other_pending` (5) | Payment Pending KPI + table |
| `T-P` S3:AC25 — PO tracker | `omc_po` | `omc_po_tracking` (35) | PO Delivered % KPI, Q1–Q3 cylinders, pie, breakdown |
| `T-P` G4:J8 — CC/Count/QTY/INV AMT truck block | `transport_truck` | `transport_status` (3) | Total Trucks KPI, In-Transit/At-Gate/Delivered, Daily Indent |
| `omc data` A1:AL — OMC invoices | `omc_data` | `omc_sales` (2,535) | chatbot, transport fallback |
| every other sheet | auto-discovery | `auto_*` (11 tables) | Data Explorer (⚡ badge) |

Config sheet names carry aliases for both workbooks' naming (`Sheet7`↔`T-P`, `SALES 24-25`↔`Sale24-25`, etc.).

## Fiscal-year behaviour (deliberate design)

The FY selector drives every year-aware widget from one value. Sources cover different years, so
panels answer from whichever source covers the selected year and show "No data found" otherwise:
- **2024-25** → ledger (`legacy_sales`); monthly/timeline fall back to ledger month sums.
- **2025-26 / 2026-27** → invoice data (`sales_invoices`+lines for daily; `mytd_daily` for MTD/YTD/timeline).
- The ledger sheet is frozen at 31-Mar-2025 by design (it is the FY 2024-25 ledger).

## Hard-won implementation rules (do not regress these)

- **Idempotency is proven and must stay**: re-running the ETL/Refresh any number of times leaves all
  counts unchanged. Mechanisms: upsert dedup keys; `replace` (truncate+reload) for snapshot tables
  (`omc_po_tracking`, `transport_status`, `auto_*`); `insert_new` + same-day-snapshot delete for
  `receivables_aging`; unique index `uq_sil_invoice_lines(invoice_id, item_code)` is **NULLS NOT DISTINCT**
  (plain unique lets NULL item_codes duplicate).
- Blank invoice numbers get synthetic keys `TXN-<transaction no>` (transformer `fallback` formula) —
  required because real OMC invoices have empty Invoice Number.
- The loader **self-seeds `item_groups`** for unseen groups (e.g. "Maize") before any load — never
  remove that or FK violations abort whole sheets.
- NaN/Inf must be nulled before `json.dumps` for `raw_source` JSONB (Postgres rejects bare NaN).
- `omc_sales.po_number` / `terminal_name` are TEXT (PO NO holds full addresses).
- ETL reads **cached values** (`data_only=True`) — the workbook's broken `#REF!`/external-link
  formulas cannot break ingestion. Do not "fix" this to read formulas.
- The backend has no `--reload`: restart uvicorn after editing backend code.
- macOS quirk from the old machine: after a reboot, a stale `postmaster.pid` can block Postgres —
  delete it and `brew services restart postgresql@17` (check the PID in the file isn't really postgres first).

## Status / pending

- V1 fully built + verified (2026-07-08). All 7 known defects fixed (see verification report §8).
- Pending: file-watcher as a service, self-healing registry JSON→Postgres, quarantine operator screen,
  V2 (local LLM + RAG + pgvector).
- **Docs voice**: the GSAP_*.docx package is written as a pre-implementation PROPOSAL (stakeholders
  haven't been told V1 exists). Keep any stakeholder-facing docs in that voice; the verification
  report is the exception (internal, as-built).
