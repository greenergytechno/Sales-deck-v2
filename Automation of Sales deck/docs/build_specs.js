/* Generates five individual, ~2-page professional spec documents for GSAP:
   PRD, TRD, UI/UX Design Flow, Backend Schema, Implementation Plan.
   Run:  NODE_PATH=$(npm root -g) node docs/build_specs.js
*/
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  Header, Footer, AlignmentType, LevelFormat, TabStopType, TabStopPosition,
  HeadingLevel, BorderStyle, WidthType, ShadingType, VerticalAlign,
  PageNumber, ImageRun,
} = require("docx");

const CW = 9360;
const GREEN = "1F5C3D", GREEN2 = "2E6B4F", ZEBRA = "EDF4EF", GREY = "F2F2F2", AMBERBG = "FAEEDA";
const BORDER = { style: BorderStyle.SINGLE, size: 1, color: "BFC9C2" };
const BORDERS = { top: BORDER, bottom: BORDER, left: BORDER, right: BORDER };

const H2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const H3 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(t)] });
const P = (t) => new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 120, line: 268 }, children: [new TextRun({ text: t })] });
const PL = (l, r) => new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 110, line: 268 }, children: [new TextRun({ text: l + "  ", bold: true }), new TextRun({ text: r })] });
const BULLET = (t) => new Paragraph({ numbering: { reference: "b", level: 0 }, spacing: { after: 50, line: 264 }, children: [new TextRun({ text: t })] });

function cell(text, w, o = {}) {
  const runs = Array.isArray(text) ? text : [new TextRun({ text: String(text), bold: !!o.bold, color: o.color, size: o.size || 18 })];
  return new TableCell({
    width: { size: w, type: WidthType.DXA }, borders: BORDERS,
    shading: o.fill ? { fill: o.fill, type: ShadingType.CLEAR } : undefined,
    margins: { top: 50, bottom: 50, left: 100, right: 100 },
    verticalAlign: VerticalAlign.CENTER, columnSpan: o.span,
    children: [new Paragraph({ alignment: o.align || AlignmentType.LEFT, spacing: { after: 0 }, children: runs })],
  });
}
function TBL(headers, rows, widths) {
  const head = new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, widths[i], { bold: true, color: "FFFFFF", fill: GREEN })) });
  const trs = rows.map((r, ri) => new TableRow({ children: r.map((c, ci) => cell(c, widths[ci], { fill: ri % 2 ? ZEBRA : undefined })) }));
  return new Table({ width: { size: CW, type: WidthType.DXA }, columnWidths: widths, rows: [head, ...trs] });
}
function pngSize(file) { const b = fs.readFileSync(file); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) }; }
function IMG(file, caption) {
  const abs = path.join(__dirname, file); const { w, h } = pngSize(abs);
  const width = 624, height = Math.round((width * h) / w);
  const els = [new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 80, after: 30 },
    children: [new ImageRun({ type: "png", data: fs.readFileSync(abs), transformation: { width, height },
      altText: { title: caption || "d", description: caption || "d", name: caption || "d" } })] })];
  if (caption) els.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 }, children: [new TextRun({ text: caption, italics: true, size: 17, color: "666666" })] }));
  return els;
}
function titleBlock(m) {
  return [
    new Paragraph({ spacing: { after: 20 }, children: [new TextRun({ text: "Greenergy · Sales Analytics Internship Project", bold: true, size: 17, color: GREEN })] }),
    new Paragraph({ spacing: { after: 12 }, children: [new TextRun({ text: m.title, bold: true, size: 34, color: "111111" })] }),
    new Paragraph({ spacing: { after: 8 }, children: [new TextRun({ text: m.subtitle, italics: true, size: 22, color: "555555" })] }),
    new Paragraph({ spacing: { after: 120 }, children: [new TextRun({ text: "Prepared by [Your Name] · Intern", size: 19, color: "555555" })] }),
    new Table({ width: { size: CW, type: WidthType.DXA }, columnWidths: [3000, 2200, 2160, 2000], rows: [new TableRow({ children: [
      cell([new TextRun({ text: "Product: ", bold: true, size: 16 }), new TextRun({ text: "GSAP", size: 16 })], 3000, { fill: GREY }),
      cell([new TextRun({ text: "Version: ", bold: true, size: 16 }), new TextRun({ text: "1.0 (Draft)", size: 16 })], 2200, { fill: GREY }),
      cell([new TextRun({ text: "Status: ", bold: true, size: 16 }), new TextRun({ text: "Draft for review", size: 16, color: "B26A00" })], 2160, { fill: AMBERBG }),
      cell([new TextRun({ text: "Date: ", bold: true, size: 16 }), new TextRun({ text: "18 Jun 2026", size: 16 })], 2000, { fill: GREY }),
    ] })] }),
    new Paragraph({ spacing: { before: 60, after: 140 }, border: { bottom: { style: BorderStyle.SINGLE, size: 10, color: GREEN, space: 1 } }, children: [new TextRun("")] }),
    new Paragraph({ spacing: { after: 120 }, shading: { fill: AMBERBG, type: ShadingType.CLEAR }, children: [
      new TextRun({ text: "This is a draft I put together while planning the project. I'm sharing it for feedback and approval before I start building. ", bold: true, size: 18 }),
      new TextRun({ text: m.note, size: 18 }) ] }),
  ];
}

function buildDoc(m, children) {
  return new Document({
    creator: "Greenergy Technologies — Platform Engineering",
    title: m.title,
    styles: {
      default: { document: { run: { font: "Arial", size: 22 } } },
      paragraphStyles: [
        { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: 24, bold: true, color: GREEN }, paragraph: { spacing: { before: 200, after: 90 }, outlineLevel: 1, keepNext: true } },
        { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true, run: { size: 21, bold: true, color: "333333" }, paragraph: { spacing: { before: 120, after: 60 }, outlineLevel: 2, keepNext: true } },
      ],
    },
    numbering: { config: [{ reference: "b", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 540, hanging: 260 } } } }] }] },
    sections: [{
      properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1080, right: 1320, bottom: 1080, left: 1320 } }, titlePage: true },
      headers: {
        default: new Header({ children: [new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: "1F5C3D", space: 2 } }, children: [new TextRun({ text: "GSAP — " + m.title, size: 15, color: "667066" })] })] }),
        first: new Header({ children: [new Paragraph({ children: [new TextRun("")] })] }),
      },
      footers: {
        default: new Footer({ children: [new Paragraph({ tabStops: [{ type: TabStopType.RIGHT, position: TabStopPosition.MAX }], border: { top: { style: BorderStyle.SINGLE, size: 4, color: "CCCCCC", space: 2 } }, children: [
          new TextRun({ text: "\tPage ", size: 15, color: "888888" }), new TextRun({ children: [PageNumber.CURRENT], size: 15, color: "888888" }),
          new TextRun({ text: " of ", size: 15, color: "888888" }), new TextRun({ children: [PageNumber.TOTAL_PAGES], size: 15, color: "888888" }),
        ] })] }),
        first: new Footer({ children: [new Paragraph({ tabStops: [{ type: TabStopType.RIGHT, position: TabStopPosition.MAX }], children: [
          new TextRun({ text: "\tPage ", size: 15, color: "888888" }), new TextRun({ children: [PageNumber.CURRENT], size: 15, color: "888888" }),
          new TextRun({ text: " of ", size: 15, color: "888888" }), new TextRun({ children: [PageNumber.TOTAL_PAGES], size: 15, color: "888888" }),
        ] })] }),
      },
      children: [...titleBlock(m), ...children],
    }],
  });
}

// =====================================================================
// 1. PRODUCT REQUIREMENTS DOCUMENT
// =====================================================================
const prd = [
  H2("1. Purpose & Background"),
  P("Greenergy’s consolidated commercial picture — invoiced sales, month-to-date and year-to-date performance, customer receivables ageing and OMC purchase-order fulfilment — currently lives in a single, frequently hand-edited Excel workbook that is circulated by email. I propose the Greenergy Sales Analytics Platform (GSAP): a system that automatically ingests that workbook into a governed warehouse and serves it through a self-service dashboard and a plain-English chatbot. This document defines what the product must do and why; the technical approach is covered separately in the Technical Requirements Document."),
  H2("2. Goals & Non-Goals"),
  PL("Goals.", "Eliminate manual report preparation; make the commercial truth of the business available on demand; let non-analysts answer their own questions safely; and keep the pipeline working when the workbook’s structure changes, without engineering intervention for routine edits."),
  PL("Non-goals.", "Replacing the upstream systems that produce the workbook; acting as a system of record or ledger; write-back to any source; and (for this release) end-user authentication, which is proposed as a later access-layer phase."),
  H2("3. Target Users & Personas"),
  TBL(["Persona", "Needs", "How GSAP serves them"], [
    ["Commercial leader", "Fast view of sales, mix and exposure", "Dashboard KPIs + ad-hoc chatbot questions"],
    ["Finance / credit controller", "Receivables ageing and OMC payment status", "Dedicated panels + drill-down"],
    ["Sales analyst", "Ad-hoc slicing without building reports", "Natural-language queries with transparent SQL"],
    ["Platform operator", "Reliable, auditable ingestion", "Self-healing ETL with run audit and quarantine"],
  ], [2400, 3360, 3600]),
  H2("4. Product Scope"),
  H3("In scope"),
  ...["Automated ingestion of the six known worksheets with header detection and name-based column mapping.",
    "Standard panels: MTD/YTD, product mix, top customers, OMC payment status, receivables ageing, daily trend.",
    "Daily/weekly/monthly timeline comparison and an on-demand refresh that re-ingests the workbook.",
    "A governed natural-language chatbot that writes read-only SQL and returns an answer and a chart.",
    "Self-healing of routine schema drift (rename, reorder, add) with quarantine of breaking changes."].map(BULLET),
  H3("Out of scope (this release)"),
  ...["User authentication, RBAC and report export (proposed for the access-layer phase).",
    "Real-time/streaming ingestion; ingestion is batch, per workbook.",
    "The Version 2 private-LLM, RAG and vector-database capability (separate proposal)."].map(BULLET),
  H2("5. Functional Requirements (priority: M=Must, S=Should, C=Could)"),
  TBL(["ID", "Requirement", "Pri"], [
    ["PR-01", "Auto-ingest a new workbook dropped in a watched folder.", "M"],
    ["PR-02", "Detect each sheet and its header row; map columns by name with aliases.", "M"],
    ["PR-03", "Derive fiscal year (Apr–Mar) and split invoice header/lines.", "M"],
    ["PR-04", "De-duplicate by upsert on natural keys; snapshot receivables.", "M"],
    ["PR-05", "Serve the six standard dashboard panels for a selected fiscal year.", "M"],
    ["PR-06", "Provide daily/weekly/monthly timeline comparison with deltas.", "S"],
    ["PR-07", "Provide a refresh control that re-ingests and reloads panels.", "M"],
    ["PR-08", "Default the year selector to the latest year that has data.", "S"],
    ["PR-09", "Answer plain-English questions with a chart and the SQL used.", "M"],
    ["PR-10", "Guarantee the chatbot can never modify data (read-only + guard).", "M"],
    ["PR-11", "Self-heal routine drift; quarantine breaking changes with an alert.", "M"],
    ["PR-12", "Record every ingestion run for audit (rows, status, duration).", "M"],
  ], [900, 7460, 1000]),
  H2("6. Success Metrics"),
  TBL(["Metric", "Target"], [
    ["Manual report effort per cycle", "< 5 minutes of review (from hours)"],
    ["Standard panel latency (p95)", "< 2 seconds"],
    ["Routine drift handled automatically", "Rename, reorder, add (remove → quarantined)"],
    ["Silent data loss", "Zero"],
    ["NL question accuracy (defined set)", "≥ 90%"],
  ], [4600, 4760]),
  H2("7. Assumptions & Dependencies"),
  ...["The workbook remains the authoritative source and changes incrementally rather than being wholly redesigned.",
    "A PostgreSQL instance and (for the chatbot) a language-model API key are available per environment.",
    "Dashboard users are within the corporate network until the access layer is delivered."].map(BULLET),
];

// =====================================================================
// 2. TECHNICAL REQUIREMENTS DOCUMENT
// =====================================================================
const trd = [
  H2("1. Overview & Proposed Architecture"),
  P("I'm planning GSAP as a layered, one-directional pipeline: the Excel workbook is read by a self-healing ETL stage into a PostgreSQL warehouse, then served by a FastAPI application to a web dashboard and a safe, read-only chatbot. Each layer does one job and hands off to the next, so I can work on (and change) one layer without breaking the others."),
  ...IMG("img/arch_overview.png", "Figure 1 — Proposed end-to-end architecture."),
  H2("2. Technology Stack"),
  TBL(["Layer", "Technology", "Rationale"], [
    ["ETL", "Python 3.10+, pandas, openpyxl, SQLAlchemy, watchdog, PyYAML", "Config-driven, robust spreadsheet handling"],
    ["Warehouse", "PostgreSQL 15+ (partitioning, materialised views, pg_trgm)", "Scale, fast reads, fuzzy search"],
    ["Backend", "FastAPI, Uvicorn, Pydantic", "Typed, async, lightweight serving"],
    ["AI (V1)", "Hosted Claude (claude-opus-4-8) for NL→SQL", "Strong reasoning; schema-only egress"],
    ["AI (V2)", "Self-hosted LLM + RAG + pgvector", "Zero data egress, autonomous mapping"],
    ["Frontend", "Static HTML + Chart.js", "Zero build step, easy to host"],
  ], [1500, 5060, 2800]),
  H2("3. Non-Functional Requirements"),
  TBL(["Category", "Requirement"], [
    ["Performance", "Standard panels < 2s p95; schema prompt cached; named queries avoid LLM calls."],
    ["Scalability", "Invoice fact partitioned by fiscal year; materialised views; documented path to 10M+ rows."],
    ["Security", "Read-only DB role for analytics; SQL guard; secrets in env files; schema-only model egress."],
    ["Reliability", "Per-sheet isolation; idempotent upserts; best-effort self-healing cannot abort a load."],
    ["Availability", "Stateless backend, horizontally scalable; target 99.5% in business hours."],
    ["Maintainability", "YAML-driven ingestion; small modules; learned aliases externalised to an overlay."],
    ["Observability", "Structured run/query logs; drift and quarantine events logged with context."],
  ], [1700, 7660]),
  H2("4. Interfaces & Integrations"),
  PL("HTTP API.", "JSON endpoints for health, dashboard, timeline, refresh, named queries and chat; an admin endpoint triggers ingestion of a specific file."),
  PL("Language model.", "Called only for NL→SQL, with structured output; only schema metadata and the user’s question are sent — never row data. Version 2 replaces this with a private, in-house model."),
  PL("Database access.", "Two roles: a write-capable role for ingestion/admin and a read-only role for the chatbot and dashboard reads."),
  H2("5. Data & Storage"),
  P("Source data is the six-sheet workbook. The warehouse is a star schema with partitioned facts and pre-aggregated materialised views; operational tables hold the ingestion audit, the schema-drift baseline and the quarantine queue. Full table definitions are in the Backend Schema document."),
  H2("6. Constraints & Assumptions"),
  ...["Analytics must be read-only at the database regardless of model behaviour — a hard control.",
    "Self-healing actions are restricted to additive, reversible schema changes; destructive changes are escalated.",
    "Version 1 uses a hosted model over the network; Version 2 removes external egress entirely.",
    "Deployable on-premise or in any cloud using standard Python, PostgreSQL and static assets."].map(BULLET),
];

// =====================================================================
// 3. UI/UX DESIGN FLOW
// =====================================================================
const ux = [
  H2("1. Design Principles"),
  ...["Answer-first: the most important numbers are visible on load, with detail on demand.",
    "Zero learning curve: anyone can ask a question in plain English; no SQL or training required.",
    "Transparency builds trust: the chatbot always shows the SQL behind an answer.",
    "Always-available fallback: every answer is also presented as a table, never a chart-only result.",
    "Accessible by default: sufficient contrast, keyboard navigation, and tabular equivalents for charts."].map(BULLET),
  H2("2. Primary User Flow"),
  P("The proposed experience is a single dashboard page with an embedded chat assistant. The flow below shows the main path from opening the dashboard to receiving an answer, including the refresh loop that re-ingests the latest workbook."),
  ...IMG("img/ux_flow.png", "Figure 1 — Proposed primary user flow."),
  H2("3. Screen Inventory"),
  TBL(["Screen / Region", "Purpose", "Key elements"], [
    ["Dashboard (main)", "At-a-glance commercial picture", "KPI cards, charts, fiscal-year selector"],
    ["Timeline sidebar", "Period comparison", "Daily/weekly/monthly toggle, up/down deltas"],
    ["KPI card (hover)", "Reveal the breakdown behind a headline", "Detail tooltip on hover"],
    ["Chatbot widget", "Ask questions in plain English", "Chat bubble, input, answer + chart + SQL"],
    ["Refresh control", "Re-ingest the latest workbook", "Button with progress + reload"],
    ["Login (planned)", "Authenticated access (access layer)", "Email/password, session"],
  ], [2300, 3460, 3600]),
  H2("4. Key Interactions"),
  PL("Open & default.", "On load the dashboard auto-selects the latest fiscal year that has data, so panels are never blank when data exists."),
  PL("Drill & compare.", "Hovering a KPI reveals its breakdown; the sidebar switches granularity and shows deltas versus the prior period."),
  PL("Ask & answer.", "The user types a question; the assistant replies with a chart and the SQL it ran. Empty or unanswerable questions return a clear, friendly message."),
  PL("Refresh.", "A single control re-ingests the workbook end-to-end and reloads every panel with the latest numbers."),
  H2("5. Visual & Style Guidelines"),
  P("A calm, professional aesthetic: a restrained green-led palette, generous whitespace, flat surfaces (no heavy shadows or gradients), one or two type sizes per view, and consistent card components. Charts use a small, colour-blind-safe categorical palette with direct labelling where possible."),
  H2("6. Accessibility"),
  P("The interface targets WCAG 2.1 AA: text and UI contrast meet AA ratios, all actions are keyboard-reachable, focus states are visible, and every chart’s data is available in an equivalent table for assistive technology."),
];

// =====================================================================
// 4. BACKEND SCHEMA
// =====================================================================
const schema = [
  H2("1. Overview"),
  P("The proposed warehouse is a PostgreSQL 15 star schema. Dimension tables describe customers, products, item groups and fiscal years; fact tables hold invoices and lines, OMC sales and receivables-ageing snapshots. The invoice fact is list-partitioned by fiscal year, and materialised views pre-aggregate the common questions. Operational tables hold the ingestion audit, the self-healing baseline and the quarantine queue."),
  ...IMG("img/erd.png", "Figure 1 — Proposed entity-relationship diagram."),
  H2("2. Core Tables"),
  TBL(["Table", "Type", "Key columns", "Notes"], [
    ["customers", "Dimension", "customer_code (PK), gstin, state, is_omc", "Full-text search vector"],
    ["products", "Dimension", "item_code (PK), item_group_name (FK)", "Grouped for aggregation"],
    ["item_groups", "Dimension", "item_group_name (PK)", "Ethanol, DDGS, DWGS, CO2…"],
    ["fiscal_years", "Dimension", "fiscal_year (PK), start/end", "Partition key source"],
    ["sales_invoices", "Fact", "id (PK), invoice_number, posting_date", "Partitioned by fiscal_year"],
    ["sales_invoice_lines", "Fact", "invoice_id (FK), item_code (FK)", "Line detail"],
    ["omc_sales", "Fact", "invoice_number (PK), omc, ageing_bucket", "BPCL/HPCL/IOCL deals"],
    ["receivables_aging", "Fact", "snapshot_date, customer_name, balance_due", "Append-only snapshots"],
  ], [2200, 1300, 3760, 2100]),
  H2("3. Self-Healing & Operational Tables"),
  TBL(["Table", "Purpose"], [
    ["etl_runs", "Ingestion audit: source file, rows read/inserted/updated, status, duration."],
    ["etl_schema_registry", "Remembered baseline shape per sheet (drift detection); JSON profile."],
    ["quarantine_log", "Open records of breaking changes awaiting human review (nothing dropped silently)."],
    ["chatbot_named_queries", "Pre-registered, parameter-bound SQL templates powering standard panels."],
  ], [2600, 6760]),
  H2("4. Keys, Partitioning & Indexing"),
  ...["Facts upsert on natural keys (invoice_number, voucher_no); receivables append on snapshot_date.",
    "sales_invoices is LIST-partitioned by fiscal_year; a new year is one DDL statement.",
    "Indexes: posting_date and (fiscal_year, posting_date) for date filters and YTD; item_group_name for product aggregation; GIN on customer search_vector for chatbot lookups.",
    "Materialised views (mv_monthly_sales, mv_customer_revenue, mv_omc_aging) refresh after each load."].map(BULLET),
  H2("5. Access Roles"),
  PL("Write role.", "Used by ingestion and admin actions; can create additive columns during self-healing."),
  PL("Read-only role (chatbot_reader).", "Used by the chatbot and dashboard reads; cannot write, by design — the first line of the analytics safety model."),
  H2("6. Planned (Access Layer)"),
  P("A users / roles / permissions / audit_logs schema is proposed for the access-layer phase to support authentication, RBAC and user-action auditing; it is additive and does not affect the analytical tables."),
];

// =====================================================================
// 5. IMPLEMENTATION PLAN
// =====================================================================
const impl = [
  H2("1. Approach"),
  P("This is a solo build. As the intern assigned to the project, I will design, develop, test, document and demonstrate the Greenergy Sales Analytics Platform single-handedly over a focused two-to-three-week window of roughly fifteen working days. The plan is deliberately lean: I will stand up a thin end-to-end slice early — workbook in, one panel out — and then deepen each layer, committing working software every day so there is always something runnable to show. Mature libraries are reused rather than rebuilt, and a supervising engineer reviews the safety-critical parts and helps unblock. Anything beyond the must-have core is recorded as a follow-up rather than attempted in this window."),
  H2("2. Scope & Priorities"),
  P("To fit one developer into three weeks, scope is held to the must-have core: automated ingestion, the self-healing ETL, the PostgreSQL warehouse, the standard dashboard panels, and the governed chatbot. User authentication and role-based access, report export, and the Version 2 private-LLM / RAG / vector-database capability are explicitly out of scope for this build and are carried as follow-ups."),
  H2("3. Three-Week Schedule (~15 working days)"),
  TBL(["Day", "Focus", "Deliverable"], [
    ["W1 · D1", "Set up repo, Python and PostgreSQL; analyse the six-sheet workbook", "Working environment; schema design notes"],
    ["W1 · D2", "Build the database schema (tables, partitions, views, seed)", "Schema created; sample data loaded"],
    ["W1 · D3", "ETL extract: sheet & header detection, config-driven column mapping", "Sheets parse into clean dataframes"],
    ["W1 · D4", "ETL load: upsert/de-dup, header–line split, run audit, file watcher", "Workbook loads end-to-end"],
    ["W1 · D5", "Self-healing core: profiler, schema registry, drift detector", "Drift (including renames) detected"],
    ["W2 · D6", "Self-healing healer + integrate into the ETL engine", "Renames learned, columns added, breaks quarantined"],
    ["W2 · D7", "FastAPI backend: health, dashboard, timeline, named queries", "Panels served from the warehouse"],
    ["W2 · D8", "Chatbot: NL→SQL, SQL guard, read-only runner, chart picker", "Guarded questions answered"],
    ["W2 · D9", "Dashboard UI: KPI cards, timeline, charts, refresh control", "Dashboard renders live data"],
    ["W2 · D10", "Wire the chatbot widget; full end-to-end smoke test", "Working vertical slice"],
    ["W3 · D11", "Testing: ETL, self-healing, chatbot, SQL guard; fix defects", "Core tests passing"],
    ["W3 · D12", "Drift verification + edge cases; quick performance & security pass", "Hardened pipeline"],
    ["W3 · D13", "Documentation: setup guide, API notes, README, configuration", "Documentation complete"],
    ["W3 · D14", "Polish; review with mentor (UAT-style); apply fixes", "Sign-off-ready build"],
    ["W3 · D15", "Final demo, handover and buffer; capture Version 2 ideas", "V1 complete; demo delivered"],
  ], [950, 4250, 4160]),
  H2("4. Key Checkpoints"),
  TBL(["Checkpoint", "By"], [
    ["Database and schema ready", "End of Day 2"],
    ["Workbook ingests; drift detection working", "End of Day 5"],
    ["Self-healing live inside the pipeline", "End of Day 6"],
    ["Chatbot answers questions (guarded, read-only)", "End of Day 8"],
    ["Dashboard working end-to-end", "End of Day 10"],
    ["Tested, documented and demo delivered", "End of Day 15"],
  ], [6200, 3160]),
  H2("5. Roles & Responsibilities"),
  TBL(["Role", "Responsibility"], [
    ["Intern (project owner — me)", "All design, development, testing, documentation and the final demo"],
    ["Supervising engineer / mentor", "Review of safety-critical code (SQL guard, read-only role); guidance; unblocking"],
    ["Manager / Product Owner", "Approves scope, reviews the demo, accepts the build"],
  ], [3100, 6260]),
  H2("6. Top Risks & Mitigations"),
  TBL(["Risk", "Mitigation"], [
    ["Single developer — illness or a blocker stalls everything", "Commit working software daily; keep a thin slice always running; regular mentor check-ins"],
    ["Three weeks is aggressive for the full scope", "Strict must-have focus; defer auth, export and V2; reuse libraries; timebox spikes"],
    ["Limited review with one pair of hands", "Mentor reviews safety-critical code; automated tests catch regressions"],
    ["Workbook or data-access delay", "Build against sample data so progress never waits on inputs"],
    ["LLM API key or access not ready", "Named-query panels work without the LLM; request the key on Day 1"],
    ["Unfamiliar technology slows a task", "Timeboxed learning; ask the mentor early; choose the simplest approach that works"],
  ], [3300, 6060]),
  H2("7. Definition of Done"),
  ...["Workbook ingests end-to-end; self-healing demonstrated on rename, reorder, add and remove with zero silent data loss.",
    "Dashboard panels load within the latency target; the chatbot answers the demo question set with read-only, guarded SQL.",
    "Core tests pass; setup and configuration are documented; the final demo is delivered and accepted by the mentor and manager."].map(BULLET),
  H2("8. Assumptions"),
  ...["Full-time focus across the three-week window, with a mentor available for review and unblocking.",
    "PostgreSQL and (for the chatbot) a language-model API key are provided; a sample workbook is available from Day 1.",
    "Auth/RBAC, report export and the Version 2 capability are out of scope for this build and tracked as follow-ups."].map(BULLET),
];

// =====================================================================
// EMIT
// =====================================================================
const DOCS = [
  ["Product Requirements Document (PRD)", "Greenergy Sales Analytics Platform — Self-Healing ETL & Conversational Analytics", "This is my first pass at what the product should do and who it's for. I'd really value your feedback before I lock it in.", prd, "PRD"],
  ["Technical Requirements Document (TRD)", "Architecture, stack, interfaces and non-functional requirements", "This is how I'm planning to build it. I'd like a sanity check on the approach before I get started.", trd, "TRD"],
  ["UI/UX Design Flow", "Dashboard & chatbot — the experience I'm planning", "This is what I'm planning the screens and the flow to look like. I'll add real screenshots once it's built.", ux, "UIUX"],
  ["Backend Schema", "PostgreSQL warehouse, self-healing & operational tables", "This is the data model I'm planning to use. I'll create the actual tables during the build.", schema, "BackendSchema"],
  ["Implementation Plan", "My solo build plan as the intern — about 2 to 3 weeks", "My plan to build and demo this on my own, as the intern, in roughly 2–3 weeks. Feedback welcome before I begin.", impl, "ImplementationPlan"],
];

(async () => {
  for (const [title, subtitle, note, body, slug] of DOCS) {
    const doc = buildDoc({ title, subtitle, note }, body);
    const buf = await Packer.toBuffer(doc);
    const out = `docs/GSAP_${slug}_v1.0.docx`;
    fs.writeFileSync(out, buf);
    console.log(`Wrote ${out} (${(buf.length / 1024).toFixed(0)} KB)`);
  }
})();
