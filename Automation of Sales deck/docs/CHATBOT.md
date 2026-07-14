# How the NL→SQL Chatbot Works

The chatbot turns a plain-English question into a chart. It lives in
[`backend/chatbot/`](../backend/chatbot/) and is exposed through `POST /api/chat`.

```
question
   │
   ▼
┌──────────────────────────┐
│ nl_to_sql.py             │  Claude (claude-opus-4-8) with the schema context
│  → {answerable, sql,     │  injected as a cached system prompt; returns a
│     explanation,         │  STRUCTURED object (not free text).
│     chart_type}          │
└───────────┬──────────────┘
            ▼
┌──────────────────────────┐
│ sql_guard.py             │  Reject anything that isn't a single read-only
│  validate_sql()          │  SELECT/WITH. Strip fences/comments, block
│                          │  destructive keywords, force a LIMIT.
└───────────┬──────────────┘
            ▼
┌──────────────────────────┐
│ query_runner.py          │  Run on the read-only connection with
│  run_select()            │  statement_timeout + row cap; normalise values.
└───────────┬──────────────┘
            ▼
┌──────────────────────────┐
│ visualizer.py            │  Pick a chart type from the result shape
│  build_chart_spec()      │  (or honour the model's hint) → Chart.js spec.
└──────────────────────────┘
```

The orchestration lives in [`service.py`](../backend/chatbot/service.py)
(`ChatbotService.ask`).

---

## 1. Grounding the model — `schema_context.py`

On every request the model receives a system prompt built from
`build_schema_prompt()`. It contains:

- **Queryable objects** — the materialised views first (they're pre-aggregated
  and fast), then the raw fact tables, each with a one-line column summary. The
  model is told to prefer the views.
- **A business glossary** — `DDGS`, `OMC`, `inv_val`, `fiscal_year` format,
  `ageing_bucket` values, etc. Without this the model can't know that "DDGS"
  is an `item_group_name` or that fiscal years run April–March.
- **Rules** — one `SELECT` only, filter by `fiscal_year` when a year is named,
  default to `DEFAULT_FISCAL_YEAR` for "this year", cap rows, say so if the
  question can't be answered.

This prompt is large and stable, so it is sent with `cache_control:
{"type": "ephemeral"}` — repeated questions reuse the cached prefix and only
pay for the (small) question.

> **Keep this in sync with the schema.** If you add a table or column the
> chatbot should see, add it to `QUERYABLE_OBJECTS` (and the glossary if it
> introduces a new term). This is the only place the prompt is defined.

---

## 2. Structured generation — `nl_to_sql.py`

The model is asked for a structured object via the Messages API's
`output_config.format` (JSON schema), so the result is always parseable:

```json
{ "answerable": true,
  "sql": "SELECT ...",
  "explanation": "One-sentence description.",
  "chart_type": "bar" }
```

- **Model:** `claude-opus-4-8` by default (override with `ANTHROPIC_MODEL`).
- **Thinking:** adaptive, with `effort: "medium"` — enough reasoning to map a
  question onto the schema without excess latency.
- If the model sets `answerable: false` (or returns empty SQL), the service
  returns a friendly "can't answer that" rather than running anything.

The generated SQL is **never trusted** — it always goes through the guard next.

---

## 3. The SQL guard — `sql_guard.py`

`validate_sql()` is defence-in-depth on top of the read-only DB role. It:

1. Strips a markdown code fence if present, and strips SQL comments before
   inspection.
2. Removes a single trailing `;` and rejects anything with a remaining `;`
   (no stacked statements).
3. Requires the statement to start with `SELECT` or `WITH`.
4. Rejects any banned keyword as a whole word — `INSERT`, `UPDATE`, `DELETE`,
   `DROP`, `ALTER`, `CREATE`, `TRUNCATE`, `GRANT`, `COPY`, `SET`, `pg_sleep`,
   `pg_read_file`, `dblink`, … (see the full list in the module).
5. Appends `LIMIT <max_rows>` if the query has no `LIMIT`.

A rejected query never reaches the database; the user sees a safety-check
message.

---

## 4. Execution — `query_runner.py`

`run_select()` runs the guarded SQL on the read-only engine with two
session-level guards (`statement_timeout`, `default_transaction_read_only`),
caps the result at `max_rows`, and normalises values (`Decimal`→`float`,
dates→ISO strings) so the JSON serialises cleanly. It returns
`{columns, rows, row_count, truncated}`.

---

## 5. Visualization — `visualizer.py`

`build_chart_spec()` produces a Chart.js-ready spec. It honours an explicit
`hint` (the model's `chart_type`, or a named query's stored
`visualization_type`) when the data supports it, otherwise infers:

- single numeric row, no labels → **kpi**
- a date/month label column → **line**
- a single part-of-whole measure over few rows → **donut**
- otherwise → **bar**
- empty / no measures → **table**

The spec always includes `columns`/`rows` so the UI can fall back to a table.

---

## Named queries — the fast path

The standard dashboard questions don't need the LLM at all. They are stored in
the `chatbot_named_queries` table (seeded by
[`seed_named_queries.sql`](../seed_named_queries.sql)) as parameterised SQL
templates and run by [`named_queries.py`](../backend/chatbot/named_queries.py)
via `POST /api/queries/{name}`. Parameters are **bound** (`:fiscal_year`), so
these are both fast and injection-safe.

**Add a panel** without touching code: insert a row into
`chatbot_named_queries` with a `query_name`, a parameterised `sql_template`, its
`param_names`, and a `visualization_type`; then (optionally) add the name to
`DASHBOARD_PANELS` in [`backend/main.py`](../backend/main.py) so it shows on the
default dashboard.

---

## The three safety layers, together

1. **Read-only role** — the chatbot's DB connection (`chatbot_reader`) has only
   `SELECT`. Even a fully jailbroken prompt cannot write.
2. **SQL guard** — rejects non-SELECT, stacked statements, destructive
   keywords, and unbounded result sets before execution.
3. **Execution limits** — `statement_timeout` and a row cap bound cost and
   prevent runaway queries.

Plus: named-query parameters are bound, and session messages are logged to
`chatbot_messages` (per the schema) for audit.
