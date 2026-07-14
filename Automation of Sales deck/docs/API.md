# API Reference

Base URL (default): `http://localhost:8000`

All request and response bodies are JSON. Interactive docs are available at
`/docs` (Swagger) and `/redoc` when the server is running.

---

## `GET /api/health`

Liveness probe and config summary.

**Response**

```json
{
  "status": "ok",
  "database_connected": true,
  "model": "claude-opus-4-8",
  "default_fiscal_year": "2025-26",
  "fiscal_years": ["2025-26", "2024-25"]
}
```

`database_connected` is `false` if the DB is unreachable; the endpoint still
returns `200` so it can be used as a basic liveness check. `fiscal_years` lists
the years that actually have data (sales + OMC), newest first; the dashboard
uses it to default the FY selector to the latest populated year so panels are
never blank when data exists.

---

## `GET /api/sales-dashboard`

The payload the GBRPL-style dashboard renders — every report panel for one
fiscal year, in one call. Each panel is independent and best-effort: a panel
whose backing data isn't loaded reports `ok: false` without failing the others.

**Query params**

| Param | Default | Notes |
|-------|---------|-------|
| `fiscal_year` | `DEFAULT_FISCAL_YEAR` | e.g. `2026-27` |

**Response (abridged)**

```json
{
  "fiscal_year": "2026-27",
  "panels": {
    "daily_sales":     { "ok": true, "date": "2026-06-09",
                         "products": [{ "product": "Ethanol", "value_cr": 1.4 }],
                         "grand_total_cr": 1.59 },
    "five_day_trend":  { "ok": true, "labels": ["2026-06-05", "…"], "values": [1.85, 5.32, 0.02, 4.67, 1.59] },
    "monthly_mtd_ytd": { "ok": true, "rows": [{ "month": "Jun", "mtd_cr": 28.21, "ytd_cr": 232.81 }] },
    "product_mtd_ytd": { "ok": true, "rows": […], "grand_total_mtd_cr": 28.21 },
    "omc_po_summary":  { "ok": true, "q1": 8102, "q2": 5582, "q3": 9490,
                         "po_total": 23174, "delivered": 18995, "balance": 4179,
                         "delivery_pct": 82.0, "pending_pct": 18.0 },
    "omc_po_detail":   { "ok": true, "rows": [{ "source": "Maize", "omc": "BPCL", "terminal": "Cochin", "…": 0 }] },
    "payment_pending": { "ok": true, "rows": [{ "omc": "BPCL", "b_0_30": null, "b_31_60": 3.25, "b_61_90": 0.6, "total_cr": 3.85 }],
                         "total_pending_cr": 6.54, "over_due_cr": 5.32 },
    "omc_pending":     { "ok": true, "rows": […], "total_pending_cr": 0.49 },
    "transport":       { "ok": true, "delivered": 2, "in_transit": 2, "at_gate": 2, "total_trucks": 7, "qty": 440, "amount": 820500000 }
  }
}
```

All Cr values are INR / 10,000,000; PO quantities are in KL. The `transport`
panel is derived from `omc_sales` by payment status (the schema has no dedicated
truck/indent tables).

---

## `GET /api/timeline`

Daily / weekly / monthly sales series for the dashboard sidebar's comparison
widget.

**Query params**

| Param | Default | Notes |
|-------|---------|-------|
| `granularity` | `daily` | `daily` (last 30 days), `weekly` (last 16 weeks), `monthly` (FY months) |
| `fiscal_year` | `DEFAULT_FISCAL_YEAR` | e.g. `2025-26` |

**Response**

```json
{
  "granularity": "monthly",
  "fiscal_year": "2025-26",
  "points": [{ "label": "Apr 2025", "value_cr": 1.30, "qty": 900.0 }],
  "current": 1.30,
  "previous": null,
  "delta_pct": null,
  "total_cr": 1.30
}
```

`current`/`previous`/`delta_pct` compare the last two points so the UI can show a
▲/▼ change.

---

## `POST /api/refresh`

Re-ingest the configured workbook (`WORKBOOK_PATH`) end-to-end — read every
sheet, transform, upsert, and refresh the materialised views — then the
dashboard reloads with the latest numbers. This is what the dashboard's
**Refresh** button calls. Requires the ETL dependencies (pandas, openpyxl,
pyyaml — included in `backend/requirements.txt`).

**Response**

```json
{
  "ok": true,
  "summary": {
    "workbook": "../claude book for etl.xlsx",
    "sheets": {
      "sale_data":  { "status": "SUCCESS", "rows_inserted": 54 },
      "omc_data":   { "status": "SUCCESS", "rows_inserted": 12 },
      "sales_2425": { "status": "SUCCESS", "rows_inserted": 6 },
      "receivables":{ "status": "SUCCESS", "rows_inserted": 9 },
      "omc_po":     { "status": "SUCCESS", "rows_inserted": 35 }
    }
  },
  "error": null
}
```

Returns `503` if `DB_URL` is unset, `400` if the workbook is missing.

---

## `POST /api/chat`

Ask a question in natural language. Claude generates a SQL `SELECT`, it is
validated and run on the read-only connection, and a chart spec is returned.

**Request**

```json
{
  "question": "Show month-wise DDGS sales for this year",
  "history": [
    { "role": "user", "content": "What were Ethanol sales this year?" },
    { "role": "assistant", "content": "₹12.4 Cr" }
  ]
}
```

`history` is optional — include prior turns so follow-ups like "...and for last
year?" resolve correctly.

**Response**

```json
{
  "ok": true,
  "question": "Show month-wise DDGS sales for this year",
  "explanation": "Monthly DDGS invoice value for FY 2025-26.",
  "sql": "SELECT month_label, mtd_inv_val ... LIMIT 50",
  "result": {
    "columns": ["month_label", "mtd_inv_val"],
    "rows": [["Apr-2025", 1250000.0], ["May-2025", 1380000.0]],
    "row_count": 2,
    "truncated": false
  },
  "chart": {
    "type": "bar",
    "title": "Monthly DDGS invoice value for FY 2025-26.",
    "labels": ["Apr-2025", "May-2025"],
    "datasets": [{ "label": "mtd_inv_val", "data": [1250000.0, 1380000.0] }],
    "columns": ["month_label", "mtd_inv_val"],
    "rows": [["Apr-2025", 1250000.0], ["May-2025", 1380000.0]]
  },
  "error": null
}
```

**Failure shapes** (always `200`, with `ok: false`):

| `error` text | Meaning |
|--------------|---------|
| `I can't answer that from the available sales data.` | Question is outside the schema |
| `Generated query was rejected by the safety check (…)` | SQL failed the guard |
| `The query failed to run: …` | Valid SQL but DB error (e.g. bad column) |
| `Could not generate a query: …` | Anthropic API / network failure |

`chart.type` is one of `bar`, `line`, `donut`, `kpi`, `table`, `stacked_bar`,
`grouped_bar`, `progress`. A `kpi` chart additionally carries a `kpis` array of
`{label, value}` objects.

---

## `GET /api/queries`

List the pre-registered named queries (the dashboard's building blocks). These
run stored SQL templates and **do not** call the LLM.

**Response**

```json
[
  {
    "query_name": "top_customers",
    "description": "Top 10 customers ranked by total invoice value for a fiscal year.",
    "param_names": ["fiscal_year"],
    "visualization_type": "bar"
  }
]
```

The seeded queries are: `mtd_ytd_summary`, `monthly_by_product`,
`top_customers`, `omc_payment_status`, `ar_aging_latest`, `omc_po_fulfilment`,
`daily_trend`, `overdue_120_plus`, `yoy_by_product`.

---

## `POST /api/queries/{query_name}`

Run a named query. Parameters are **bound**, never concatenated.

**Request**

```json
{ "params": { "fiscal_year": "2025-26" } }
```

Pass `{}` for queries with no parameters (e.g. `ar_aging_latest`,
`overdue_120_plus`, `yoy_by_product`).

**Response** — same shape as `/api/chat` but keyed to the named query:

```json
{
  "ok": true,
  "query_name": "top_customers",
  "description": "Top 10 customers ranked by total invoice value for a fiscal year.",
  "sql": "SELECT customer_name, total_inv_val ...",
  "result": { "columns": [...], "rows": [...], "row_count": 10, "truncated": false },
  "chart": { "type": "bar", "labels": [...], "datasets": [...] },
  "error": null
}
```

**Errors**

- `400` — unknown query name, or a required parameter is missing.
- `200` with `ok: false` — the query ran but failed (e.g. DB error).

---

## `GET /api/dashboard`

Run the standard panel set for a fiscal year in a single call. Used by the
dashboard UI on load.

**Query params**

| Param | Default | Notes |
|-------|---------|-------|
| `fiscal_year` | `DEFAULT_FISCAL_YEAR` | e.g. `2025-26` |

**Response**

```json
{
  "fiscal_year": "2025-26",
  "panels": {
    "mtd_ytd_summary": { "ok": true, "description": "...", "chart": { "type": "kpi", "kpis": [...] } },
    "top_customers":   { "ok": true, "description": "...", "chart": { "type": "bar",  ... } },
    "ar_aging_latest": { "ok": false, "error": "..." }
  }
}
```

Panels are best-effort: one failing panel does not fail the whole response.

---

## `POST /api/etl/run`

Trigger an ETL load of a single `.xlsx` file. Uses the full-access `DB_URL`
(not the read-only role). Intended for admin/manual backfill — protect it at the
proxy layer in production.

**Query params**

| Param | Notes |
|-------|-------|
| `file_path` | Absolute path to the workbook to load |

**Response**

```json
{ "ok": true, "summary": { "file": "...", "sheets": { "sale_data": { "status": "SUCCESS", "rows_inserted": 1234 } } }, "error": null }
```

**Errors**

- `503` — `DB_URL` not configured.
- `400` — file not found.
- `500` — ETL engine could not be loaded.

---

## Conventions

- All numeric values are returned as numbers (PostgreSQL `NUMERIC`/`Decimal` is
  converted to `float`); dates are ISO-8601 strings.
- Result sets are capped at `CHATBOT_MAX_ROWS` (default 1000); `truncated: true`
  signals the cap was hit.
- Every query runs under a `statement_timeout` (default 10 s,
  `CHATBOT_TIMEOUT_MS`).
