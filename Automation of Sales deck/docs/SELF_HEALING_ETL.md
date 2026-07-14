# Self-Healing ETL — Presentation Guide

> A walkthrough you can present to others. Each `##` section is a slide; the
> bullet under it is the talking point. Verified results are from a live run
> against the real workbook (`claude book for etl.xlsx`).

---

## Slide 1 — The one-liner

**We taught the data pipeline to adapt to spreadsheet changes by itself —
detect what changed, fix what it safely can, and flag the rest — so a human no
longer has to babysit every edit to the Excel file.**

---

## Slide 2 — The problem

- Our ETL reads a human-maintained Excel workbook. Humans **rename columns,
  reorder them, add new ones, drop old ones, move headers around.**
- The old pipeline was already resilient to *reorders* and *known* renames (it
  matches columns by name + a hand-written alias list).
- But any **unanticipated** change meant someone had to open `etl_config.yaml`
  and add an alias or a column by hand before the load would work again.
- That manual step is the bottleneck we removed.

---

## Slide 3 — The idea: a self-healing loop

The pipeline keeps a **memory of what the workbook looked like last time** (a
"schema registry"). On every upload it:

1. **Profiles** the new file — where each header is, what columns exist, and a
   type + sample of each column's data.
2. **Diffs** that against the remembered baseline.
3. **Classifies** every difference as safe / additive / breaking.
4. **Acts** autonomously: heal what's safe, add what's additive, quarantine what
   isn't — then **remember the fix** so it never asks twice.

> Visual: the "detect → adapt → load → learn" loop diagram.

---

## Slide 4 — How a change is classified

| Change in the Excel | Class | What happens |
|---------------------|-------|--------------|
| Column reordered | Safe | Ignored — we match by name, not position |
| Header row moved | Safe | Keyword detection follows it automatically |
| Column renamed | Safe* | Learned as an alias (*if we're confident) |
| New column appears | Additive | Nullable `ALTER TABLE ADD COLUMN`, mapping flagged |
| New sheet appears | Additive | Propose a target table |
| Required column vanished | Breaking | Quarantine + alert — we never invent data |
| Type becomes incompatible | Breaking | Quarantine + alert |

---

## Slide 5 — The clever part: renames caught by **data**, not just name

- Naming-based matching breaks when someone renames a column to something that
  looks nothing like the original.
- We also compare the **data underneath** the column (its "value signature").
- **Proof from the live run:** `Customer/Vendor Name` → `Party Name` was
  correctly identified as a rename at **100% data match but only 40% name
  match.** Name-only matching would have missed it entirely.
- This is the single capability that makes the pipeline meaningfully smarter
  than the old alias list.

---

## Slide 6 — Safety: why "fully autonomous" is still safe

The policy is autonomous, but bounded by four hard rules:

1. **Never drop data silently** — anything uncertain goes to a quarantine log,
   not the bin.
2. **Additive-only schema changes** — it can `ADD COLUMN` (nullable), never drop
   or retype an existing one.
3. **Confidence threshold** — a rename is only auto-applied above 75% confidence;
   below that it's proposed, not applied.
4. **Everything is reversible & logged** — learned aliases live in an overlay
   file (the hand-written config is never overwritten); migrations and the
   quarantine log are append-only audit trails.

Net: the worst case is "a sheet waits for a human," never "data silently
corrupted."

---

## Slide 7 — Live proof (what actually ran)

We captured a baseline of the real workbook, then uploaded a copy edited the way
a human would (2 renames, a column swap, a new column, a deleted column). With
**zero human input** the system:

| Outcome | Count | Detail |
|---------|-------|--------|
| ✅ Renames learned | 2 | `Posting Date`→`Invoice Date`, `Customer/Vendor Name`→`Party Name` |
| ✅ Reorder absorbed | 1 | State/City swap — no action needed |
| ⬆ Columns auto-added | 1 | `ALTER TABLE sales_invoices ADD COLUMN "rebate_scheme_code"` |
| ⛔ Quarantined | 1 | `Billing Address` removed — logged OPEN for review |
| 🟰 Untouched sheets | 4 | correctly reported **no drift** (no false alarms) |

**Then it re-checked the same file and found 0 remaining drift** — the change
was fully absorbed; the next identical upload flows straight through.

---

## Slide 8 — The architecture (where the code lives)

All new, in `etl/`, bolted onto the existing pipeline (reuses `sheet_detector`):

| Module | Role |
|--------|------|
| `drift_profiler.py` | Fingerprints a sheet (header, columns, type + value samples) |
| `schema_registry.py` | Remembers the known-good baseline (JSON now → DB table later) |
| `drift_detector.py` | Diffs, classifies, and assigns the autonomous decision |
| `drift_healer.py` | Applies decisions: learn aliases, emit migrations, quarantine |
| `drift_demo.py` | The runnable proof (detect → heal → verify) |

Run it: `cd etl && ../backend/.venv/bin/python drift_demo.py`

---

## Slide 9 — Roadmap (build phases)

- **Phase 1 — Detection** ✅ *done.* Profile + registry + drift classification.
- **Phase 2 — Healing** ✅ *done.* Learn aliases, emit `ADD COLUMN` migrations,
  quarantine log.
- **Phase 3 — Live integration** *(next).* Call it inside
  `etl_engine._process_sheet` on every upload; move the registry from a JSON file
  to a Postgres `etl_schema_registry` table; merge the learned-alias overlay at
  config load.
- **Phase 4 — LLM-assisted mapping** *(next).* For genuinely new columns, reuse
  the existing Claude setup (`backend/chatbot/nl_to_sql.py`) to suggest the right
  target field above a confidence threshold — otherwise quarantine.
- **Phase 5 — Operator view.** A small screen to review the quarantine queue and
  approve/learn with one click.

---

## Slide 10 — The takeaway

- The hard part — **knowing what changed and whether it's safe to act** — is
  built and proven on real data.
- The pipeline now **adapts, loads, and remembers** on its own, while keeping a
  human in the loop only for the genuinely ambiguous cases.
- It gets **smarter every run**: each approved fix becomes permanent knowledge.

---

### Appendix — FAQ talking points

- **"What if it heals something wrong?"** Heals are additive and reversible, and
  every action is logged; a wrong alias is one line to remove in the overlay.
- **"What about a brand-new column it can't understand?"** It's added as a
  nullable column so the load never fails, and its business meaning is flagged
  for a human (Phase 4 will have Claude propose a mapping).
- **"Does it touch our existing config?"** No — learned aliases go to a separate
  overlay file; the hand-written `etl_config.yaml` is never rewritten.
- **"What happens to the good sheets when one sheet breaks?"** They load
  normally — each sheet is handled independently; only the affected one waits.
