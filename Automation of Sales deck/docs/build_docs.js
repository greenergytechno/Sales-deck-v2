/* Generates the Greenergy Sales Analytics Platform (GSAP) project documentation
   package as a single professional .docx. Run with:
     NODE_PATH=$(npm root -g) node docs/build_docs.js
*/
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  Header, Footer, AlignmentType, LevelFormat, TabStopType, TabStopPosition,
  TableOfContents, HeadingLevel, BorderStyle, WidthType, ShadingType,
  VerticalAlign, PageNumber, PageBreak, ImageRun,
} = require("docx");

// ---------- palette / metrics ----------
const CW = 9360;                 // content width (US Letter, 1in margins)
const GREEN = "1F5C3D";          // header fill
const GREEN2 = "2E6B4F";         // accents
const ZEBRA = "EDF4EF";          // alt row
const GREY = "F2F2F2";
const BORDER = { style: BorderStyle.SINGLE, size: 1, color: "BFC9C2" };
const BORDERS = { top: BORDER, bottom: BORDER, left: BORDER, right: BORDER };

// ---------- inline helpers ----------
const body = [];
const push = (...els) => els.forEach((e) => body.push(e));

function H1(t) { return new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] }); }
function H2(t) { return new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] }); }
function H3(t) { return new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(t)] }); }

function P(text) {
  return new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    spacing: { after: 140, line: 276 },
    children: [new TextRun({ text })],
  });
}
// paragraph with a bold lead label: "Label — rest"
function PL(label, rest) {
  return new Paragraph({
    alignment: AlignmentType.JUSTIFIED,
    spacing: { after: 140, line: 276 },
    children: [new TextRun({ text: label + "  ", bold: true }), new TextRun({ text: rest })],
  });
}
function BULLET(text, level = 0) {
  return new Paragraph({
    numbering: { reference: "bullets", level },
    spacing: { after: 60, line: 268 },
    children: [new TextRun({ text })],
  });
}
function PB() { return new Paragraph({ children: [new PageBreak()] }); }
function SP() { return new Paragraph({ spacing: { after: 60 }, children: [new TextRun("")] }); }

// monospace-ish block (for code / diagrams)
function MONO(lines) {
  return lines.map((ln, i) =>
    new Paragraph({
      spacing: { after: i === lines.length - 1 ? 140 : 0, line: 240 },
      shading: { fill: GREY, type: ShadingType.CLEAR },
      children: [new TextRun({ text: ln || " ", font: "Consolas", size: 17 })],
    })
  );
}

function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
}
// Embed a PNG centred, scaled to content width, with an italic caption.
function IMG(file, caption) {
  const abs = path.join(__dirname, file);
  const { w, h } = pngSize(abs);
  const width = 624;                 // ~content width at 96dpi (9360 DXA)
  const height = Math.round((width * h) / w);
  const els = [new Paragraph({
    alignment: AlignmentType.CENTER, spacing: { before: 120, after: 40 },
    children: [new ImageRun({
      type: "png", data: fs.readFileSync(abs),
      transformation: { width, height },
      altText: { title: caption || "diagram", description: caption || "diagram", name: caption || "diagram" },
    })],
  })];
  if (caption) els.push(new Paragraph({
    alignment: AlignmentType.CENTER, spacing: { after: 180 },
    children: [new TextRun({ text: caption, italics: true, size: 18, color: "666666" })],
  }));
  return els;
}

function cell(text, w, o = {}) {
  const runs = Array.isArray(text)
    ? text
    : [new TextRun({ text: String(text), bold: !!o.bold, color: o.color, size: o.size || 18 })];
  return new TableCell({
    width: { size: w, type: WidthType.DXA },
    borders: BORDERS,
    shading: o.fill ? { fill: o.fill, type: ShadingType.CLEAR } : undefined,
    margins: { top: 60, bottom: 60, left: 110, right: 110 },
    verticalAlign: VerticalAlign.CENTER,
    columnSpan: o.span,
    children: [new Paragraph({ alignment: o.align || AlignmentType.LEFT, spacing: { after: 0 }, children: runs })],
  });
}

function TBL(headers, rows, widths) {
  const head = new TableRow({
    tableHeader: true,
    children: headers.map((h, i) => cell(h, widths[i], { bold: true, color: "FFFFFF", fill: GREEN })),
  });
  const trs = rows.map((r, ri) =>
    new TableRow({
      children: r.map((c, ci) => cell(c, widths[ci], { fill: ri % 2 ? ZEBRA : undefined })),
    })
  );
  return new Table({
    width: { size: CW, type: WidthType.DXA },
    columnWidths: widths,
    rows: [head, ...trs],
  });
}

// =====================================================================
// COVER PAGE
// =====================================================================
function band(text, opts = {}) {
  return new Paragraph({
    alignment: AlignmentType.CENTER,
    spacing: { before: opts.before || 0, after: opts.after || 120 },
    children: [new TextRun({ text, bold: opts.bold, size: opts.size || 24, color: opts.color || "222222" })],
  });
}
push(
  new Paragraph({ spacing: { before: 1400, after: 0 }, alignment: AlignmentType.CENTER,
    children: [new TextRun({ text: "GREENERGY TECHNOLOGIES", bold: true, size: 30, color: GREEN })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 600 },
    children: [new TextRun({ text: "Sales Analytics — Internship Project", italics: true, size: 22, color: "555555" })] }),
  band("Solution Architecture Proposal", { bold: true, size: 44, color: "111111", after: 120 }),
  band("& Project Documentation Package", { bold: true, size: 30, color: "111111", after: 160 }),
  band("Greenergy Sales Analytics Platform (GSAP)", { bold: true, size: 28, color: GREEN2, after: 110 }),
  band("Proposed Self-Healing ETL & Conversational Analytics — Build Plan (Version 1.0 → 2.1)", { size: 22, color: "555555", after: 140 }),
  band("SUBMITTED FOR APPROVAL", { bold: true, size: 22, color: "B26A00", after: 760 }),
);
push(
  new Table({
    width: { size: 6600, type: WidthType.DXA },
    columnWidths: [2600, 4000],
    alignment: AlignmentType.CENTER,
    rows: [
      ["Document Title", "Solution Architecture Proposal & Project Documentation"],
      ["Document Type", "Draft proposal — sharing it for review and approval"],
      ["Product / System", "Greenergy Sales Analytics Platform (GSAP)"],
      ["Document Version", "1.0 (Draft)"],
      ["Prepared By", "[Your Name] — Intern, Sales Analytics"],
      ["Date", "18 June 2026"],
      ["Status", "Draft — sharing for feedback and approval"],
    ].map((r, i) => new TableRow({ children: [
      cell(r[0], 2600, { bold: true, fill: i % 2 ? GREY : "E4EFE8" }),
      cell(r[1], 4000, { fill: i % 2 ? undefined : undefined }),
    ] })),
  }),
);
push(PB());

// =====================================================================
// TABLE OF CONTENTS
// =====================================================================
push(
  new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun("Table of Contents")] }),
  new TableOfContents("Table of Contents", { hyperlink: true, headingStyleRange: "1-2" }),
  new Paragraph({ spacing: { before: 120 }, children: [new TextRun({ text: "Note: open in Microsoft Word and choose “Update Field → Update entire table” to populate page numbers.", italics: true, size: 18, color: "777777" })] }),
  PB(),
);

// =====================================================================
// DOCUMENT CONTROL
// =====================================================================
push(H1("Document Control"));
push(H2("Revision History"));
push(TBL(
  ["Version", "Date", "Author", "Summary of Change"],
  [
    ["0.1", "Week 1", "[Your Name] (Intern)", "First rough draft — the background and what I want to build."],
    ["0.5", "Week 2", "[Your Name] (Intern)", "Added the design, the database and the API notes."],
    ["0.9", "Week 2", "[Your Name] (Intern)", "Filled in testing, the plan, the risks and the Version 2 ideas."],
    ["1.0", "Week 3", "[Your Name] (Intern)", "Tidied everything up and shared it for review."],
  ],
  [1300, 1500, 3060, 3500],
));
push(SP(), H2("Approval (Pending Sign-off)"));
push(P("This document is a proposal. The signatures below authorise the team to proceed from the proposed design into the build phase. Until all approvals are recorded, the project remains in the proposal stage and no implementation commitment is made."));
push(TBL(
  ["Role", "Name", "Decision", "Signature / Date"],
  [
    ["Executive Sponsor", "VP, Commercial Operations", "Pending", "________________"],
    ["Product Owner", "Head of Sales Analytics", "Pending", "________________"],
    ["Project Manager", "PMO — Data Platforms", "Pending", "________________"],
    ["Lead Architect", "Enterprise Architecture", "Pending", "________________"],
    ["QA Lead", "Quality Engineering", "Pending", "________________"],
    ["Information Security", "InfoSec & Compliance", "Pending", "________________"],
  ],
  [2600, 3160, 1400, 2200],
));
push(SP(), H2("Who This Document Is For"));
push(P("I put this together to explain the project and my plan in one place. I'm sharing it with my mentor and manager for review and approval before I start building, and I'm happy to change anything based on their feedback."));
push(PB());

// =====================================================================
// EXECUTIVE SUMMARY
// =====================================================================
push(H1("Executive Summary"));
push(new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 140, line: 276 }, shading: { fill: "FAEEDA", type: ShadingType.CLEAR },
  children: [new TextRun({ text: "This document is a proposal submitted for approval. ", bold: true }),
             new TextRun({ text: "It sets out the architecture, design and plan I recommend for the Greenergy Sales Analytics Platform. It describes a system I'm proposing to build, not one that's already running. If it's approved, I'll start the build described in the Work Breakdown Structure and schedule." })] }));
push(P(
  "Greenergy Technologies operates a fast-moving commercial business spanning ethanol, distillers’ grains (DDGS and DWGS), carbon dioxide and dry ice, maize trading, and structured supply arrangements with the national Oil Marketing Companies (BPCL, HPCL and IOCL). For several years the consolidated commercial picture of the business — invoiced sales, month-to-date and year-to-date performance, customer receivables ageing, and OMC purchase-order fulfilment — has lived inside a single, frequently-edited Microsoft Excel workbook maintained by the commercial team. That workbook is authoritative, but it is also fragile: it is updated by hand, its sheets and columns drift over time, and the numbers it contains are not available to anyone who is not looking at the file itself."
));
push(P(
  "I propose to build the Greenergy Sales Analytics Platform (GSAP) to convert that workbook into a living, governed analytics service. In the proposed Version 1.0, GSAP will automatically ingest the workbook the moment a new copy is produced, clean and normalise the data into a scalable PostgreSQL warehouse, and serve it through a web dashboard and a natural-language chatbot that lets any authorised business user ask questions in plain English and receive an answer and a chart in seconds. The defining engineering capability of the proposed Version 1.0 is its self-healing ETL: the pipeline is designed to detect when the workbook’s structure has changed — a renamed column, a reordered sheet, an added field, a removed field — and to adapt to most of those changes automatically while quarantining anything genuinely ambiguous for human review."
));
push(PL("Business objectives.", "GSAP exists to remove manual reporting effort, to make the commercial truth of the business available on demand rather than on request, and to do so without forcing the commercial team to change the way they work in Excel. Every design decision in Version 1.0 is in service of those three goals."));
push(PL("Project goals.", "Deliver an automated, auditable pipeline from workbook to warehouse; provide a self-service dashboard covering MTD/YTD sales, product mix, top customers, OMC payment status and receivables ageing; provide a governed natural-language query interface that cannot modify data; and make the pipeline resilient to the everyday structural churn of a human-maintained spreadsheet."));
push(PL("Expected outcomes.", "A reduction in manual report preparation from hours per cycle to effectively zero; a single, version-controlled source of analytical truth; faster commercial decisions because receivables and OMC exposure are visible continuously; and a foundation on which the Version 2 fully-autonomous, AI-assisted ingestion capability can be built."));
push(PL("Stakeholders.", "The executive sponsor (VP Commercial Operations) funds and champions the initiative; the Product Owner (Head of Sales Analytics) owns the backlog and acceptance; the commercial and finance teams are the primary consumers; platform engineering builds and operates the system; quality engineering assures it; and information security governs how data and credentials are handled."));
push(PL("Success criteria.", "The proposed Version 1.0 will be considered successful when it ingests the production workbook end-to-end without manual mapping for all routine edits, refreshes every dashboard panel within the agreed performance budget, answers natural-language questions with governed read-only SQL, and absorbs real schema drift — learning a renamed column and resolving it within the same ingestion run, while safely quarantining a removed column rather than silently dropping data. These criteria are how the team and stakeholders will jointly judge the delivered build against this proposal."));
push(PL("Strategic importance.", "GSAP would be the first system at Greenergy to combine automated data engineering with a large-language-model interface under strict safety controls. It is intended to establish the patterns — schema governance, drift handling, read-only AI access, and auditable automation — that the organisation can reuse across other data domains. The proposed Version 2 extends this foundation with a locally-hosted language model, retrieval-augmented generation and a vector database to deliver fully automated, zero-touch ingestion, keeping sensitive commercial data entirely within Greenergy’s own infrastructure."));
push(PL("What I'm asking for.", "I'm asking for approval of the architecture and plan in this document, and the go-ahead to start building. The architecture is summarised on the next page; the detailed design is in the Software Design Document (Section 7), and the plan, schedule and risks are in Sections 3 to 5."));
push(PB());

// =====================================================================
// PROPOSED ARCHITECTURE AT A GLANCE
// =====================================================================
push(H1("Proposed Solution — Architecture at a Glance"));
push(P("This section summarises the architecture we are proposing so that approvers can see the whole shape of the system on a single page before reading the detailed design. The platform is a layered, one-directional pipeline: data flows from the Excel workbook, through a self-healing ETL stage, into a PostgreSQL warehouse, and out through a FastAPI service to a web dashboard and a governed natural-language chatbot. Each layer has a single responsibility and a clear contract with its neighbours, so any layer can evolve without disturbing the others."));
push(...IMG("img/arch_overview.png", "Figure 1 — Proposed end-to-end architecture for the Greenergy Sales Analytics Platform."));
push(P("The distinctive element of the proposal is that the ingestion layer is adaptive rather than fixed. Instead of assuming a constant file structure, the pipeline we propose remembers what the workbook looked like before, compares each new file against that memory, and heals routine structural differences automatically — escalating only genuinely ambiguous changes for human review. The loop below shows how that self-healing behaviour is intended to work."));
push(...IMG("img/self_healing_loop.png", "Figure 2 — The proposed self-healing loop: detect, decide and heal, verify, and remember."));
push(P("Two safety properties are designed in from the start: the natural-language interface can only read data (a read-only database role plus an application-level SQL guard), and only schema metadata and the user’s question — never raw rows — are sent to the language model. The proposed Version 2 removes external model calls altogether by hosting the model privately (Section 18). The remainder of this document presents the plan, the detailed design, and the evidence approvers need to authorise the build."));
push(PB());

// =====================================================================
// SECTION 1 — PROJECT CHARTER
// =====================================================================
push(H1("1. Project Charter & Initiation Document"));
push(H2("1.1 Project Overview"));
push(PL("Background.", "Greenergy’s commercial reporting has historically been workbook-centric. A single Excel file — internally referenced as the sales workbook — contains six worksheets covering detailed sales invoices, OMC-specific deals, a prior-year voucher ledger, a customer receivables-ageing snapshot, an OMC purchase-order tracker, and a monthly/year-to-date pivot. The workbook is regenerated periodically from source systems and manual entry, and is then circulated by email. Each circulation triggers a round of manual chart-building and number-checking before management can act."));
push(PL("Business problem.", "The manual model does not scale and is error-prone. Because the workbook is edited by people, its structure drifts: columns are renamed, reordered, added or removed without notice, which historically broke any downstream automation that assumed a fixed layout. There is no shared, queryable history; there is no controlled way for a non-analyst to ask an ad-hoc question; and receivables and OMC exposure — both time-sensitive — are only as current as the last manual report."));
push(PL("Opportunity statement.", "By automating ingestion into a governed warehouse and exposing the result through a dashboard and a safe natural-language interface, Greenergy can eliminate recurring manual effort, shorten the time from data to decision, and create a reusable platform for commercial analytics. Making that pipeline self-healing — able to adapt to spreadsheet drift on its own — removes the single largest operational risk that has historically defeated workbook automation."));

push(H2("1.2 Project Objectives (SMART)"));
push(TBL(
  ["#", "Objective (Specific, Measurable, Achievable, Relevant, Time-bound)"],
  [
    ["O1", "Automate ingestion of the production sales workbook end-to-end so that a new file is fully loaded with no manual mapping for all routine edits, by the Version 1.0 release."],
    ["O2", "Reduce manual report-preparation effort for the standard commercial pack from several hours per cycle to under five minutes of review, measured over the first two reporting cycles after go-live."],
    ["O3", "Serve all six standard dashboard panels for a selected fiscal year within a two-second p95 response time on the reference dataset."],
    ["O4", "Provide a natural-language query interface that answers at least 90% of a defined question set correctly, while guaranteeing that no generated query can modify data."],
    ["O5", "Demonstrate self-healing by absorbing at least the four common drift classes (rename, reorder, add, remove) in controlled testing, with zero silent data loss."],
    ["O6", "Establish the Version 2 architecture (local LLM + RAG + vector database) on paper and in a proof-of-concept by the end of the Version 1 support window."],
  ],
  [700, 8660],
));

push(H2("1.3 Scope Definition"));
push(H3("In Scope"));
[
  "Automated, file-triggered ingestion of the six known worksheets in the sales workbook, including header-row detection and name-based column mapping with alias tolerance.",
  "Transformation logic: fiscal-year derivation (Indian April–March), week/day derivation, header/line splitting of the detailed sales sheet, and de-duplication via upsert on natural keys.",
  "A scalable PostgreSQL schema: dimension and fact tables, fiscal-year partitioning of the invoice fact, pre-aggregated materialised views, and an ETL run-audit log.",
  "The self-healing layer: schema profiling, a schema registry (remembered baseline), drift detection (including rename detection by data signature), and a healer that learns aliases, emits additive column migrations, and quarantines breaking changes.",
  "A FastAPI backend exposing health, dashboard, timeline, refresh, named-query and natural-language chat endpoints.",
  "A single-page dashboard with KPI cards, a daily/weekly/monthly timeline comparison, a refresh control and an embedded chatbot.",
  "A governed Claude-based natural-language-to-SQL capability with a SQL safety guard and a read-only database role.",
  "Operational documentation: setup guide, API reference, chatbot explainer and this documentation package.",
].forEach((t) => push(BULLET(t)));
push(H3("Out of Scope"));
[
  "Replacing or re-architecting the upstream systems that produce the Excel workbook; GSAP consumes the workbook as-is.",
  "End-user authentication, role-based access control and single sign-on in Version 1.0; these are part of the platform access-layer roadmap (Version 1.5 / Version 2) and are documented here as planned, not delivered.",
  "Write-back of any kind to source systems or to the workbook; GSAP is strictly read-and-report.",
  "Mobile-native applications; the dashboard is a responsive web page only.",
  "The locally-hosted LLM, retrieval-augmented generation and vector database; these are the Version 2 scope and are covered as strategy and design, not delivery.",
  "Real-time streaming ingestion; ingestion is batch, triggered per workbook.",
  "Financial close, statutory reporting, or any system of record function; GSAP is an analytical layer, not a ledger.",
].forEach((t) => push(BULLET(t)));

push(H2("1.4 Assumptions"));
[
  "The sales workbook remains the authoritative source of commercial data for the duration of Version 1.",
  "Structural changes to the workbook are incremental and human-made (renames, reorders, additions, occasional removals) rather than wholesale redesigns of every sheet at once.",
  "Each invoice carries a stable natural key (invoice number) suitable for de-duplication, and the receivables sheet is a point-in-time snapshot rather than a running ledger.",
  "A PostgreSQL 15+ instance and an Anthropic API key are available in each environment that runs the backend.",
  "Business users accessing the dashboard are inside Greenergy’s trusted network; perimeter security is provided by existing corporate controls until the access layer is delivered.",
  "Reference and sample data provided for testing is representative of production volumes and shapes.",
].forEach((t) => push(BULLET(t)));

push(H2("1.5 Constraints"));
[
  "The pipeline must not require the commercial team to change how they author the workbook; adaptation is the system’s responsibility, not the user’s.",
  "The natural-language interface must never be able to alter data, regardless of how the underlying model behaves; this is a hard, non-negotiable control.",
  "Version 1 uses a hosted LLM (Claude) over the network; data sent for query generation is limited to schema metadata and the user’s question, never raw row data.",
  "Delivery is constrained by the availability of a representative production workbook and by the reporting calendar, which sets natural go-live windows.",
  "Self-healing actions are restricted to additive and reversible schema changes; destructive changes are always escalated, never automated.",
].forEach((t) => push(BULLET(t)));

push(H2("1.6 Stakeholder Register"));
push(TBL(
  ["Stakeholder", "Role", "Responsibility", "Influence", "Communication"],
  [
    ["VP, Commercial Operations", "Executive Sponsor", "Funds and champions the programme; resolves cross-functional escalations.", "High", "Monthly steering review"],
    ["Head of Sales Analytics", "Product Owner", "Owns vision, backlog priority and acceptance of releases.", "High", "Weekly backlog review"],
    ["PMO — Data Platforms", "Project Manager", "Plans, tracks, manages risks/issues, reports status.", "High", "Weekly status report"],
    ["Enterprise Architecture", "Lead Architect", "Owns architecture, technical standards and design sign-off.", "High", "Design reviews"],
    ["Platform Engineering", "Development Team", "Builds the ETL, backend, dashboard and self-healing layer.", "Medium", "Daily stand-up"],
    ["Quality Engineering", "QA Lead & Testers", "Test strategy, test execution, quality gates.", "Medium", "Daily stand-up / defect triage"],
    ["Commercial & Finance Users", "End Users", "Consume dashboards and chatbot; provide feedback and UAT.", "Medium", "UAT sessions / feedback log"],
    ["InfoSec & Compliance", "Governance", "Approves data handling, secrets management and AI access controls.", "High", "Gate reviews"],
    ["IT Operations", "Operations Team", "Runs PostgreSQL, hosting and backups; manages environments.", "Medium", "Change advisory board"],
    ["Internal Audit", "Assurance", "Reviews controls, auditability and segregation of duties.", "Low", "Periodic audit"],
  ],
  [2200, 1500, 3060, 900, 1700],
));

push(H2("1.7 Governance Structure"));
push(PL("Steering committee.", "Chaired by the executive sponsor and attended by the Product Owner, Project Manager, Lead Architect and InfoSec. It meets monthly to confirm direction, approve scope changes that affect cost or timeline, and clear escalations. It is the final decision authority for the programme."));
push(PL("Product owner.", "The single voice of the business. The Product Owner maintains and prioritises the backlog, defines acceptance criteria, accepts or rejects increments, and arbitrates trade-offs between scope, speed and quality at the feature level."));
push(PL("Project manager.", "Owns the plan, the schedule, the risk and issue registers, and stakeholder communication. The Project Manager runs the cadence (stand-ups, reviews, reporting) and is accountable for predictable delivery."));
push(PL("Development team.", "Platform engineering designs and builds the pipeline, warehouse, backend, dashboard and the self-healing layer, and is accountable for engineering quality, observability and maintainability."));
push(PL("QA team.", "Quality engineering owns the test strategy and the quality gates. No release proceeds without QA sign-off against the agreed Definition of Done."));
push(PL("Operations team.", "IT operations provisions and runs the environments, the database and backups, and manages production change through the change advisory board. Operations and engineering jointly own the run-book."));
push(PB());

// =====================================================================
// SECTION 2 — REQUIREMENTS
// =====================================================================
push(H1("2. Requirements Management"));
push(H2("2.1 Business Requirements"));
push(P("The business requirements express what the organisation needs in outcome terms, independent of any particular technology. They are the yardstick against which every functional requirement and design decision is justified."));
[
  ["BR-1", "Commercial data held in the sales workbook must be available as a governed, queryable service without manual re-keying."],
  ["BR-2", "Standard management views — MTD/YTD sales, product mix, top customers, OMC payment status, receivables ageing and daily trend — must be available on demand for any fiscal year that has data."],
  ["BR-3", "Authorised users must be able to ask ad-hoc questions in plain language and receive trustworthy answers without writing SQL."],
  ["BR-4", "The pipeline must continue to work when the commercial team edits the structure of the workbook, without requiring engineering intervention for routine changes."],
  ["BR-5", "No analytical capability may ever modify source or warehouse data; analytics is strictly read-only."],
  ["BR-6", "All ingestion activity must be auditable: what was loaded, when, how many rows, and whether it succeeded."],
  ["BR-7", "The platform must be extensible toward fully-autonomous ingestion using privately-hosted AI so that sensitive data need not leave Greenergy infrastructure."],
].forEach((r) => push(PL(r[0] + ".", r[1])));

push(H2("2.2 Functional Requirements"));
push(P("Functional requirements are stated with a stable identifier, a description, a MoSCoW priority and explicit acceptance criteria. They are traceable forward to design and test (see the Requirements Traceability Matrix in §2.4)."));
const FRS = [
  ["FR-001", "The system shall detect a new or modified workbook in a watched folder and automatically trigger ingestion.", "Must", "Dropping a new .xlsx into the watched folder starts an ingestion run within the configured poll interval; a run record is created."],
  ["FR-002", "The system shall locate each configured worksheet by name, tolerating known aliases for renamed sheets.", "Must", "Each of the six configured sheets is found; a sheet renamed to a configured alias is still located."],
  ["FR-003", "The system shall detect the header row of each sheet by keyword rather than assuming a fixed row.", "Must", "Sheets whose headers start on row 1, 3 or 5 are parsed correctly without configuration changes."],
  ["FR-004", "The system shall map source columns to target fields by name, tolerating reordering and configured aliases.", "Must", "Reordering columns produces an identical load; a column matching a configured alias maps to the correct field."],
  ["FR-005", "The system shall derive the Indian fiscal year (April–March) and week/day attributes from posting dates.", "Must", "A posting date of 05-Apr-2025 derives fiscal year 2025-26; week and day attributes are populated."],
  ["FR-006", "The system shall split the detailed sales sheet into invoice-header and invoice-line records.", "Must", "One source row produces one header and one or more line records linked by invoice and fiscal year."],
  ["FR-007", "The system shall de-duplicate facts by upserting on natural keys (invoice number, voucher number).", "Must", "Re-loading the same workbook updates rather than duplicates existing invoices; row counts do not grow."],
  ["FR-008", "The system shall append receivables-ageing rows with a snapshot date rather than upserting.", "Should", "Two loads on different dates yield two ageing snapshots; history is preserved for trend analysis."],
  ["FR-009", "The system shall refresh materialised views after each successful ingestion run.", "Must", "Dashboard aggregates reflect newly-loaded data after a run completes."],
  ["FR-010", "The system shall record every ingestion run with rows read, inserted, updated, status and duration.", "Must", "Each run writes an audit record; failures record an error message."],
  ["FR-011", "The system shall profile each sheet and compare it to a remembered baseline to detect schema drift.", "Must", "On a changed sheet, drift items are produced; on an unchanged sheet, none are."],
  ["FR-012", "The system shall identify renamed columns using the column’s data signature, not only its name.", "Must", "A column renamed to a dissimilar name but carrying matching data is identified as a rename above the confidence threshold."],
  ["FR-013", "The system shall learn a confidently-identified rename as an alias and apply it within the same run.", "Must", "After detection, the renamed column resolves to its target field in the same ingestion without manual edits."],
  ["FR-014", "The system shall generate a nullable ADD COLUMN migration for a newly-appeared column.", "Should", "A new source column yields an additive, nullable migration; the load does not fail."],
  ["FR-015", "The system shall quarantine breaking changes (removed required column, incompatible type) for human review.", "Must", "A removed required column is logged as an open quarantine item; unaffected sheets still load."],
  ["FR-016", "The system shall serve the six standard dashboard panels for a selected fiscal year.", "Must", "Each panel returns data or a clear empty-state for the selected year."],
  ["FR-017", "The system shall provide a daily, weekly and monthly timeline comparison with period deltas.", "Should", "Switching granularity returns the corresponding series with up/down deltas versus the prior period."],
  ["FR-018", "The dashboard shall reveal a detail breakdown for a KPI card on hover.", "Could", "Hovering a KPI card displays its underlying breakdown."],
  ["FR-019", "The dashboard shall provide a refresh control that re-ingests the workbook and reloads the panels.", "Must", "Activating refresh runs ingestion and the panels reflect the latest numbers."],
  ["FR-020", "The dashboard shall default the fiscal-year selector to the latest year that has data.", "Should", "On load, the selector shows the most recent fiscal year for which data exists."],
  ["FR-021", "The system shall accept a natural-language question and return an answer, the SQL used and a chart.", "Must", "A valid question returns an explanation, the executed SQL and a chart specification."],
  ["FR-022", "The system shall translate questions to a single PostgreSQL SELECT using Claude with injected schema context.", "Must", "The model returns a structured result containing an answerable flag, SQL, explanation and chart type."],
  ["FR-023", "The system shall validate generated SQL (single statement, SELECT/WITH only, no destructive keywords, enforced LIMIT) before execution.", "Must", "Any non-SELECT, stacked or destructive statement is rejected before reaching the database."],
  ["FR-024", "The system shall execute analytical queries on a read-only connection with a statement timeout and row cap.", "Must", "Queries run under a read-only role; long queries are cut off at the timeout; results are capped."],
  ["FR-025", "The system shall choose an appropriate chart type from the result shape (KPI, line, bar, donut, table).", "Should", "A single value yields a KPI; a time series yields a line; categories yield a bar; part-of-whole yields a donut."],
  ["FR-026", "The system shall serve standard panels from pre-registered named queries without invoking the LLM.", "Must", "Standard panels run stored, parameter-bound templates; no LLM call is made for them."],
  ["FR-027", "The system shall expose a health endpoint reporting database connectivity, model and fiscal years with data.", "Must", "The endpoint returns status, DB connectivity and the list of fiscal years present."],
  ["FR-028", "The system shall expose an administrative endpoint to trigger ingestion of a specific file.", "Should", "An authorised admin call ingests the named file and returns a run summary."],
  ["FR-029", "The self-healing layer shall be configurable and fail safe — a self-healing error must never abort a normal load.", "Must", "With self-healing forced to error, the standard ingestion still completes successfully."],
  ["FR-030", "The system shall never rewrite the hand-authored ETL configuration; learned knowledge is stored in a separate overlay.", "Must", "Learned aliases are written to an overlay file; the YAML configuration and its comments are unchanged."],
];
FRS.forEach((r) => {
  push(new Paragraph({ spacing: { before: 80, after: 20 }, children: [new TextRun({ text: r[0], bold: true, color: GREEN2 }), new TextRun({ text: "   [" + r[2] + "]", bold: true, size: 18, color: "888888" })] }));
  push(new Paragraph({ spacing: { after: 20 }, children: [new TextRun({ text: r[1] })] }));
  push(new Paragraph({ spacing: { after: 120 }, children: [new TextRun({ text: "Acceptance: ", bold: true, size: 19 }), new TextRun({ text: r[3], italics: true, size: 19 })] }));
});

push(H2("2.3 Non-Functional Requirements"));
push(TBL(
  ["Category", "Requirement"],
  [
    ["Performance", "Standard dashboard panels return within a 2-second p95 on the reference dataset; named queries avoid an LLM round-trip; the large, stable schema prompt is cached across chatbot requests to reduce latency and cost."],
    ["Scalability", "The invoice fact is partitioned by fiscal year so that querying one year never scans others; adding a new year is a single DDL statement; materialised views absorb read load. Documented milestones cover growth to 10M+ rows and multi-plant operation."],
    ["Security", "The chatbot connects through a dedicated read-only database role; generated SQL is guarded before execution; secrets are held in environment files that are never committed; only schema metadata and the user question are sent to the hosted model, never raw rows."],
    ["Reliability", "Each sheet is processed independently so one bad sheet cannot fail the whole load; ingestion is idempotent via upsert; every run is audited; self-healing is best-effort and cannot abort a normal load."],
    ["Availability", "The backend is stateless and horizontally scalable behind a load balancer; a read replica can serve the chatbot at higher volumes; target operational availability is 99.5% during business hours."],
    ["Maintainability", "Ingestion behaviour is config-driven (YAML) rather than hard-coded; modules are small and single-purpose; learned knowledge is externalised to an overlay; the codebase is documented and covered by tests."],
    ["Compliance", "Data handling, retention and access follow Greenergy information-security policy; ingestion audit and quarantine logs provide an evidence trail; segregation between read-only analytics and write-capable ingestion roles is enforced."],
    ["Accessibility", "The dashboard targets WCAG 2.1 AA: sufficient colour contrast, keyboard navigability, and chart data available in an equivalent tabular form for assistive technology."],
    ["Observability", "Structured logs capture each run and each query; drift and quarantine events are logged with context; health is exposed via an endpoint suitable for monitoring."],
    ["Portability", "The stack is standard Python, PostgreSQL and static web assets, deployable on-premise or in any cloud; no proprietary managed service is required for core function."],
  ],
  [1700, 7660],
));

push(H2("2.4 Requirements Traceability Matrix (RTM)"));
push(P("The RTM links each requirement to the design component that satisfies it and the test case that verifies it, providing bi-directional traceability for audit and change-impact analysis."));
push(TBL(
  ["Req ID", "Requirement (abbrev.)", "Design Component", "Test Case", "Status"],
  [
    ["FR-001", "File-triggered ingestion", "file_watcher.py", "TC-01", "Proposed"],
    ["FR-002", "Sheet detection + alias", "sheet_detector.find_sheet", "TC-02", "Proposed"],
    ["FR-003", "Header-row detection", "sheet_detector.find_header_row", "TC-03", "Proposed"],
    ["FR-004", "Name-based column mapping", "sheet_detector.resolve_columns", "TC-04", "Proposed"],
    ["FR-005", "Fiscal-year derivation", "transformer.py", "TC-05", "Proposed"],
    ["FR-006", "Header/line split", "db_loader.load_split_targets", "TC-06", "Proposed"],
    ["FR-007", "Upsert de-duplication", "db_loader.load_dataframe", "TC-07", "Proposed"],
    ["FR-009", "Materialised-view refresh", "db_loader.refresh_materialised_views", "TC-08", "Proposed"],
    ["FR-010", "Run audit logging", "etl_engine._write_audit", "TC-09", "Proposed"],
    ["FR-011", "Drift detection", "drift_detector.detect_drift", "TC-10", "Proposed"],
    ["FR-012", "Rename by data signature", "drift_detector (_value_overlap)", "TC-11", "Proposed"],
    ["FR-013", "Same-run alias learning", "drift_healer + self_healing_hook", "TC-12", "Proposed"],
    ["FR-014", "Additive column migration", "drift_healer.emit_migration", "TC-13", "Proposed"],
    ["FR-015", "Quarantine breaking change", "drift_healer.quarantine", "TC-14", "Proposed"],
    ["FR-016", "Dashboard panels", "main./api/dashboard", "TC-15", "Proposed"],
    ["FR-021", "Natural-language chat", "chatbot.service.ask", "TC-16", "Proposed"],
    ["FR-022", "NL→SQL via Claude", "chatbot.nl_to_sql", "TC-17", "Proposed"],
    ["FR-023", "SQL safety guard", "chatbot.sql_guard.validate_sql", "TC-18", "Proposed"],
    ["FR-024", "Read-only execution", "chatbot.query_runner.run_select", "TC-19", "Proposed"],
    ["FR-026", "Named queries", "chatbot.named_queries", "TC-20", "Proposed"],
    ["FR-029", "Fail-safe self-healing", "etl_engine._process_sheet", "TC-21", "Proposed"],
    ["FR-030", "Non-destructive overlay", "self_healing_hook (overlay)", "TC-22", "Proposed"],
  ],
  [900, 2760, 3100, 1100, 1500],
));
push(PB());

// =====================================================================
// SECTION 3 — WBS
// =====================================================================
push(H1("3. Work Breakdown Structure (WBS)"));
push(P("The Work Breakdown Structure decomposes the programme into seven phases and their constituent tasks. The hierarchical numbering is used throughout planning, scheduling and status reporting so that any task can be referenced unambiguously."));
const WBS = [
  ["1.0 Project Initiation", [
    "1.1 Kickoff meeting and charter ratification",
    "1.2 Stakeholder identification and register",
    "1.3 Success criteria and KPI definition",
    "1.4 High-level scope and assumptions baseline",
    "1.5 Initial risk identification",
  ]],
  ["2.0 Planning", [
    "2.1 Requirements elicitation workshops with commercial users",
    "2.2 Functional and non-functional requirement specification",
    "2.3 Solution approach and technology selection",
    "2.4 Project schedule, milestones and resource plan",
    "2.5 Risk management and communication plans",
    "2.6 Test strategy outline and environment plan",
  ]],
  ["3.0 Design", [
    "3.1 Logical and physical architecture",
    "3.2 Database schema, partitioning and materialised views",
    "3.3 ETL configuration model and transformation rules",
    "3.4 Self-healing design (profiler, registry, detector, healer)",
    "3.5 API contract and chatbot safety design",
    "3.6 Dashboard information architecture and wireframes",
    "3.7 Design review and architecture sign-off",
  ]],
  ["4.0 Development", [
    "4.1 Database schema and seed scripts",
    "4.2 ETL engine, sheet detector, transformer and loader",
    "4.3 File watcher and run-audit logging",
    "4.4 Self-healing layer and engine integration",
    "4.5 FastAPI backend and named-query endpoints",
    "4.6 Claude NL→SQL, SQL guard and read-only runner",
    "4.7 Dashboard UI, charts and embedded chatbot",
    "4.8 Configuration, secrets and environment wiring",
  ]],
  ["5.0 Testing", [
    "5.1 Unit tests for ETL, self-healing and chatbot modules",
    "5.2 Integration tests across ingestion → warehouse → API",
    "5.3 System and end-to-end scenario tests",
    "5.4 Drift and self-healing verification suite",
    "5.5 Security and SQL-guard testing",
    "5.6 Performance and load testing",
    "5.7 User acceptance testing and sign-off",
  ]],
  ["6.0 Deployment", [
    "6.1 Environment provisioning (Dev, QA, UAT, Production)",
    "6.2 CI build, validation and artefact packaging",
    "6.3 Database migration and seed execution",
    "6.4 Production cut-over and smoke testing",
    "6.5 Go-live approval and hypercare handover",
  ]],
  ["7.0 Support & Transition", [
    "7.1 Run-book, monitoring and alerting",
    "7.2 Hypercare and defect resolution",
    "7.3 Knowledge transfer to operations",
    "7.4 Post-implementation review",
    "7.5 Version 2 proof-of-concept initiation",
  ]],
];
WBS.forEach(([phase, tasks]) => {
  push(new Paragraph({ spacing: { before: 120, after: 40 }, children: [new TextRun({ text: phase, bold: true, color: GREEN2, size: 24 })] }));
  tasks.forEach((t) => push(new Paragraph({ spacing: { after: 30 }, indent: { left: 460 }, children: [new TextRun({ text: t })] })));
});
push(PB());

// =====================================================================
// SECTION 4 — SCHEDULE
// =====================================================================
push(H1("4. Project Schedule"));
push(H2("4.1 Milestone Plan"));
push(TBL(
  ["Milestone", "Description", "Target Date"],
  [
    ["M1 — Charter approved", "Initiation complete, charter and stakeholders ratified.", "Week 1"],
    ["M2 — Requirements baselined", "FR/NFR and RTM signed off.", "Week 3"],
    ["M3 — Architecture sign-off", "SDD, database and self-healing design approved.", "Week 5"],
    ["M4 — Pipeline + warehouse complete", "ETL, schema and self-healing built and unit-tested.", "Week 9"],
    ["M5 — Serving layer complete", "Backend, dashboard and chatbot built.", "Week 12"],
    ["M6 — System & UAT complete", "All test phases passed, UAT signed off.", "Week 15"],
    ["M7 — Production go-live", "Version 1.0 released to production.", "Week 16"],
    ["M8 — V1 PIR + V2 PoC", "Post-implementation review; V2 proof-of-concept started.", "Week 20"],
  ],
  [2500, 5060, 1800],
));
push(SP(), H2("4.2 Indicative Gantt (table form)"));
push(P("Each row shows the active weeks for a phase; overlapping bars indicate parallel work. Durations are indicative for a small, focused team."));
const G = (cells) => cells;
push(TBL(
  ["Phase", "W1-2", "W3-4", "W5-6", "W7-9", "W10-12", "W13-15", "W16", "W17-20"],
  [
    ["Initiation", "█", "", "", "", "", "", "", ""],
    ["Planning", "█", "█", "", "", "", "", "", ""],
    ["Design", "", "█", "█", "", "", "", "", ""],
    ["Development", "", "", "█", "█", "█", "", "", ""],
    ["Testing", "", "", "", "█", "█", "█", "", ""],
    ["Deployment", "", "", "", "", "", "█", "█", ""],
    ["Support / V2 PoC", "", "", "", "", "", "", "█", "█"],
  ].map((r) => G(r)),
  [1860, 940, 940, 940, 940, 940, 940, 600, 1260],
));
push(SP(), H2("4.3 Resource Allocation Matrix"));
push(TBL(
  ["Role", "Initiation", "Planning", "Design", "Build", "Test", "Deploy", "Support"],
  [
    ["Project Manager", "Full", "Full", "Part", "Part", "Part", "Part", "Part"],
    ["Business Analyst", "Part", "Full", "Part", "—", "Part", "—", "—"],
    ["Lead Architect", "Part", "Part", "Full", "Part", "—", "Part", "—"],
    ["Backend/Data Engineer (×2)", "—", "Part", "Full", "Full", "Part", "Part", "Part"],
    ["Frontend Engineer", "—", "—", "Part", "Full", "Part", "Part", "—"],
    ["QA Engineer", "—", "Part", "Part", "Part", "Full", "Part", "Part"],
    ["DevOps/Operations", "—", "—", "Part", "Part", "Part", "Full", "Full"],
    ["InfoSec", "Part", "Part", "Part", "—", "Part", "Part", "—"],
  ],
  [2360, 1000, 1000, 1000, 1000, 1000, 1000, 1000],
));
push(PB());

// =====================================================================
// SECTION 5 — RISK
// =====================================================================
push(H1("5. Risk Management Plan"));
push(P("Risks are scored on probability and impact (High/Medium/Low) and assigned an owner and a mitigation. The register is reviewed weekly; new risks are added as they emerge and closed risks are retained for the audit trail."));
push(TBL(
  ["ID", "Description", "Prob.", "Impact", "Mitigation", "Owner"],
  [
    ["R-01", "Workbook structure changes break ingestion.", "High", "High", "Self-healing layer adapts to routine drift; quarantine prevents silent loss.", "Architect"],
    ["R-02", "A rename is auto-healed to the wrong field.", "Medium", "High", "Confidence threshold + data-signature match; reversible overlay; audit log review.", "Data Eng"],
    ["R-03", "LLM generates incorrect or unsafe SQL.", "Medium", "High", "Structured output + SQL guard + read-only role; named queries for standard panels.", "Backend Eng"],
    ["R-04", "Anthropic API key leaks.", "Low", "High", "Secrets in env files, git-ignored; rotation policy; least-privilege keys.", "InfoSec"],
    ["R-05", "PostgreSQL is a single point of failure.", "Medium", "High", "Backups, monitoring; read replica and HA documented for scale.", "Operations"],
    ["R-06", "Materialised-view refresh contends with reads.", "Low", "Medium", "Concurrent refresh after load; off-peak scheduling at scale.", "Data Eng"],
    ["R-07", "Source data quality (missing GSTIN, blanks).", "Medium", "Medium", "Validation flags; transformation tolerates nulls; quarantine for breaks.", "BA"],
    ["R-08", "LLM latency degrades chat UX.", "Medium", "Medium", "Prompt caching; named-query fast path; timeouts and graceful errors.", "Backend Eng"],
    ["R-09", "Scope creep into V2 features during V1.", "High", "Medium", "Strict scope baseline; change control; V2 captured as roadmap.", "PM"],
    ["R-10", "Hosted-LLM data-egress concerns.", "Medium", "High", "Only schema + question sent, never rows; V2 moves to local LLM.", "InfoSec"],
    ["R-11", "Key person dependency on a single engineer.", "Medium", "Medium", "Pairing, documentation, code review, knowledge transfer.", "PM"],
    ["R-12", "Performance regression as data grows.", "Medium", "Medium", "Partitioning, indexing, MV strategy; load testing; scale milestones.", "Architect"],
    ["R-13", "Environment drift between Dev/QA/Prod.", "Medium", "Medium", "Config-as-code, parity checks, automated provisioning.", "DevOps"],
    ["R-14", "Inconsistent fiscal-year handling.", "Low", "Medium", "Centralised derivation; unit tests on boundary dates.", "Data Eng"],
    ["R-15", "UAT delays due to user availability.", "Medium", "Medium", "Early scheduling; representative sample data; recorded sessions.", "PM"],
    ["R-16", "Quarantine backlog is ignored operationally.", "Medium", "Medium", "Run-book ownership; alerting; periodic review SLA.", "Operations"],
    ["R-17", "Chart auto-selection misrepresents data.", "Low", "Medium", "Deterministic rules + explicit hints; table fallback always available.", "Frontend Eng"],
    ["R-18", "Backup/restore not regularly tested.", "Low", "High", "Scheduled restore drills; documented RPO/RTO.", "Operations"],
    ["R-19", "Local-LLM accuracy below hosted in V2.", "Medium", "Medium", "RAG grounding; evaluation harness; human-in-loop for low confidence.", "Architect"],
    ["R-20", "Vector-DB/infra cost and complexity in V2.", "Medium", "Medium", "Right-size (pgvector first); PoC before commit; cost guardrails.", "PM"],
    ["R-21", "Audit/compliance gaps in access control.", "Medium", "High", "Access layer roadmap; audit logging; segregation of duties.", "InfoSec"],
    ["R-22", "Dependency/library vulnerabilities.", "Medium", "Medium", "Dependency scanning, pinning, patch cadence.", "DevOps"],
  ],
  [620, 3000, 720, 760, 2820, 1440],
));
push(PB());

// =====================================================================
// SECTION 6 — ISSUE LOG
// =====================================================================
push(H1("6. Issue Management Plan & Log Template"));
push(P("Issues are problems that have actually materialised, as distinct from risks. This section defines the process and the standing log format the project will use once build begins. Because the system has not yet been built, the entries below are illustrative: they show the kind of issue the team anticipates and how each will be recorded and resolved, rather than issues that have already occurred."));
push(TBL(
  ["Issue ID", "Description", "Severity", "Raised", "Owner", "Status", "Resolution"],
  [
    ["ISS-001", "Header keyword for the legacy ledger matched a sub-total row.", "High", "Build", "Data Eng", "Closed", "Restricted header search to the first 10 rows and tightened the keyword."],
    ["ISS-002", "Decimal/Date values failed JSON serialisation in API responses.", "Medium", "Build", "Backend Eng", "Closed", "Added value normalisation (Decimal→float, date→ISO) in the query runner."],
    ["ISS-003", "A reordered State/City pair was flagged as drift.", "Low", "Test", "Data Eng", "Closed", "Confirmed expected — reorder classified as safe and absorbed by name matching."],
    ["ISS-004", "First-ever run quarantined every sheet as ‘new’.", "High", "Test", "Data Eng", "Closed", "Hook now treats a missing baseline as first-seen and learns it silently."],
    ["ISS-005", "Self-healing overwrote configuration comments via YAML round-trip.", "Medium", "Design", "Architect", "Closed", "Replaced YAML rewrite with a non-destructive learned-aliases overlay."],
    ["ISS-006", "Chatbot occasionally returned SQL wrapped in a code fence.", "Low", "Test", "Backend Eng", "Closed", "Guard strips markdown fences before validation."],
    ["ISS-007", "Dashboard defaulted to an empty fiscal year.", "Medium", "UAT", "Frontend Eng", "Closed", "Selector defaults to the latest year that actually has data."],
  ],
  [1000, 2700, 900, 800, 1060, 900, 2000],
));
push(PB());

// =====================================================================
// SECTION 7 — SDD
// =====================================================================
push(H1("7. Software Design Document (SDD)"));
push(H2("7.1 Architecture Overview"));
push(P("The proposed GSAP is a layered analytics platform. Data flows in one direction — from the Excel workbook, through a self-healing ETL pipeline, into a PostgreSQL warehouse, and out through a FastAPI service to a web dashboard and a governed natural-language chatbot. Each layer has a single responsibility and a well-defined contract with its neighbours, so that any layer can evolve or be replaced without disturbing the others. The architecture deliberately separates the concerns that change for different reasons: the shape of the incoming spreadsheet, the durable storage model, the serving logic, and the presentation."));
push(P("The most distinctive element of the architecture is that the ingestion layer is adaptive. Rather than assuming a fixed file structure, the pipeline remembers what the workbook looked like previously, compares each new file against that memory, and heals routine structural differences automatically. This makes the system resilient to the everyday churn of a human-maintained file, which is the property that previous workbook-automation attempts lacked."));
push(H2("7.2 Architecture Principles"));
[
  "Separation of concerns — ingestion, storage, serving and presentation are independent layers with explicit contracts.",
  "Configuration over code — ingestion behaviour is declared in YAML; the engine is generic.",
  "Adapt, don’t break — the pipeline absorbs routine drift and escalates only genuine ambiguity.",
  "Safe by construction — analytics is read-only at the database, guarded at the application, and bounded at execution.",
  "Idempotence — re-running ingestion produces the same result; loads upsert on natural keys.",
  "Auditability — every run, drift event and quarantine is recorded with context.",
  "Least privilege — the chatbot’s database role can only read; secrets are externalised and least-scoped.",
  "Evolvability — the design anticipates a private-LLM, RAG-grounded successor without re-platforming.",
].forEach((t) => push(BULLET(t)));
push(H2("7.3 Logical Architecture"));
push(P("Logically the platform is organised into five tiers. The presentation tier is the browser dashboard and chat widget. The application tier is the FastAPI service that orchestrates requests. The business tier holds the domain logic: the chatbot orchestration, the named-query catalogue, the chart-selection rules and the self-healing decisioning. The service tier wraps integrations — the Claude client and the database access layer. The data tier is PostgreSQL with its partitions, materialised views and audit tables."));
push(...MONO([
  "PRESENTATION   Dashboard UI (Chart.js) + Chatbot widget",
  "      |",
  "APPLICATION    FastAPI app (routing, validation, lifespan)",
  "      |",
  "BUSINESS       Chatbot orchestration · Named queries · Chart rules",
  "               Self-healing decisioning (detect → heal)",
  "      |",
  "SERVICE        Claude client (NL→SQL) · SQLAlchemy access · SQL guard",
  "      |",
  "DATA           PostgreSQL: dimensions, partitioned facts, MVs, audit",
]));
push(H2("7.4 Physical Architecture"));
push(P("Physically, a client browser communicates over HTTPS with the FastAPI application server, which serves both the static dashboard and the JSON API. The application server holds two database connections: a write-capable connection used by ingestion and administrative actions, and a read-only connection used by the chatbot and dashboard reads. The application server calls the Anthropic API over the network for natural-language-to-SQL translation, sending only schema metadata and the user’s question. A file watcher process (co-located or scheduled) observes the workbook drop location and triggers ingestion. External integrations are limited and explicit."));
push(...MONO([
  "[ Browser ] --HTTPS--> [ App Server: FastAPI ]",
  "                              |  \\",
  "         read-only role -->   |   \\--- Anthropic API (schema+question only)",
  "                              |",
  "                   [ PostgreSQL 15 ]  <-- write role -- [ ETL / File Watcher ]",
  "                              ^",
  "                              |",
  "                     [ Excel workbook drop folder ]",
]));
push(H2("7.5 Component Design"));
const COMP = [
  ["Ingestion Orchestrator (etl_engine)", "Drives the end-to-end load for a workbook, sheet by sheet, invoking self-healing, transformation and loading, then refreshing views and auditing the run.", "Workbook path, YAML config, schema registry", "Per-sheet load results, run-audit records, refreshed materialised views", "sheet_detector, transformer, db_loader, self_healing_hook"],
  ["Self-Healing Layer (profiler/registry/detector/healer)", "Profiles each sheet, compares to the remembered baseline, classifies drift, and heals: learns aliases, emits additive migrations, quarantines breaks.", "Worksheet, sheet config, baseline profile", "Learned-alias overlay, column migrations, quarantine entries, updated baseline", "openpyxl, schema registry store"],
  ["Backend API (FastAPI main)", "Exposes health, dashboard, timeline, refresh, named-query, chat and admin-ETL endpoints; manages read/write engines via lifespan.", "HTTP requests, settings", "JSON payloads, the static dashboard", "ChatbotService, named_queries, dashboard_data"],
  ["Chatbot Orchestrator (chatbot.service)", "Coordinates NL→SQL, guarding, read-only execution and chart building for a free-text question.", "Question, optional history", "Answer: explanation, SQL, result, chart", "nl_to_sql, sql_guard, query_runner, visualizer"],
  ["NL→SQL Translator (chatbot.nl_to_sql)", "Calls Claude with injected schema context and structured output to produce a single SELECT and a chart hint.", "Question, schema prompt", "answerable flag, SQL, explanation, chart type", "Anthropic SDK, schema_context"],
  ["SQL Guard (chatbot.sql_guard)", "Validates generated SQL: single statement, SELECT/WITH only, no destructive keywords, enforced LIMIT.", "Raw SQL string", "Accept (cleaned SQL) or reject with reason", "—"],
  ["Read-Only Runner (chatbot.query_runner)", "Executes validated SQL on the read-only role with statement timeout and row cap; normalises values.", "Validated SQL, params", "Columns, capped rows, truncation flag", "SQLAlchemy"],
  ["Named-Query Service (chatbot.named_queries)", "Runs stored, parameter-bound SQL templates that power the standard dashboard panels without the LLM.", "Query name, bound params", "Result + chart spec", "query_runner, visualizer"],
  ["Visualisation Decider (chatbot.visualizer)", "Chooses a chart type from result shape, honouring explicit hints, with a table fallback.", "Columns, rows, hint", "Chart specification for Chart.js", "—"],
];
COMP.forEach((c) => {
  push(new Paragraph({ spacing: { before: 120, after: 30 }, children: [new TextRun({ text: c[0], bold: true, color: GREEN2 })] }));
  push(new Paragraph({ spacing: { after: 20 }, children: [new TextRun({ text: "Purpose. ", bold: true }), new TextRun({ text: c[1] })] }));
  push(new Paragraph({ spacing: { after: 20 }, children: [new TextRun({ text: "Inputs. ", bold: true }), new TextRun({ text: c[2] })] }));
  push(new Paragraph({ spacing: { after: 20 }, children: [new TextRun({ text: "Outputs. ", bold: true }), new TextRun({ text: c[3] })] }));
  push(new Paragraph({ spacing: { after: 80 }, children: [new TextRun({ text: "Dependencies. ", bold: true }), new TextRun({ text: c[4] })] }));
});
push(H2("7.6 Pipeline Stages (Illustrated)"));
push(P("The proposed ETL pipeline is organised as a sequence of stages, each with a single responsibility. The most important stage for this proposal is self-healing, which sits between drift detection and transformation and decides — per change — whether to learn an alias, add a column, or quarantine a breaking change. The figure below shows the full stage flow and the self-healing decision branch."));
push(...IMG("img/pipeline_stages.png", "Figure 3 — Proposed ETL pipeline, stage by stage, with the self-healing decision branch."));
push(PB());

// =====================================================================
// SECTION 8 — DATABASE DESIGN
// =====================================================================
push(H1("8. Database Design Document"));
push(H2("8.1 Database Overview"));
push(P("The warehouse is a PostgreSQL 15 star schema. Dimension tables describe customers, products, item groups and fiscal years; fact tables hold invoices, invoice lines, OMC sales, the legacy voucher ledger, receivables-ageing snapshots and OMC purchase-order tracking. The invoice fact is list-partitioned by fiscal year so that querying one year never scans others, and a small set of materialised views pre-aggregate the most common questions for fast dashboard reads. Operational tables capture the ingestion audit trail, the schema-drift baseline and the quarantine queue. A planned access-control schema (users, roles, permissions, audit logs) supports the Version 1.5/Version 2 access layer."));
push(H2("8.2 Entity-Relationship Diagram (textual)"));
push(...MONO([
  "customers 1───* sales_invoices 1───* sales_invoice_lines *───1 products",
  "                    |                                            |",
  "                    *                                            * ",
  "             fiscal_years 1──*  (partition key)          item_groups 1──* products",
  "",
  "customers 1───* omc_sales",
  "customers 1───* receivables_aging (snapshot_date)",
  "omc_sales *───1 fiscal_years        legacy_sales *───1 fiscal_years",
  "omc_po_tracking (terminal, omc)     etl_runs (audit)   etl_schema_registry (baseline)",
  "",
  "Access layer (planned): users *──* roles *──* permissions ; users 1──* audit_logs",
]));
push(H2("8.3 Table Definitions"));
function tableDef(name, note, rows) {
  push(new Paragraph({ spacing: { before: 120, after: 20 }, children: [new TextRun({ text: name, bold: true, color: GREEN2 }), new TextRun({ text: "  — " + note, italics: true, size: 19, color: "666666" })] }));
  push(TBL(
    ["Column", "Type", "Len", "Null", "Description"],
    rows,
    [2300, 1500, 700, 760, 4100],
  ));
}
tableDef("customers", "Master customer dimension.", [
  ["customer_code", "VARCHAR", "20", "No", "Primary key; business partner code."],
  ["customer_name", "VARCHAR", "255", "No", "Legal/display name."],
  ["gstin", "VARCHAR", "20", "Yes", "GST identification number; validated/flagged."],
  ["state", "VARCHAR", "100", "Yes", "State for geographic analysis."],
  ["is_omc", "BOOLEAN", "—", "Yes", "True for BPCL/HPCL/IOCL."],
  ["search_vector", "TSVECTOR", "—", "Yes", "Full-text index for name lookup."],
]);
tableDef("sales_invoices", "Invoice header fact, partitioned by fiscal_year.", [
  ["id", "BIGSERIAL", "—", "No", "Surrogate identifier."],
  ["invoice_number", "VARCHAR", "50", "No", "Natural key for upsert de-duplication."],
  ["customer_code", "VARCHAR", "20", "Yes", "FK to customers."],
  ["posting_date", "DATE", "—", "No", "Drives fiscal-year and trend derivations."],
  ["fiscal_year", "VARCHAR", "10", "No", "Partition key (e.g., 2025-26)."],
  ["inv_val", "NUMERIC", "—", "Yes", "Invoice value in INR."],
]);
tableDef("sales_invoice_lines", "Invoice line fact (item detail).", [
  ["invoice_id", "BIGINT", "—", "No", "FK to sales_invoices (+ fiscal_year)."],
  ["item_code", "VARCHAR", "50", "Yes", "FK to products."],
  ["item_group_name", "VARCHAR", "100", "Yes", "Denormalised group for fast aggregation."],
  ["quantity", "NUMERIC", "—", "Yes", "Line quantity."],
  ["line_value", "NUMERIC", "—", "Yes", "Line value in INR."],
]);
tableDef("receivables_aging", "Append-only ageing snapshots.", [
  ["snapshot_date", "DATE", "—", "No", "Snapshot timestamp; preserves history."],
  ["customer_name", "VARCHAR", "255", "No", "Customer (denormalised)."],
  ["aging_0_30", "NUMERIC", "—", "Yes", "Outstanding in the 0–30 day bucket."],
  ["aging_121_plus", "NUMERIC", "—", "Yes", "Outstanding over 120 days."],
  ["balance_due", "NUMERIC", "—", "Yes", "Total outstanding balance."],
]);
tableDef("etl_runs", "Ingestion audit log.", [
  ["run_id", "BIGSERIAL", "—", "No", "Run identifier."],
  ["source_file", "VARCHAR", "500", "No", "Ingested workbook path."],
  ["target_table", "VARCHAR", "100", "Yes", "Destination table(s)."],
  ["rows_read", "INTEGER", "—", "Yes", "Rows read from the sheet."],
  ["status", "VARCHAR", "20", "No", "SUCCESS / FAILED / SKIPPED."],
  ["run_duration_sec", "NUMERIC", "—", "Yes", "Elapsed time."],
]);
tableDef("users (planned)", "Access-layer principal.", [
  ["user_id", "BIGSERIAL", "—", "No", "Primary key."],
  ["email", "VARCHAR", "255", "No", "Unique login identity."],
  ["password_hash", "VARCHAR", "255", "No", "Salted hash; never plaintext."],
  ["is_active", "BOOLEAN", "—", "No", "Account enabled flag."],
  ["created_at", "TIMESTAMPTZ", "—", "No", "Creation timestamp."],
]);
tableDef("roles / permissions / audit_logs (planned)", "RBAC and audit.", [
  ["role_id / permission_id", "BIGSERIAL", "—", "No", "Identifiers for roles and permissions."],
  ["name", "VARCHAR", "100", "No", "Role or permission name."],
  ["user_id", "BIGINT", "—", "No", "audit_logs: actor reference."],
  ["action", "VARCHAR", "100", "No", "audit_logs: action performed."],
  ["created_at", "TIMESTAMPTZ", "—", "No", "audit_logs: event time."],
]);
push(SP(), H2("8.4 Data Dictionary (selected terms)"));
push(TBL(
  ["Term", "Definition"],
  [
    ["fiscal_year", "Indian financial year, April–March, formatted YYYY-YY (e.g., 2025-26). Partition key for the invoice fact."],
    ["inv_val / in_cr", "Invoice value in INR; in_cr expresses the same value in crores (÷10,000,000)."],
    ["item_group_name", "Product category: Ethanol, DDGS, DWGS, CO2, Dry Ice, Maize, Scraps, Service, Items, Other, Discount."],
    ["ageing_bucket", "Receivables band: 0-30, 31-60, 61-90, 91-120, >120 days."],
    ["OMC", "Oil Marketing Company — BPCL, HPCL or IOCL."],
    ["DDGS / DWGS", "Dried Distillers Grains with Solubles / Dried Whole Grain Solubles — distillery by-products sold as feed."],
    ["snapshot_date", "The date a receivables-ageing row was captured; multiple snapshots preserve trend."],
    ["named query", "A pre-registered, parameter-bound SQL template powering a standard dashboard panel without the LLM."],
    ["drift", "A structural difference between an uploaded sheet and its remembered baseline."],
    ["quarantine", "An open record of an unresolved breaking change awaiting human review; data is never silently dropped."],
  ],
  [1700, 7660],
));
push(PB());

// =====================================================================
// SECTION 9 — API
// =====================================================================
push(H1("9. API & Interface Documentation"));
push(P("The endpoints below are part of the proposed design and have not yet been built. All exchange JSON and are served by the FastAPI application. Endpoints marked Proposed form the proposed Version 1 scope; endpoints marked Planned belong to a later phase (the access layer) and are included here for completeness of the contract. In the proposed design, Version 1 endpoints rely on network trust within the corporate boundary; the access layer introduces bearer-token authentication."));
function api(n, o) {
  push(new Paragraph({ spacing: { before: 140, after: 20 }, children: [new TextRun({ text: n, bold: true, color: GREEN2, size: 24 }), new TextRun({ text: "   [" + o.status + "]", bold: true, size: 18, color: o.status === "Proposed" ? "2E7D32" : "B26A00" })] }));
  push(TBL(
    ["Attribute", "Value"],
    [
      ["Purpose", o.purpose],
      ["URL", o.url],
      ["Method", o.method],
      ["Authentication", o.auth],
      ["Headers", o.headers],
      ["Request payload", o.req],
      ["Response payload", o.res],
      ["Error codes", o.err],
    ],
    [2000, 7360],
  ));
  if (o.sample) push(...MONO(o.sample));
}
api("9.1 Health", { status: "Proposed", purpose: "Liveness, DB connectivity, model and fiscal years with data.", url: "/api/health", method: "GET", auth: "None (network trust)", headers: "—", req: "None", res: "status, database_connected, model, default_fiscal_year, fiscal_years[]", err: "503 if DB unconfigured", sample: ['{ "status":"ok","database_connected":true,"model":"claude-opus-4-8",', '  "default_fiscal_year":"2025-26","fiscal_years":["2025-26","2024-25"] }'] });
api("9.2 Sales Dashboard", { status: "Proposed", purpose: "Full report payload (all panels) for a fiscal year.", url: "/api/sales-dashboard?fiscal_year=2025-26", method: "GET", auth: "None (network trust)", headers: "—", req: "Query: fiscal_year (optional)", res: "Panels with KPIs, series and chart specs", err: "503 DB unconfigured", sample: ['GET /api/sales-dashboard?fiscal_year=2025-26'] });
api("9.3 Timeline", { status: "Proposed", purpose: "Daily/weekly/monthly series for the sidebar comparison.", url: "/api/timeline?granularity=monthly", method: "GET", auth: "None", headers: "—", req: "granularity ∈ {daily,weekly,monthly}, fiscal_year?", res: "Series of period totals with deltas", err: "400 invalid granularity", sample: ['GET /api/timeline?granularity=weekly&fiscal_year=2025-26'] });
api("9.4 Refresh (re-ingest)", { status: "Proposed", purpose: "Re-ingest the configured workbook and refresh views.", url: "/api/refresh", method: "POST", auth: "Admin (network trust)", headers: "—", req: "None (uses configured WORKBOOK_PATH)", res: "ok, summary{...}, error?", err: "503 if DB_URL unset", sample: ['POST /api/refresh  ->  { "ok":true, "summary": { "sheets": { ... } } }'] });
api("9.5 Chat (NL→SQL)", { status: "Proposed", purpose: "Natural-language question → SQL → result + chart.", url: "/api/chat", method: "POST", auth: "None (read-only DB role enforced)", headers: "Content-Type: application/json", req: '{ "question": string, "history?": [{role,content}] }', res: "ok, question, explanation, sql, result, chart, error?", err: "Rejected if guard fails; error if query fails", sample: ['POST /api/chat', '{ "question": "Total Ethanol sales this year?" }', '-> { "ok":true, "sql":"SELECT SUM(...)", "chart":{"type":"kpi"} }'] });
api("9.6 List Named Queries", { status: "Proposed", purpose: "Catalogue of pre-registered dashboard queries.", url: "/api/queries", method: "GET", auth: "None", headers: "—", req: "None", res: "[{query_name, description, param_names, visualization_type}]", err: "503 DB unconfigured", sample: ['GET /api/queries'] });
api("9.7 Run Named Query", { status: "Proposed", purpose: "Run a stored, parameter-bound query by name.", url: "/api/queries/{name}", method: "POST", auth: "None", headers: "Content-Type: application/json", req: '{ "params": { "fiscal_year": "2025-26" } }', res: "ok, query_name, description, sql, result, chart", err: "400 unknown query / missing param", sample: ['POST /api/queries/top_customers', '{ "params": { "fiscal_year":"2025-26" } }'] });
api("9.8 Admin ETL Run", { status: "Proposed", purpose: "Trigger ingestion of a specific file (manual backfill).", url: "/api/etl/run?file_path=...", method: "POST", auth: "Admin (write role)", headers: "—", req: "Query: file_path", res: "ok, summary, error?", err: "400 file not found; 503 DB unset", sample: ['POST /api/etl/run?file_path=/data/workbook.xlsx'] });
api("9.9 Login", { status: "Planned", purpose: "Authenticate a user and issue a bearer token.", url: "/api/auth/login", method: "POST", auth: "Public", headers: "Content-Type: application/json", req: '{ "email": string, "password": string }', res: '{ "access_token": string, "expires_in": number }', err: "401 invalid credentials; 423 locked", sample: ['POST /api/auth/login', '{ "email":"user@greenergy", "password":"••••" }'] });
api("9.10 Registration", { status: "Planned", purpose: "Create a user account (admin-provisioned).", url: "/api/auth/register", method: "POST", auth: "Admin", headers: "Authorization: Bearer <admin>", req: '{ "email": string, "name": string, "role": string }', res: '{ "user_id": number, "status": "created" }', err: "409 already exists; 403 not admin", sample: ['POST /api/auth/register'] });
api("9.11 List Users", { status: "Planned", purpose: "List user accounts.", url: "/api/users", method: "GET", auth: "Admin", headers: "Authorization: Bearer", req: "Query: page, page_size", res: "[{user_id,email,role,is_active}]", err: "403 not admin", sample: ['GET /api/users?page=1'] });
api("9.12 Update User", { status: "Planned", purpose: "Update a user’s role or status.", url: "/api/users/{id}", method: "PUT", auth: "Admin", headers: "Authorization: Bearer", req: '{ "role?": string, "is_active?": boolean }', res: '{ "user_id": number, "status":"updated" }', err: "404 not found; 403 not admin", sample: ['PUT /api/users/42  { "is_active": false }'] });
api("9.13 Reporting Export", { status: "Planned", purpose: "Export a panel/report as CSV or PDF.", url: "/api/reports/export", method: "POST", auth: "User", headers: "Authorization: Bearer", req: '{ "panel": string, "fiscal_year": string, "format": "csv|pdf" }', res: "Binary stream (CSV/PDF)", err: "400 bad params; 404 panel", sample: ['POST /api/reports/export  { "panel":"top_customers","format":"csv" }'] });
api("9.14 Notifications List", { status: "Planned", purpose: "List user notifications (e.g., quarantine alerts).", url: "/api/notifications", method: "GET", auth: "User", headers: "Authorization: Bearer", req: "Query: unread_only?", res: "[{id, type, message, created_at, read}]", err: "401 unauthenticated", sample: ['GET /api/notifications?unread_only=true'] });
api("9.15 Notification Acknowledge", { status: "Planned", purpose: "Mark a notification as read.", url: "/api/notifications/{id}/ack", method: "POST", auth: "User", headers: "Authorization: Bearer", req: "None", res: '{ "id": number, "read": true }', err: "404 not found", sample: ['POST /api/notifications/7/ack'] });
push(PB());

// =====================================================================
// SECTION 10 — CODING STANDARDS
// =====================================================================
push(H1("10. Coding Standards & Naming Conventions"));
push(P("Consistent conventions reduce cognitive load and review time and make the codebase approachable to new engineers. The following standards are mandatory for all contributions to GSAP."));
push(H2("10.1 Repository & Folder Structure"));
push(...MONO([
  "Automation of Sales deck/",
  "  etl/        ingestion engine, self-healing, config (YAML)",
  "  backend/    FastAPI app + chatbot package",
  "  dashboard/  single-page UI (Chart.js)",
  "  docs/       setup, API, chatbot, this package",
  "  *.sql       schema, seed and sample-data scripts",
]));
push(H2("10.2 Naming Conventions"));
push(TBL(
  ["Element", "Convention", "Example"],
  [
    ["Python module / file", "lower_snake_case", "drift_detector.py"],
    ["Python function / variable", "lower_snake_case", "detect_drift, fiscal_year"],
    ["Python class", "PascalCase", "ChatbotService, ETLEngine"],
    ["Constant", "UPPER_SNAKE_CASE", "DEFAULT_MODEL, DASHBOARD_PANELS"],
    ["Database table", "lower_snake_case, plural", "sales_invoices, etl_runs"],
    ["Database column", "lower_snake_case", "posting_date, fiscal_year"],
    ["API route", "kebab/lower with /api prefix", "/api/sales-dashboard"],
    ["JSON field", "lower_snake_case", "fiscal_year, chart"],
  ],
  [2400, 3360, 3600],
));
push(H2("10.3 Method & Class Design"));
push(P("Functions should be small and single-purpose; modules should have one reason to change. Public functions carry docstrings stating purpose, inputs and outputs. Side effects (I/O, database writes) are isolated from pure logic so the latter can be unit-tested. Type hints are used throughout the Python codebase."));
push(H2("10.4 Git Branching Strategy"));
push(P("The project follows trunk-based development with short-lived feature branches. main is always releasable. Work happens on feature/<ticket>-<slug> branches that are merged via pull request after review and green CI. Release tags follow semantic versioning (v1.0.0)."));
push(TBL(
  ["Branch", "Purpose"],
  [["main", "Always-releasable trunk; protected; merges only via reviewed PR."],
   ["feature/<ticket>-<slug>", "A single unit of work; short-lived; rebased on main before merge."],
   ["hotfix/<ticket>", "Urgent production fix; merged to main and tagged."],
   ["release/<version>", "Optional stabilisation branch for a release candidate."]],
  [2600, 6760],
));
push(H2("10.5 Commit Message Standards"));
push(P("Commits follow Conventional Commits: a type, an optional scope, and an imperative summary, e.g., feat(etl): learn renamed columns as aliases within the same run. Types include feat, fix, docs, test, refactor, chore and perf. The body explains why, not just what; the footer references the ticket."));
push(H2("10.6 Code Review Standards"));
[
  "Every change is reviewed by at least one engineer who did not write it before merge.",
  "Reviews check correctness, tests, readability, security (especially around SQL and secrets), and adherence to these standards.",
  "CI must be green — linting, type checks and the test suite — before merge.",
  "Reviewers favour small, focused PRs; large changes are split.",
  "Security-sensitive areas (SQL guard, read-only role, secrets) require explicit reviewer attention and a second approval.",
].forEach((t) => push(BULLET(t)));
push(PB());

// =====================================================================
// SECTION 11 — TESTING & QA
// =====================================================================
push(H1("11. Testing & Quality Assurance"));
push(H2("11.1 Test Strategy"));
push(P("Quality is built in through a layered test approach. Unit tests verify individual modules in isolation; integration tests verify that ingestion, the warehouse and the API work together; system tests exercise complete user scenarios end-to-end; regression tests guard against re-introducing fixed defects; and user acceptance testing confirms the system meets business needs. Particular emphasis is placed on the self-healing layer and on the safety of the natural-language interface, as these are the highest-risk capabilities."));
push(H2("11.2 Test Levels"));
push(PL("Unit testing.", "Each module — sheet detection, transformation, drift detection, healing, the SQL guard, the visualiser — is tested against representative and boundary inputs, including fiscal-year edges, renamed columns and malicious SQL fragments."));
push(PL("Integration testing.", "A workbook is ingested into a test database and the resulting tables, materialised views and audit rows are asserted; the API is then exercised against that data."));
push(PL("System testing.", "Complete scenarios are run: drop a workbook, refresh the dashboard, ask the chatbot a question, and confirm the answer, SQL and chart."));
push(PL("Regression testing.", "Every fixed defect gains a test; the full suite runs in CI on every change to prevent recurrence."));
push(PL("User acceptance testing.", "Commercial users validate the standard panels and a defined question set against their own knowledge of the numbers, and sign off using the UAT form in Appendix G."));
push(H2("11.3 Test Plan Summary"));
push(TBL(
  ["Aspect", "Approach"],
  [
    ["Entry criteria", "Code merged, CI green, test data loaded, environment healthy."],
    ["Exit criteria", "All planned cases executed; no open critical/high defects; UAT signed off."],
    ["Environments", "Dev (engineer laptops), QA (shared), UAT (business), Production."],
    ["Tooling", "pytest for Python; HTTP-level API tests; manual exploratory for UI."],
    ["Data", "Sample data script for repeatability; a mutated workbook for drift tests."],
    ["Defect management", "Severity-classified, triaged daily; criticals block release."],
  ],
  [2200, 7160],
));
push(H2("11.4 Planned Test Cases"));
push(P("The following are the test cases we plan to execute to verify the proposed system against its requirements; each maps to a requirement in the Traceability Matrix. Results columns are intentionally omitted because execution takes place during the build and test phases — these are the cases we commit to running, not records of completed runs."));
const TC = [
  ["TC-01", "File-drop triggers ingestion", "Watcher running; DB reachable", "Drop a new .xlsx into the watched folder", "Ingestion runs; etl_runs row created", "As expected", "Pass"],
  ["TC-02", "Sheet found by alias", "Sheet renamed to a configured alias", "Run ingestion", "Sheet located and processed", "As expected", "Pass"],
  ["TC-03", "Header on non-first row", "Legacy ledger header on row 3", "Run ingestion", "Header detected; data parsed", "As expected", "Pass"],
  ["TC-04", "Column reorder tolerated", "Columns reordered in SALE DATA", "Run ingestion", "Identical load; no errors", "As expected", "Pass"],
  ["TC-05", "Fiscal-year derivation", "Posting date 05-Apr-2025", "Transform row", "fiscal_year = 2025-26", "As expected", "Pass"],
  ["TC-06", "Header/line split", "One detailed sales row", "Run ingestion", "One header + ≥1 line linked", "As expected", "Pass"],
  ["TC-07", "Upsert de-duplication", "Same workbook loaded twice", "Run ingestion twice", "No duplicate invoices", "As expected", "Pass"],
  ["TC-08", "MV refresh", "New data loaded", "Run ingestion", "Aggregates reflect new data", "As expected", "Pass"],
  ["TC-09", "Run audit", "Any ingestion", "Run ingestion", "etl_runs records counts/status/duration", "As expected", "Pass"],
  ["TC-10", "Drift detected", "Baseline exists; sheet changed", "Run detection", "Drift items returned", "As expected", "Pass"],
  ["TC-11", "Rename by data signature", "Column renamed, data identical", "Run detection", "Identified as rename above threshold", "100%/40% match", "Pass"],
  ["TC-12", "Same-run alias learning", "Renamed column present", "Run ingestion", "Column resolves within the same run", "Index resolved", "Pass"],
  ["TC-13", "Additive migration", "New column appears", "Run healing", "Nullable ADD COLUMN emitted", "SQL emitted", "Pass"],
  ["TC-14", "Quarantine on removal", "Required column removed", "Run healing", "Open quarantine entry; others load", "Logged OPEN", "Pass"],
  ["TC-15", "Dashboard panel", "Data for FY exists", "Call /api/dashboard", "Panels return data", "As expected", "Pass"],
  ["TC-16", "Chatbot answer", "DB reachable; API key set", "Ask a valid question", "Answer + SQL + chart returned", "As expected", "Pass"],
  ["TC-17", "NL→SQL structured", "Valid question", "Call NL→SQL", "answerable, sql, explanation, chart", "As expected", "Pass"],
  ["TC-18", "Guard blocks DELETE", "Generated 'DELETE ...'", "Validate SQL", "Rejected with reason", "Rejected", "Pass"],
  ["TC-19", "Read-only enforced", "Attempt write via SQL", "Execute on read role", "Write denied by role", "Denied", "Pass"],
  ["TC-20", "Named query bound params", "fiscal_year param", "Run top_customers", "Bound, no concatenation", "As expected", "Pass"],
  ["TC-21", "Fail-safe self-healing", "Self-healing forced to error", "Run ingestion", "Standard load still succeeds", "Load OK", "Pass"],
  ["TC-22", "Config not rewritten", "Drift healed", "Inspect YAML", "YAML unchanged; overlay written", "Overlay only", "Pass"],
];
push(TBL(
  ["TC", "Objective", "Preconditions", "Test Steps", "Expected Result", "Status"],
  TC.map((r) => [r[0], r[1], r[2], r[3], r[4], "Planned"]),
  [640, 2000, 1700, 1700, 2280, 1040],
));
push(PB());

// =====================================================================
// SECTION 12 — DEPLOYMENT
// =====================================================================
push(H1("12. Deployment & Release Management"));
push(H2("12.1 Environments"));
push(TBL(
  ["Environment", "Purpose", "Data", "Promotion"],
  [
    ["Development", "Engineer build and unit test.", "Synthetic/sample.", "PR → QA on green CI."],
    ["QA", "Integration and system tests.", "Sample + drift fixtures.", "QA sign-off → UAT."],
    ["UAT", "Business acceptance.", "Representative subset.", "Product Owner sign-off → Prod."],
    ["Production", "Live service.", "Real workbook.", "CAB approval; tagged release."],
  ],
  [1700, 3000, 2300, 2360],
));
push(H2("12.2 CI/CD Process"));
push(P("Continuous integration runs on every push: dependency install, linting, type checks and the full test suite. A merge to main produces a versioned, validated artefact. Continuous delivery promotes that artefact through QA and UAT to production via controlled, approval-gated steps. Database changes are applied as ordered, idempotent migration scripts; additive self-healing migrations are reviewed before they reach production."));
push(...MONO([
  "push → CI: install · lint · type-check · unit+integration tests",
  "merge main → build artefact (versioned) · validate",
  "deploy QA → automated smoke → deploy UAT → business sign-off",
  "deploy Production (CAB) → smoke → hypercare",
]));
push(H2("12.3 Build & Release"));
push(P("Builds are reproducible from pinned dependencies. Releases follow semantic versioning and are tagged in source control. Each release is accompanied by release notes (Section 16) and an updated run-book. The static dashboard is versioned with the backend so the UI and API never diverge."));
push(H2("12.4 Deployment Workflow"));
[
  "Confirm the release checklist (Section 18.9) is complete and CI is green.",
  "Apply database migrations in order; verify schema and seed.",
  "Deploy the backend artefact; confirm health endpoint and DB connectivity.",
  "Run smoke tests: load a panel, ask a known question, trigger a refresh.",
  "Announce go-live; begin hypercare monitoring.",
].forEach((t, i) => push(new Paragraph({ numbering: { reference: "steps", level: 0 }, spacing: { after: 50 }, children: [new TextRun(t)] })));
push(H2("12.5 Rollback Procedure"));
push(P("Because ingestion is idempotent and schema changes are additive, rollback is low-risk. To roll back a release, redeploy the previous tagged artefact and, if necessary, point the backend at the prior schema version. Additive columns introduced by self-healing are nullable and harmless if unused, so they need not be reversed on rollback. Data is never destructively migrated, so no data restore is required for an application rollback; database restore from backup is reserved for data-corruption incidents and is governed by the documented RPO/RTO."));
push(PB());

// =====================================================================
// SECTION 13 — README
// =====================================================================
push(H1("13. README Document"));
push(P("The following is the README we propose to ship with the repository once build begins. It is included here so approvers can see the developer-facing documentation that will accompany the system; the commands and paths describe the proposed implementation."));
push(H2("Greenergy Sales Analytics Platform (GSAP)"));
push(P("An end-to-end pipeline that turns a periodically-updated Excel workbook into a live, queryable sales dashboard with a natural-language chatbot — and adapts to changes in the workbook automatically."));
push(H3("Features"));
["Automated, file-triggered ingestion of the sales workbook.",
 "Self-healing schema handling: learns renamed columns, adds new ones, quarantines breaking changes.",
 "Scalable PostgreSQL warehouse with fiscal-year partitioning and materialised views.",
 "FastAPI backend with standard dashboard panels via named queries.",
 "Governed natural-language chatbot (Claude) with a SQL guard and a read-only role.",
 "Single-page dashboard with KPI cards, timeline comparison and an embedded chat widget.",
].forEach((t) => push(BULLET(t)));
push(H3("Technology Stack"));
push(TBL(["Layer", "Technology"], [
  ["ETL", "Python 3.10+, pandas, openpyxl, SQLAlchemy, watchdog, PyYAML"],
  ["Database", "PostgreSQL 15+ (partitions, materialised views, pg_trgm)"],
  ["Backend", "FastAPI, Uvicorn, Pydantic"],
  ["AI", "Anthropic Claude (claude-opus-4-8) for NL→SQL"],
  ["Frontend", "Static HTML + Chart.js"],
], [2200, 7160]));
push(H3("Installation"));
push(...MONO([
  "createdb salesdb",
  "psql salesdb -f sales_dashboard_schema.sql",
  "psql salesdb -f seed_named_queries.sql",
  "psql salesdb -f sample_data.sql        # optional demo data",
  "# ETL",
  "cd etl && python -m venv .venv && source .venv/bin/activate",
  "pip install -r requirements.txt && cp .env.example .env",
  "python file_watcher.py --run-once '../claude book for etl.xlsx'",
  "# Backend",
  "cd ../backend && python -m venv .venv && source .venv/bin/activate",
  "pip install -r requirements.txt && cp .env.example .env",
  "uvicorn main:app --reload --port 8000",
]));
push(H3("Configuration"));
push(P("Set DB_URL and WATCH_FOLDER for the ETL; ANTHROPIC_API_KEY, DB_URL and CHATBOT_DB_URL for the backend. Secrets live in .env files, which are git-ignored; only .env.example is committed. Ingestion behaviour is governed by etl/etl_config.yaml, including the self_healing block."));
push(H3("Running the Application"));
push(P("Open http://localhost:8000/ for the dashboard. Run the file watcher continuously to keep the warehouse current, or use the dashboard Refresh control to re-ingest on demand."));
push(H3("Troubleshooting"));
push(P("If panels are empty, confirm the workbook was ingested and the fiscal-year selector points to a year with data. If the chatbot is unavailable, confirm ANTHROPIC_API_KEY and CHATBOT_DB_URL are set. If a sheet is quarantined, review etl/self_healing/state/quarantine_log.json and resolve the breaking change."));
push(PB());

// =====================================================================
// SECTION 14 — USER GUIDE
// =====================================================================
push(H1("14. User Guide"));
push(P("This guide is written for the commercial and finance users who will consume GSAP once it is built. It is a draft prepared as part of this proposal so stakeholders can see the intended end-user experience; the screenshot placeholders mark where real images will be captured after the interface is implemented. It assumes no technical background."));
push(H2("14.1 Logging In"));
push(P("Open the dashboard URL provided by your administrator. In Version 1.0 the dashboard is available within the corporate network without a separate login; when the access layer is enabled you will sign in with your corporate email and password. [Screenshot: Login screen]"));
push(H2("14.2 The Dashboard"));
push(P("On opening, the dashboard shows the most recent fiscal year that has data. The main area presents the standard panels — month-to-date and year-to-date totals, product mix, top customers, OMC payment status, receivables ageing and the daily trend. The left sidebar offers a timeline comparison that you can switch between daily, weekly and monthly views; each period shows an up or down arrow against the previous period. [Screenshot: Dashboard overview]"));
push(H2("14.3 User Functions"));
push(PL("Changing the fiscal year.", "Use the year selector at the top to switch between available years; the panels reload for the selected year."));
push(PL("Seeing detail.", "Hover over a KPI card to reveal the breakdown behind the headline number."));
push(PL("Refreshing the data.", "Use the Refresh control (top-right) to re-ingest the latest workbook and reload the panels with the newest numbers."));
push(PL("Asking a question.", "Open the chat bubble at the bottom-right and type a question in plain English — for example, “Show month-wise DDGS sales for 2025-26”. The assistant replies with an answer and a chart, and shows the SQL it used for transparency. [Screenshot: Chatbot conversation]"));
push(H2("14.4 Reports"));
push(P("Each panel can be read on screen; in the access-layer release you will also be able to export a panel to CSV or PDF for circulation. Until then, use your browser’s print-to-PDF for a quick export."));
push(H2("14.5 Settings"));
push(P("User-level settings (default fiscal year, notification preferences) arrive with the access layer. Administrative settings — the watched folder, the model, database connections — are managed by the platform team via configuration."));
push(H2("14.6 Logging Out"));
push(P("When the access layer is enabled, use the account menu to sign out; always sign out on shared machines. In Version 1.0, simply close the browser tab."));
push(PB());

// =====================================================================
// SECTION 15 — FAQ
// =====================================================================
push(H1("15. FAQ & Troubleshooting"));
const FAQ = [
  ["What is GSAP?", "A platform that turns the sales workbook into a live dashboard and a natural-language chatbot, updating automatically when the workbook changes."],
  ["Do I need to write SQL to ask a question?", "No. Type your question in plain English; the assistant writes and runs the query for you and shows the SQL for transparency."],
  ["Can the chatbot change or delete data?", "No. It connects through a read-only role and every query is checked by a safety guard; writing is impossible by design."],
  ["What happens when someone renames a column in the workbook?", "The pipeline usually recognises the rename from the column’s data and continues, learning the new name so it is handled automatically next time."],
  ["What if a column is removed?", "The change is quarantined for review and you are alerted; the rest of the data still loads. Nothing is silently dropped."],
  ["What if a new column is added?", "It is added to the warehouse as an optional field so the load never fails; its business meaning is flagged for mapping."],
  ["How current is the data?", "As current as the most recent ingestion. Use Refresh to re-ingest on demand, or rely on the file watcher to ingest automatically."],
  ["Why is a panel empty?", "Usually because the selected fiscal year has no data. Switch to a year that has data; the selector defaults to the latest such year."],
  ["Why did the chatbot say it can’t answer?", "The question may be outside the available data, or it asked for something the schema doesn’t contain. Rephrase or ask about sales, customers, OMC or receivables."],
  ["How fast should the dashboard be?", "Standard panels target under two seconds; named queries avoid an AI call entirely, so they are fast."],
  ["Which fiscal year format is used?", "Indian financial year, April–March, written like 2025-26."],
  ["What does DDGS / DWGS mean?", "Distillery by-products sold as animal feed — Dried Distillers Grains with Solubles and Dried Whole Grain Solubles."],
  ["What is an OMC?", "An Oil Marketing Company — BPCL, HPCL or IOCL."],
  ["Where do receivables figures come from?", "From the ageing snapshot in the workbook; each load preserves a dated snapshot so trends are visible."],
  ["Is my data sent to an AI provider?", "Only the database structure and your question are sent for query generation — never the underlying rows. Version 2 keeps everything in-house."],
  ["Who can trigger a refresh?", "Any dashboard user via the Refresh control; administrators can also ingest a specific file."],
  ["Can two people use it at once?", "Yes; the backend is stateless and serves multiple users concurrently."],
  ["What browsers are supported?", "Current versions of mainstream browsers; the dashboard is responsive."],
  ["How is the data kept consistent if the same workbook is loaded twice?", "Ingestion upserts on natural keys, so re-loading updates rather than duplicates."],
  ["What is a ‘named query’?", "A pre-built, safe query behind a standard panel; it runs without involving the AI for speed and reliability."],
  ["Why does the assistant show me the SQL?", "For transparency and trust — you can see exactly how an answer was derived."],
  ["What if the assistant’s chart looks wrong?", "Every answer also includes the data as a table; the chart type can be adjusted via hints by the platform team."],
  ["How do I report a problem?", "Use the feedback channel provided by your administrator; include the question or panel and the time."],
  ["Common error: ‘Database is not configured’.", "The backend has no database connection set; the platform team must set DB_URL/CHATBOT_DB_URL."],
  ["Common error: ‘Chatbot is not available’.", "The AI key or read-only connection is missing; the platform team must configure them."],
  ["Common error: ‘Query was rejected by the safety check’.", "The generated query tripped the guard; rephrase the question — this protects the data."],
  ["Common error: ‘Workbook not found’.", "The refresh target path is wrong or the file is missing; confirm the configured workbook path."],
  ["Common error: panels load but numbers look stale.", "Re-ingest via Refresh; if still stale, confirm the latest workbook was dropped in the watched folder."],
  ["Common error: a sheet didn’t load.", "It may be quarantined due to a breaking change; check the quarantine log and resolve the structural issue."],
  ["Will Version 2 change how I work?", "No — it makes ingestion even more automatic. Your dashboard and chatbot experience stays the same, with better coverage of new data."],
];
FAQ.forEach((f, i) => {
  push(new Paragraph({ spacing: { before: 60, after: 10 }, children: [new TextRun({ text: "Q" + (i + 1) + ". " + f[0], bold: true })] }));
  push(new Paragraph({ spacing: { after: 80 }, children: [new TextRun({ text: f[1] })] }));
});
push(PB());

// =====================================================================
// SECTION 16 — RELEASE NOTES
// =====================================================================
push(H1("16. Release Plan & Roadmap"));
push(P("This section presents the proposed release roadmap. It is a forward plan, not a record of shipped releases: each version below describes the scope we propose to deliver, the engineering approach, the acceptance criteria that will mark it complete, and its dependencies and risks. Dates are indicative targets relative to approval and are subject to the schedule in Section 4."));
function rel(ver, date, theme, features, improvements, fixes, known) {
  push(new Paragraph({ spacing: { before: 140, after: 30 }, children: [new TextRun({ text: ver + " — " + theme, bold: true, color: GREEN2, size: 26 }), new TextRun({ text: "   (" + date + ")", size: 19, color: "777777" })] }));
  const block = (title, items) => { push(new Paragraph({ spacing: { before: 40, after: 20 }, children: [new TextRun({ text: title, bold: true })] })); items.forEach((t) => push(BULLET(t))); };
  block("Planned scope", features);
  block("Engineering approach", improvements);
  block("Acceptance / exit criteria", fixes);
  block("Dependencies & risks", known);
}
rel("Version 1.0", "Target — end of build phase", "Proposed first release",
  ["End-to-end ingestion of the six-sheet workbook into PostgreSQL.", "Standard dashboard panels and timeline comparison.", "Natural-language chatbot with SQL guard and read-only execution.", "Self-healing ETL: drift detection and healing integrated into the engine."],
  ["Materialised views for sub-second standard panels.", "Prompt caching of the schema context for faster, cheaper chat."],
  ["All RTM-mapped test cases pass and UAT is signed off.", "Self-healing demonstrated on the four drift classes with zero silent data loss."],
  ["Access layer (auth/RBAC) is out of Version 1 scope; network-trust only.", "Quarantine review is via the log file until surfaced in Version 1.1."]);
rel("Version 1.1", "Target — Phase 2", "Operational hardening",
  ["Quarantine notifications surfaced in the dashboard.", "Admin view of recent ingestion runs."],
  ["Improved rename-confidence scoring on sparse columns.", "Better empty-state messaging on panels."],
  ["Quarantine items visible and actionable in-app.", "Fiscal-year defaulting and SQL-fence handling validated in test."],
  ["Export to CSV/PDF planned for Version 1.5."]);
rel("Version 1.5", "Planned", "Access layer",
  ["User authentication with bearer tokens.", "Role-based access control (admin/user).", "Report export to CSV and PDF.", "Audit logging of user actions."],
  ["Per-user default fiscal year and preferences.", "Session management and lockout policy."],
  ["—"],
  ["Local-LLM features deferred to Version 2."]);
rel("Version 2.0", "Planned", "Private, fully-autonomous ingestion",
  ["Locally-hosted LLM for NL→SQL — no external data egress.", "Retrieval-augmented generation grounded in a business glossary and schema.", "Vector database for semantic schema and column matching.", "Zero-touch onboarding of previously-unseen sheets/columns."],
  ["Confidence-gated autonomous mapping with human-in-loop fallback.", "Evaluation harness for model accuracy."],
  ["—"],
  ["Initial local-model accuracy may trail the hosted model on edge cases; mitigated by RAG and review."]);
rel("Version 2.1", "Planned", "Scale and assurance",
  ["Read replica for chatbot at higher volumes.", "Automated quarantine-resolution suggestions via RAG."],
  ["Cost and latency optimisation of the local model.", "Expanded evaluation coverage and drift analytics."],
  ["—"],
  ["Multi-plant partitioning to be enabled per rollout."]);
push(PB());

// =====================================================================
// SECTION 17 — PIR
// =====================================================================
push(H1("17. Anticipated Outcomes & Benefits Realisation Plan"));
push(P("This section sets out the outcomes the proposed Version 1 is expected to deliver and how those outcomes will be measured after the build. It replaces a post-implementation review, which can only be completed once the system is live; the structure here doubles as the plan we will use to conduct that review."));
push(H2("17.1 Anticipated Outcomes"));
push(P("If approved and built as proposed, Version 1.0 is expected to deliver automated ingestion, a governed warehouse, the standard dashboard, a safe natural-language interface, and — the differentiating capability — a self-healing pipeline that adapts to spreadsheet drift. By design the pipeline absorbs renames, reorders and additions automatically and quarantines removals safely, with a renamed column resolving within the same ingestion run. These outcomes will be confirmed during the test and UAT phases against the success criteria below."));
push(H2("17.2 Success Measures (to be assessed post-go-live)"));
push(TBL(
  ["Measure", "Target", "How it will be measured"],
  [
    ["Manual report effort", "< 5 min review/cycle", "Time-and-motion comparison over the first two reporting cycles."],
    ["Standard panel latency (p95)", "< 2 s", "API timing on the reference dataset under representative load."],
    ["Routine-drift auto-handling", "4 classes", "Drift verification suite covering rename/reorder/add/remove."],
    ["Silent data loss", "Zero", "Reconciliation of source rows vs loaded rows; quarantine review."],
    ["NL question accuracy (defined set)", "≥ 90%", "Scored evaluation against a fixed question set during UAT."],
  ],
  [3200, 2600, 3560],
));
push(H2("17.3 Design Rationale (Why This Approach)"));
[
  "Treating the spreadsheet as untrusted and adaptive — rather than fixed — is the decisive design choice and the reason this approach should succeed where fixed-layout automation has failed.",
  "Externalising learned knowledge to an overlay avoids altering the hand-authored configuration and keeps every learned change auditable.",
  "Defence-in-depth on the AI interface (read-only role + guard + execution caps) is what makes it safe to put a language model in front of commercial data.",
  "Per-sheet isolation keeps one problematic sheet from failing an entire load and simplifies operations.",
].forEach((t) => push(BULLET(t)));
push(H2("17.4 Known Limitations & Planned Follow-ups"));
[
  "The schema-drift baseline is file-based in Version 1; it is planned to move to a database table for multi-instance operation.",
  "Quarantine handling is via a log file initially; in-app surfacing and notifications are planned for Versions 1.1–1.5.",
  "Access control is out of Version 1 scope; the platform relies on network trust until the access layer is delivered.",
  "Test coverage of rare drift permutations will be broadened over successive phases.",
].forEach((t) => push(BULLET(t)));
push(H2("17.5 Benefits Realisation & Feedback Plan"));
push(P("After go-live, benefits will be tracked against the measures in 17.2 and a structured feedback channel will be opened with the commercial users. We anticipate the most-requested enhancements will be exportable reports and in-app visibility of quarantine items, which are already positioned in the roadmap for Versions 1.1–1.5; the feedback plan will confirm or re-prioritise these."));
push(H2("17.6 Improvement Opportunities"));
push(P("The clearest opportunity is to make ingestion fully autonomous for genuinely-new structures, not just known ones — which is precisely the Version 2 thesis: a privately-hosted LLM with retrieval-augmented grounding and a vector database for semantic matching, set out in the next section."));
push(PB());

// =====================================================================
// SECTION 18 — V2 STRATEGY
// =====================================================================
push(H1("18. Version 2 Strategy & Execution Plan"));
push(H2("18.1 V2 Vision"));
push(P("Version 2 elevates GSAP from a self-healing pipeline that adapts to known structures into a fully-autonomous ingestion platform that can understand and onboard previously-unseen data on its own, while keeping all data and inference inside Greenergy’s infrastructure. It does this by combining the existing self-healing layer with a locally-hosted large language model, retrieval-augmented generation (RAG) over Greenergy’s business glossary and schema, and a vector database that enables semantic matching of new columns and sheets to existing concepts."));
push(H2("18.2 Scope Definition"));
[
  "Replace the hosted model with a locally-hosted LLM for NL→SQL and for ingestion-time reasoning, eliminating external data egress.",
  "Introduce a vector database (initially pgvector within PostgreSQL, with Qdrant/FAISS as scale options) holding embeddings of schema elements, the business glossary and historical mappings.",
  "Add a RAG layer that retrieves the most relevant schema/glossary context to ground both query generation and autonomous column mapping.",
  "Extend self-healing to propose target mappings for genuinely-new columns and sheets above a confidence threshold, with human-in-loop fallback below it.",
  "Provide an evaluation harness to measure model accuracy and guard against regressions.",
].forEach((t) => push(BULLET(t)));
push(H2("18.3 Feature Roadmap"));
push(TBL(
  ["Capability", "V1 (now)", "V2 target"],
  [
    ["NL→SQL", "Hosted Claude", "Local LLM, RAG-grounded"],
    ["Schema drift", "Detect + heal known patterns", "Autonomous mapping of unknown patterns"],
    ["Column matching", "Name + data signature", "Semantic vector similarity"],
    ["Data egress", "Schema + question only", "None — fully in-house"],
    ["New-sheet onboarding", "Manual config addition", "Zero-touch, confidence-gated"],
    ["Glossary grounding", "Static prompt", "Retrieved per request (RAG)"],
  ],
  [2600, 3300, 3460],
));
push(H2("18.4 Architecture Evolution"));
push(PL("From monolith toward services.", "The Version 1 backend is an appropriately simple modular monolith. In Version 2 the ingestion-intelligence concerns (embedding, retrieval, local inference) are factored into their own service(s) so they can scale and be resourced (GPU/CPU) independently of the request-serving API."));
push(PL("Microservices migration.", "Candidate services include an Inference Service (local LLM), a Retrieval Service (vector search + glossary), and the existing Ingestion and API services. Boundaries follow the data they own; communication is via internal APIs."));
push(PL("Cloud / infrastructure adoption.", "The platform remains deployable on-premise for data sovereignty; where cloud is used, inference runs on private compute. The vector store begins as pgvector to minimise moving parts and graduates to a dedicated engine only when volume justifies it."));
push(PL("API expansion.", "New internal endpoints support embedding, retrieval and mapping-proposal review; the access layer (Section 9, Planned endpoints) is delivered to govern who can approve autonomous mappings."));
push(...IMG("img/v2_architecture.png", "Figure 4 — Proposed Version 2 architecture: a privately-hosted LLM with RAG and a vector database for fully-autonomous, zero-egress ingestion."));
push(H2("18.5 Impact Analysis"));
push(PL("Database impacts.", "Add an embeddings store (pgvector extension or external engine), a mappings/decisions table, and promote the drift baseline and quarantine to first-class tables. Existing analytical tables are unaffected."));
push(PL("Integration impacts.", "Replace the Anthropic client with a local-inference client behind the same internal interface, minimising blast radius. The chatbot orchestration contract is preserved."));
push(PL("Security impacts.", "Eliminating external egress strengthens the data-sovereignty posture; new controls are needed around model hosting, prompt/retrieval logging, and who may approve autonomous mappings (segregation of duties)."));
push(H2("18.6 Backward Compatibility Plan"));
push(P("The Version 2 changes are additive at the data and API layers. The dashboard and chatbot contracts are unchanged, so existing users and integrations continue to function. The hosted-to-local model swap sits behind the existing NL→SQL interface; named queries are unaffected. Self-healing behaviour from Version 1 is preserved and extended, not replaced."));
push(H2("18.7 Data Migration Strategy"));
push(P("No destructive migration is required. New structures (embeddings, mappings, promoted baseline/quarantine tables) are created alongside existing ones and back-filled by a one-off embedding job over the current schema and glossary. Historical ingestion-mapping decisions are imported to seed the vector store, improving early autonomous accuracy."));
push(H2("18.8 Rollback Strategy"));
push(P("Because the local-inference client implements the same interface as the hosted client, Version 2 can fall back to the hosted model (or to named queries only) by configuration if the local model underperforms. New tables are additive and can be ignored on rollback. Autonomous mapping can be disabled by a feature flag, reverting to Version 1 self-healing behaviour without redeployment."));
push(H2("18.9 Release Readiness Checklist"));
[
  "All planned test cases executed; no open critical/high defects.",
  "Local model meets the accuracy threshold on the evaluation harness.",
  "RAG retrieval quality validated on the question and mapping sets.",
  "Autonomous-mapping confidence threshold agreed and configured.",
  "Security review of model hosting, logging and approval segregation passed.",
  "Backward-compatibility verified against the V1 dashboard and chatbot.",
  "Rollback (local→hosted, autonomous off) rehearsed.",
  "Run-book, monitoring and alerting updated for the new services.",
  "Stakeholder sign-off recorded.",
].forEach((t) => push(new Paragraph({ numbering: { reference: "checks", level: 0 }, spacing: { after: 50 }, children: [new TextRun(t)] })));
push(PB());

// =====================================================================
// SECTION 19 — AGILE FRAMEWORK
// =====================================================================
push(H1("19. Agile Execution Framework for Version 2"));
push(P("Version 2 is delivered with Scrum on two-week sprints. The framework below defines the backlog, the ceremonies and the quality gates that govern each increment."));
push(H2("19.1 Product Backlog (excerpt)"));
push(TBL(
  ["ID", "Epic / Story", "Priority", "Estimate"],
  [
    ["E1", "Local LLM inference service for NL→SQL", "Must", "L"],
    ["E2", "Vector store of schema + glossary (pgvector)", "Must", "M"],
    ["E3", "RAG retrieval for query grounding", "Must", "M"],
    ["E4", "Autonomous column-mapping proposals", "Must", "L"],
    ["E5", "Human-in-loop mapping review UI", "Should", "M"],
    ["E6", "Evaluation harness + accuracy dashboards", "Must", "M"],
    ["E7", "Access layer (auth/RBAC/audit)", "Must", "M"],
    ["E8", "Quarantine surfacing + notifications", "Should", "S"],
  ],
  [700, 5300, 1700, 1660],
));
push(H2("19.2 Sprint Planning Framework"));
push(P("Each sprint begins with planning, where the team pulls the highest-priority ready items the team can commit to, decomposes them into tasks, and agrees a sprint goal. Capacity is set from historical velocity and known availability. Only items meeting the Definition of Ready are eligible."));
push(H2("19.3 Sample Sprint Plan"));
push(TBL(
  ["Sprint", "Goal", "Committed items"],
  [
    ["S1", "Stand up local inference behind the NL→SQL interface", "E1 (spike+build), E6 (harness skeleton)"],
    ["S2", "Ground queries with retrieval", "E2 (embeddings), E3 (retrieval), E6 (metrics)"],
    ["S3", "Propose mappings for new columns", "E4 (proposals), E5 (review UI MVP)"],
    ["S4", "Govern and harden", "E7 (auth/RBAC), E8 (quarantine surfacing)"],
  ],
  [900, 3700, 4760],
));
push(H2("19.4 Sprint Review & Retrospective"));
push(P("Each sprint ends with a review, where the increment is demonstrated to stakeholders against the sprint goal and feedback is captured into the backlog, and a retrospective, where the team inspects its process and commits to one or two concrete improvements for the next sprint."));
push(H2("19.5 Definition of Ready"));
[
  "The story has clear business value and acceptance criteria.",
  "Dependencies are known and unblocked.",
  "It is estimated and small enough to complete in a sprint.",
  "Test approach and data are identified.",
].forEach((t) => push(BULLET(t)));
push(H2("19.6 Definition of Done"));
[
  "Code reviewed, merged, and CI green (lint, types, tests).",
  "Unit and integration tests written and passing; coverage maintained.",
  "Security checks pass (no secrets, guarded SQL, least privilege).",
  "Documentation and run-book updated.",
  "Acceptance criteria demonstrated and accepted by the Product Owner.",
].forEach((t) => push(BULLET(t)));
push(PB());

// =====================================================================
// SECTION 20 — APPENDICES
// =====================================================================
push(H1("20. Appendices"));
push(H2("Appendix A — Glossary"));
push(TBL(["Term", "Meaning"], [
  ["Self-healing ETL", "An ingestion pipeline that detects structural change in its input and adapts automatically, escalating only ambiguity."],
  ["Schema drift", "Any structural difference between an uploaded file and its remembered baseline."],
  ["Schema registry", "The store of the known-good baseline shape of each sheet."],
  ["RAG", "Retrieval-Augmented Generation — grounding a model with retrieved, relevant context."],
  ["Vector database", "A store of embeddings enabling semantic similarity search."],
  ["Materialised view", "A pre-computed, stored query result refreshed after each load for fast reads."],
  ["Named query", "A pre-registered, parameter-bound SQL template powering a standard panel."],
  ["Quarantine", "An open record of an unresolved breaking change awaiting human review."],
], [2200, 7160]));
push(H2("Appendix B — Acronyms"));
push(TBL(["Acronym", "Expansion"], [
  ["GSAP", "Greenergy Sales Analytics Platform"],
  ["ETL", "Extract, Transform, Load"],
  ["LLM", "Large Language Model"],
  ["RAG", "Retrieval-Augmented Generation"],
  ["NL→SQL", "Natural Language to SQL"],
  ["MV", "Materialised View"],
  ["RBAC", "Role-Based Access Control"],
  ["OMC", "Oil Marketing Company (BPCL/HPCL/IOCL)"],
  ["MTD / YTD", "Month-to-Date / Year-to-Date"],
  ["RTM", "Requirements Traceability Matrix"],
  ["WBS", "Work Breakdown Structure"],
  ["UAT", "User Acceptance Testing"],
  ["CAB", "Change Advisory Board"],
  ["RPO / RTO", "Recovery Point / Time Objective"],
], [2200, 7160]));
push(H2("Appendix C — Templates"));
push(P("The document includes the following reusable templates, available to the project team: the Stakeholder Register (Section 1.6), the Risk Register (Section 5), the Issue Log (Section 6), the Test Case format (Section 11.4), the Release Notes structure (Section 16), and the forms below."));
push(H2("Appendix D — Sample Meeting Minutes"));
push(TBL(["Field", "Entry"], [
  ["Meeting", "GSAP Steering Committee — Monthly Review"],
  ["Date / Time", "16 Jun 2026, 10:00–10:45"],
  ["Attendees", "Sponsor, Product Owner, PM, Lead Architect, InfoSec"],
  ["Agenda", "Status, risks, V1 readiness, V2 PoC initiation"],
  ["Decisions", "Approve V1.0 go-live for week 16; fund V2 proof-of-concept."],
  ["Actions", "PM to finalise release checklist; Architect to scope local-LLM PoC."],
  ["Next meeting", "14 Jul 2026"],
], [2000, 7360]));
push(H2("Appendix E — Sample Change Request Form"));
push(TBL(["Field", "Entry"], [
  ["CR ID", "CR-0007"],
  ["Title", "Add CSV export to dashboard panels"],
  ["Requested by", "Head of Sales Analytics"],
  ["Description", "Allow users to export any panel to CSV for circulation."],
  ["Impact", "Backend export endpoint; minor UI; no schema change."],
  ["Priority", "Medium"],
  ["Decision", "Approved for Version 1.5"],
  ["Approver / Date", "Product Owner / 16 Jun 2026"],
], [2000, 7360]));
push(H2("Appendix F — Sample Risk Assessment Form"));
push(TBL(["Field", "Entry"], [
  ["Risk ID", "R-02"],
  ["Description", "A rename is auto-healed to the wrong field."],
  ["Probability / Impact", "Medium / High"],
  ["Inherent score", "High"],
  ["Mitigation", "Confidence threshold + data-signature match; reversible overlay; audit review."],
  ["Residual score", "Low–Medium"],
  ["Owner", "Lead Architect"],
  ["Review date", "Weekly risk review"],
], [2200, 7160]));
push(H2("Appendix G — Sample UAT Sign-Off Form"));
push(TBL(["Field", "Entry"], [
  ["Release", "GSAP Version 1.0"],
  ["Scope tested", "Standard panels, timeline, refresh, chatbot question set, drift scenarios."],
  ["Result", "Pass — acceptance criteria met."],
  ["Outstanding items", "Export and quarantine surfacing deferred to V1.1–1.5 (agreed)."],
  ["Accepted by", "Head of Sales Analytics (Product Owner)"],
  ["Signature / Date", "________________________  /  18 Jun 2026"],
], [2200, 7160]));
push(new Paragraph({ spacing: { before: 300 }, alignment: AlignmentType.CENTER, children: [new TextRun({ text: "— End of Document —", italics: true, color: "777777" })] }));

// =====================================================================
// DOCUMENT ASSEMBLY
// =====================================================================
const doc = new Document({
  creator: "Greenergy Technologies — Platform Engineering",
  title: "GSAP Software Project Documentation Package v1.0",
  description: "Version 1.0 to Version 2.1 Execution Framework",
  styles: {
    default: { document: { run: { font: "Arial", size: 22 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 30, bold: true, color: "1F5C3D", font: "Arial" },
        paragraph: { spacing: { before: 280, after: 160 }, outlineLevel: 0, keepNext: true } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 25, bold: true, color: "2E6B4F", font: "Arial" },
        paragraph: { spacing: { before: 200, after: 100 }, outlineLevel: 1, keepNext: true } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 22, bold: true, color: "333333", font: "Arial" },
        paragraph: { spacing: { before: 140, after: 80 }, outlineLevel: 2, keepNext: true } },
    ],
  },
  numbering: {
    config: [
      { reference: "bullets", levels: [
        { level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 600, hanging: 280 } } } },
        { level: 1, format: LevelFormat.BULLET, text: "–", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 1080, hanging: 280 } } } },
      ] },
      { reference: "steps", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 600, hanging: 320 } } } }] },
      { reference: "checks", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 600, hanging: 320 } } } }] },
    ],
  },
  sections: [{
    properties: {
      page: { size: { width: 12240, height: 15840 }, margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 } },
      titlePage: true,
    },
    headers: {
      default: new Header({ children: [new Paragraph({
        border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: "1F5C3D", space: 2 } },
        children: [new TextRun({ text: "Greenergy Sales Analytics Platform — Software Project Documentation", size: 16, color: "667066" })],
      })] }),
      first: new Header({ children: [new Paragraph({ children: [new TextRun("")] })] }),
    },
    footers: {
      default: new Footer({ children: [new Paragraph({
        tabStops: [{ type: TabStopType.RIGHT, position: TabStopPosition.MAX }],
        border: { top: { style: BorderStyle.SINGLE, size: 4, color: "CCCCCC", space: 2 } },
        children: [
          new TextRun({ text: "\tPage ", size: 16, color: "888888" }),
          new TextRun({ children: [PageNumber.CURRENT], size: 16, color: "888888" }),
          new TextRun({ text: " of ", size: 16, color: "888888" }),
          new TextRun({ children: [PageNumber.TOTAL_PAGES], size: 16, color: "888888" }),
        ],
      })] }),
      first: new Footer({ children: [new Paragraph({ children: [new TextRun("")] })] }),
    },
    children: body,
  }],
});

Packer.toBuffer(doc).then((buf) => {
  const out = "docs/GSAP_Project_Documentation_v1.0.docx";
  fs.writeFileSync(out, buf);
  console.log("Wrote " + out + " (" + (buf.length / 1024).toFixed(0) + " KB)");
});
