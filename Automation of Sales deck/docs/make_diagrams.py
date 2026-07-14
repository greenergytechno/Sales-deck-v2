"""Renders proposal diagrams (PNG) for the GSAP documentation package.
Run inside a venv with Pillow installed:  python docs/make_diagrams.py
Outputs to docs/img/."""
import os
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "img")
os.makedirs(OUT, exist_ok=True)

S = 2  # supersample factor for crisp downscaled embedding

# palette
INK = (34, 34, 34)
SUB = (90, 96, 92)
GREEN = (31, 92, 61)
GREEN2 = (46, 107, 79)
GBAND = (224, 240, 231)
GBAND2 = (208, 228, 217)
BLUE = (24, 95, 165)
BBAND = (224, 238, 250)
AMBER = (160, 95, 15)
ABAND = (250, 238, 214)
RED = (150, 54, 43)
RBAND = (250, 232, 230)
GREY = (240, 241, 238)
LINE = (150, 162, 154)
WHITE = (255, 255, 255)

def _font(size, bold=False):
    cands = (["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
              "/Library/Fonts/Arial Bold.ttf", "/System/Library/Fonts/HelveticaNeue.ttc"]
             if bold else
             ["/System/Library/Fonts/Supplemental/Arial.ttf",
              "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/HelveticaNeue.ttc"])
    for c in cands:
        if os.path.exists(c):
            try: return ImageFont.truetype(c, size * S)
            except Exception: pass
    return ImageFont.load_default()

F_TITLE = _font(34, True)
F_H = _font(20, True)
F_B = _font(15)
F_BB = _font(15, True)
F_S = _font(13)
F_LEG = _font(13)

def canvas(w, h, bg=WHITE):
    img = Image.new("RGB", (w * S, h * S), bg)
    return img, ImageDraw.Draw(img)

def tw(d, t, f):
    b = d.textbbox((0, 0), t, font=f); return b[2] - b[0], b[3] - b[1]

def ctext(d, cx, y, t, f, fill=INK):
    w, h = tw(d, t, f); d.text((cx - w / 2, y), t, font=f, fill=fill)

def ltext(d, x, y, t, f, fill=INK):
    d.text((x, y), t, font=f, fill=fill)

def box(d, x, y, w, h, fill, border, title=None, tcol=None, lines=None, lcol=INK, r=14):
    d.rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S], radius=r * S,
                        fill=fill, outline=border, width=2 * S)
    cy = y + 14
    if title:
        ctext(d, (x + w / 2) * S, cy * S, title, F_H, tcol or border); cy += 30
    if lines:
        for ln in lines:
            ctext(d, (x + w / 2) * S, cy * S, ln, F_S, lcol); cy += 19

def arrow(d, x1, y1, x2, y2, col=LINE, wd=3, head=9):
    d.line([x1 * S, y1 * S, x2 * S, y2 * S], fill=col, width=wd * S)
    import math
    ang = math.atan2(y2 - y1, x2 - x1)
    for s in (2.6, -2.6):
        hx = x2 - head * math.cos(ang + s * 0.0 + 0)
    # arrowhead polygon
    a = math.atan2((y2 - y1), (x2 - x1))
    p1 = (x2 * S, y2 * S)
    p2 = ((x2 - head * math.cos(a - 0.5)) * S, (y2 - head * math.sin(a - 0.5)) * S)
    p3 = ((x2 - head * math.cos(a + 0.5)) * S, (y2 - head * math.sin(a + 0.5)) * S)
    d.polygon([p1, p2, p3], fill=col)

def save(img, name):
    w, h = img.size
    img = img.resize((w // S, h // S), Image.LANCZOS)
    p = os.path.join(OUT, name); img.save(p, "PNG")
    print(f"  {name}  {img.size[0]}x{img.size[1]}")

# =====================================================================
# 1. WHOLE PROPOSED ARCHITECTURE
# =====================================================================
def arch():
    W, H = 1640, 720
    img, d = canvas(W, H)
    ctext(d, W // 2 * S / S * S, 26 * S, "Proposed Solution Architecture — Greenergy Sales Analytics Platform", F_TITLE, GREEN)
    ctext(d, W / 2 * S, 70 * S, "Excel workbook  →  Self-Healing ETL  →  PostgreSQL warehouse  →  FastAPI service  →  Dashboard & Chatbot", F_S, SUB)

    y, h = 120, 250
    xs = [30, 350, 670, 990, 1310]
    w = 300
    box(d, xs[0], y, w, h, GBAND, GREEN2, "1 · Source", GREEN,
        ["Excel workbook (.xlsx)", "6 worksheets", "Human-maintained", "Dropped to a", "watched folder"])
    box(d, xs[1], y, w, h, GBAND2, GREEN2, "2 · Self-Healing ETL", GREEN,
        ["Detect schema drift", "Learn renamed cols", "Add new columns", "Quarantine breaks", "Transform · upsert"])
    box(d, xs[2], y, w, h, BBAND, BLUE, "3 · PostgreSQL", BLUE,
        ["Partitioned facts", "Dimensions", "Materialised views", "Run-audit log", "Read-only role"])
    box(d, xs[3], y, w, h, GBAND, GREEN2, "4 · FastAPI Service", GREEN,
        ["Dashboard panels", "Named queries", "NL→SQL chatbot", "SQL safety guard", "Health & admin"])
    box(d, xs[4], y, w, h, GBAND2, GREEN2, "5 · Presentation", GREEN,
        ["Web dashboard", "KPI cards", "Timeline compare", "Chatbot widget", "Charts (Chart.js)"])
    for i in range(4):
        arrow(d, xs[i] + w, y + h / 2, xs[i + 1], y + h / 2, GREEN2, 4, 12)

    # feedback loop (refresh / re-ingest)
    fy = y + h + 70
    d.line([(xs[4] + w / 2) * S, (y + h) * S, (xs[4] + w / 2) * S, fy * S], fill=AMBER, width=3 * S)
    d.line([(xs[1] + w / 2) * S, fy * S, (xs[4] + w / 2) * S, fy * S], fill=AMBER, width=3 * S)
    arrow(d, xs[1] + w / 2, fy, xs[1] + w / 2, y + h, AMBER, 3, 11)
    ctext(d, W / 2 * S, (fy + 8) * S, "Refresh / new file drop  →  re-ingest  →  views refresh  →  panels reload", F_BB, AMBER)

    # side note: AI egress
    ctext(d, W / 2 * S, (fy + 48) * S, "Only schema metadata + the user question are sent to the language model — never row data (V2 removes external calls entirely).", F_S, SUB)
    save(img, "arch_overview.png")

# =====================================================================
# 2. PIPELINE STAGES (ETL internal)
# =====================================================================
def pipeline():
    W, H = 1640, 560
    img, d = canvas(W, H)
    ctext(d, W / 2 * S, 26 * S, "Proposed ETL Pipeline — Stage by Stage", F_TITLE, GREEN)

    y, h, w = 110, 120, 196
    gap = 24
    stages = [
        ("Extract", ["Open workbook", "detect sheet", "& header row"]),
        ("Detect Drift", ["Profile sheet vs", "remembered", "baseline"]),
        ("Self-Heal", ["Learn / add /", "quarantine", "(see below)"]),
        ("Transform", ["Map by name,", "derive FY,", "split header/line"]),
        ("Load (Upsert)", ["De-dup on keys;", "snapshot for", "receivables"]),
        ("Post-Load", ["Refresh views,", "audit the run,", "alert on fail"]),
    ]
    x = 30
    xs = []
    for i, (t, ls) in enumerate(stages):
        xs.append(x)
        fill = ABAND if t == "Self-Heal" else GBAND
        bcol = AMBER if t == "Self-Heal" else GREEN2
        box(d, x, y, w, h, fill, bcol, t, bcol, ls)
        if i < len(stages) - 1:
            arrow(d, x + w, y + h / 2, x + w + gap, y + h / 2, GREEN2, 4, 11)
        x += w + gap

    # self-heal branch detail
    by = y + h + 70
    sx = xs[2]
    d.line([(sx + w / 2) * S, (y + h) * S, (sx + w / 2) * S, by * S], fill=AMBER, width=3 * S)
    bw, bh = 300, 96
    bx = [60, 470, 880, 1290]
    branches = [
        (GBAND2, GREEN2, "Renamed (safe)", ["Learn as alias →", "resolves same run"]),
        (ABAND, AMBER, "New column (additive)", ["Nullable ADD COLUMN", "migration emitted"]),
        (RBAND, RED, "Removed / type clash", ["Quarantine + alert;", "good sheets still load"]),
        (GBAND, GREEN2, "Reordered / moved", ["Absorbed — matched", "by name, not position"]),
    ]
    # connector bar
    d.line([(bx[0] + bw / 2) * S, by * S, (bx[3] + bw / 2) * S, by * S], fill=AMBER, width=3 * S)
    for (fill, bcol, t, ls), x0 in zip(branches, bx):
        d.line([(x0 + bw / 2) * S, by * S, (x0 + bw / 2) * S, (by + 18) * S], fill=AMBER, width=3 * S)
        box(d, x0, by + 18, bw, bh, fill, bcol, None, None, None)
        ctext(d, (x0 + bw / 2) * S, (by + 30) * S, t, F_BB, bcol)
        ctext(d, (x0 + bw / 2) * S, (by + 52) * S, ls[0], F_S, INK)
        ctext(d, (x0 + bw / 2) * S, (by + 71) * S, ls[1], F_S, INK)
    save(img, "pipeline_stages.png")

# =====================================================================
# 3. SELF-HEALING LOOP (detect -> heal -> verify)
# =====================================================================
def healing():
    W, H = 1640, 470
    img, d = canvas(W, H)
    ctext(d, W / 2 * S, 26 * S, "Proposed Self-Healing Loop — Detect · Decide · Heal · Verify · Remember", F_TITLE, GREEN)

    y, h, w = 110, 150, 360
    xs = [40, 640, 1240]
    box(d, xs[0], y, w, h, GBAND, GREEN2, "1 · Detect", GREEN,
        ["Profile each uploaded sheet", "Diff against the baseline", "Rename caught by DATA", "signature, not just name"])
    box(d, xs[1], y, w, h, ABAND, AMBER, "2 · Decide & Heal", AMBER,
        ["Safe → learn alias", "Additive → add column", "Breaking → quarantine", "(nothing dropped silently)"])
    box(d, xs[2], y, w, h, GBAND2, GREEN2, "3 · Verify & Remember", GREEN,
        ["Re-check: 0 residual drift", "Accept new shape as", "baseline; learned alias", "applied in the same run"])
    arrow(d, xs[0] + w, y + h / 2, xs[1], y + h / 2, GREEN2, 4, 12)
    arrow(d, xs[1] + w, y + h / 2, xs[2], y + h / 2, GREEN2, 4, 12)

    # remember loop back
    ly = y + h + 55
    d.line([(xs[2] + w / 2) * S, (y + h) * S, (xs[2] + w / 2) * S, ly * S], fill=GREEN2, width=3 * S)
    d.line([(xs[0] + w / 2) * S, ly * S, (xs[2] + w / 2) * S, ly * S], fill=GREEN2, width=3 * S)
    arrow(d, xs[0] + w / 2, ly, xs[0] + w / 2, y + h, GREEN2, 3, 11)
    ctext(d, W / 2 * S, (ly + 8) * S, "Learned knowledge persists — the next upload of the same shape flows straight through (gets smarter every run)", F_BB, GREEN2)
    save(img, "self_healing_loop.png")

# =====================================================================
# 4. VERSION 2 ARCHITECTURE (local LLM + RAG + vector DB)
# =====================================================================
def v2():
    W, H = 1640, 560
    img, d = canvas(W, H)
    ctext(d, W / 2 * S, 26 * S, "Proposed Version 2 — Fully-Autonomous, Private AI Ingestion", F_TITLE, GREEN)
    ctext(d, W / 2 * S, 70 * S, "All inference stays inside Greenergy infrastructure — no external data egress", F_S, SUB)

    # left: workbook + ingestion
    box(d, 40, 130, 300, 150, GBAND, GREEN2, "Workbook", GREEN,
        ["New / unseen", "sheets & columns", "arrive over time"])
    box(d, 40, 320, 300, 150, GBAND2, GREEN2, "Self-Healing ETL", GREEN,
        ["V1 capabilities +", "autonomous mapping", "of unknown structures"])

    # center: intelligence
    box(d, 470, 130, 360, 150, ABAND, AMBER, "Local LLM (self-hosted)", AMBER,
        ["NL→SQL + mapping", "reasoning, on private", "compute (no egress)"])
    box(d, 470, 320, 360, 150, ABAND, AMBER, "RAG Retrieval", AMBER,
        ["Grounds the model in", "schema + business", "glossary per request"])

    # right: stores
    box(d, 960, 130, 320, 150, BBAND, BLUE, "Vector DB (pgvector)", BLUE,
        ["Embeddings of schema,", "glossary & past", "mappings — semantic", "column matching"])
    box(d, 960, 320, 320, 150, BBAND, BLUE, "PostgreSQL warehouse", BLUE,
        ["Facts, dimensions,", "views — unchanged", "from Version 1"])

    # outcome
    box(d, 1320, 225, 280, 150, GBAND, GREEN2, "Outcome", GREEN,
        ["Zero-touch onboarding,", "confidence-gated,", "human-in-loop only", "for ambiguity"])

    arrow(d, 340, 205, 470, 205, GREEN2, 4, 12)
    arrow(d, 340, 395, 470, 395, GREEN2, 4, 12)
    arrow(d, 830, 205, 960, 205, AMBER, 4, 12)
    arrow(d, 830, 395, 960, 395, AMBER, 4, 12)
    arrow(d, 1280, 300, 1320, 300, BLUE, 4, 12)
    save(img, "v2_architecture.png")

# =====================================================================
# 5. UI/UX PRIMARY FLOW
# =====================================================================
def ux_flow():
    W, H = 1640, 470
    img, d = canvas(W, H)
    ctext(d, W / 2 * S, 26 * S, "Proposed Primary User Flow — Dashboard & Chatbot", F_TITLE, GREEN)

    y, h, w = 110, 150, 290
    gap = 26
    steps = [
        ("Open dashboard", ["Auto-selects the", "latest fiscal year", "that has data"]),
        ("Review panels", ["MTD/YTD, product", "mix, top customers,", "OMC & receivables"]),
        ("Drill & compare", ["Hover a KPI for", "detail; switch FY", "& daily/weekly/monthly"]),
        ("Ask in English", ["Open chat bubble,", "type a question —", "no SQL needed"]),
        ("Answer + chart", ["Reply with chart", "and the SQL used", "(read-only, guarded)"]),
    ]
    x = 30
    xs = []
    for i, (t, ls) in enumerate(steps):
        xs.append(x)
        fill = GBAND2 if t == "Ask in English" or t == "Answer + chart" else GBAND
        box(d, x, y, w, h, fill, GREEN2, t, GREEN, ls)
        if i < len(steps) - 1:
            arrow(d, x + w, y + h / 2, x + w + gap, y + h / 2, GREEN2, 4, 12)
        x += w + gap

    fy = y + h + 60
    d.line([(xs[4] + w / 2) * S, (y + h) * S, (xs[4] + w / 2) * S, fy * S], fill=AMBER, width=3 * S)
    d.line([(xs[1] + w / 2) * S, fy * S, (xs[4] + w / 2) * S, fy * S], fill=AMBER, width=3 * S)
    arrow(d, xs[1] + w / 2, fy, xs[1] + w / 2, y + h, AMBER, 3, 11)
    ctext(d, W / 2 * S, (fy + 8) * S, "Refresh control re-ingests the latest workbook and reloads every panel", F_BB, AMBER)
    save(img, "ux_flow.png")

# =====================================================================
# 6. ENTITY-RELATIONSHIP DIAGRAM
# =====================================================================
def erd():
    W, H = 1640, 760
    img, d = canvas(W, H)
    ctext(d, W / 2 * S, 24 * S, "Proposed Backend Schema — Entity Relationships", F_TITLE, GREEN)
    ctext(d, W / 2 * S, 66 * S, "Dimensions (left) · Facts (centre) · Operational / governance (right)", F_S, SUB)

    def ent(x, y, w, h, title, lines, band, bcol):
        d.rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S], radius=10 * S, fill=WHITE, outline=bcol, width=2 * S)
        d.rectangle([x * S, y * S, (x + w) * S, (y + 28) * S], fill=band)
        d.rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S], radius=10 * S, outline=bcol, width=2 * S)
        ctext(d, (x + w / 2) * S, (y + 6) * S, title, F_BB, bcol)
        yy = y + 36
        for ln in lines:
            ltext(d, (x + 12) * S, yy * S, ln, F_S, INK); yy += 19

    # dimensions (left)
    lc, lw = 40, 270
    ent(lc, 100, lw, 96, "customers", ["customer_code (PK)", "customer_name, gstin", "state, is_omc"], BBAND, BLUE)
    ent(lc, 300, lw, 80, "fiscal_years", ["fiscal_year (PK)", "start_date, end_date"], BBAND, BLUE)
    ent(lc, 470, lw, 80, "products", ["item_code (PK)", "item_group_name (FK)"], BBAND, BLUE)
    ent(lc, 620, lw, 80, "item_groups", ["item_group_name (PK)", "sort_order"], BBAND, BLUE)

    # facts (centre)
    cc, cw = 560, 300
    ent(cc, 100, cw, 110, "sales_invoices", ["id (PK), invoice_number", "customer_code (FK)", "posting_date, fiscal_year", "partitioned by fiscal_year"], GBAND2, GREEN2)
    ent(cc, 280, cw, 96, "sales_invoice_lines", ["invoice_id (FK)", "item_code (FK)", "qty, line_value"], GBAND2, GREEN2)
    ent(cc, 440, cw, 90, "omc_sales", ["invoice_number (PK)", "omc, ageing_bucket"], GBAND2, GREEN2)
    ent(cc, 590, cw, 96, "receivables_aging", ["snapshot_date (append)", "customer_name", "balance_due"], GBAND2, GREEN2)

    # operational (right)
    rc, rw = 1130, 270
    ent(rc, 100, rw, 90, "etl_runs", ["run_id (PK)", "status, rows_read"], ABAND, AMBER)
    ent(rc, 250, rw, 96, "etl_schema_registry", ["sheet_id (PK)", "baseline profile (JSON)"], ABAND, AMBER)
    ent(rc, 410, rw, 96, "quarantine_log", ["sheet_id, kind", "detail, status=OPEN"], ABAND, AMBER)

    def link(x1, y1, x2, y2, col=LINE):
        midx = (x1 + x2) / 2
        d.line([x1 * S, y1 * S, midx * S, y1 * S], fill=col, width=2 * S)
        d.line([midx * S, y1 * S, midx * S, y2 * S], fill=col, width=2 * S)
        d.line([midx * S, y2 * S, x2 * S, y2 * S], fill=col, width=2 * S)
        ltext(d, (x1 + 6) * S, (y1 - 18) * S, "1", F_LEG, col)
        ltext(d, (x2 - 16) * S, (y2 - 18) * S, "*", F_LEG, col)

    link(lc + lw, 148, cc, 150)             # customers -> invoices
    link(lc + lw, 168, cc, 488)             # customers -> omc_sales
    link(lc + lw, 188, cc, 636)             # customers -> receivables
    link(lc + lw, 330, cc, 190, BLUE)       # fiscal_years -> invoices
    link(lc + lw, 500, cc, 320)             # products -> invoice_lines
    # invoices -> lines (vertical within centre)
    d.line([(cc + 40) * S, 210 * S, (cc + 40) * S, 280 * S], fill=LINE, width=2 * S)
    ltext(d, (cc + 46) * S, 232 * S, "1", F_LEG, LINE); ltext(d, (cc + 46) * S, 262 * S, "*", F_LEG, LINE)
    # item_groups -> products (vertical within left)
    d.line([(lc + lw - 40) * S, 620 * S, (lc + lw - 40) * S, 550 * S], fill=LINE, width=2 * S)

    ctext(d, W / 2 * S, 720 * S, "Operational tables (right) have no foreign keys — they are the audit, drift-baseline and quarantine stores for self-healing.", F_S, SUB)
    save(img, "erd.png")

if __name__ == "__main__":
    print("Rendering diagrams to", OUT)
    arch(); pipeline(); healing(); v2(); ux_flow(); erd()
    print("Done.")
