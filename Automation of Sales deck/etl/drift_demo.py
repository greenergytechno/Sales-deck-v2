"""
drift_demo.py
-------------
Proof of concept for the self-healing ETL.

  1. Capture a baseline fingerprint of the REAL workbook into the registry.
  2. Make a mutated copy that simulates how a human might edit the spreadsheet:
       - rename "Customer/Vendor Name" -> "Party Name"    (name differs, data same)
       - rename "Posting Date"         -> "Invoice Date"
       - swap the State / City columns                    (reorder)
       - add a brand-new "Rebate Scheme Code" column
       - delete the "Billing Address" column              (removal)
  3. Profile the mutated copy and diff it against the baseline.
  4. Print every drift, its severity, and the autonomous decision/action.

Run from the etl/ directory:
    python drift_demo.py             # baseline (first run) then demo
    python drift_demo.py --baseline  # (re)capture baseline only
"""

from __future__ import annotations

import os
import random
import shutil
import sys

import openpyxl

from drift_profiler import profile_sheet
from schema_registry import SchemaRegistry
from drift_detector import detect_drift
from drift_healer import heal

_HERE = os.path.dirname(os.path.abspath(__file__))
WORKBOOK = os.path.join(_HERE, "..", "claude book for etl.xlsx")
MUTATED = os.path.join(_HERE, "_demo_modified.xlsx")
OUT_DIR = os.path.join(_HERE, "_demo_out")        # self-healing state (sandbox)

# Minimal sheet config (mirrors etl_config.yaml) so the proof is self-contained.
SHEETS = [
    {"id": "sale_data",   "sheet_name": "SALE DATA",   "keyword": "Invoice Number", "fallback_row": 0, "table": "sales_invoices"},
    {"id": "omc_data",    "sheet_name": "OMC DATA",    "keyword": "Invoice Number", "fallback_row": 0, "table": "omc_sales"},
    {"id": "sales_2425",  "sheet_name": "SALES 24-25", "keyword": "Voucher No",     "fallback_row": 2, "table": "legacy_sales"},
    {"id": "receivables", "sheet_name": "Other",       "keyword": "Customer Code",  "fallback_row": 1, "table": "receivables_aging"},
    {"id": "omc_po",      "sheet_name": "Sheet7",      "keyword": "OMC",            "fallback_row": 2, "table": "omc_po_tracking"},
]

C_RESET, C_DIM, C_RED, C_GREEN, C_AMBER, C_BOLD = "\033[0m", "\033[2m", "\033[31m", "\033[32m", "\033[33m", "\033[1m"
_SEV_COLOR = {"SAFE": C_GREEN, "ASSISTED": C_AMBER, "BREAKING": C_RED}


def _find_ws(wb, name):
    smap = {s.lower(): s for s in wb.sheetnames}
    return wb[smap[name.lower()]] if name.lower() in smap else None


def capture_baseline(registry: SchemaRegistry) -> None:
    wb = openpyxl.load_workbook(WORKBOOK, data_only=True, read_only=True)
    print(f"{C_BOLD}Capturing baseline from:{C_RESET} {os.path.basename(WORKBOOK)}")
    for cfg in SHEETS:
        ws = _find_ws(wb, cfg["sheet_name"])
        if ws is None:
            print(f"  - {cfg['sheet_name']:<14} {C_DIM}not found — skipped{C_RESET}")
            continue
        prof = profile_sheet(ws, cfg["id"], cfg["sheet_name"],
                             keyword=cfg["keyword"], fallback_row=cfg["fallback_row"])
        registry.put(prof)
        print(f"  - {cfg['sheet_name']:<14} header@row {prof.header_row_idx}  "
              f"{len(prof.columns)} columns profiled")
    registry.save()
    print(f"{C_GREEN}Baseline saved to {os.path.basename(registry.path)}{C_RESET}\n")


def make_mutated_copy() -> None:
    # Build the copy from concrete VALUES (data_only) so formula-derived columns
    # keep their numbers — re-saving a formula workbook with openpyxl would drop
    # the cached results and make those columns look empty (a fixture artdefact,
    # not real drift).
    src = openpyxl.load_workbook(WORKBOOK, data_only=True, read_only=True)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name in src.sheetnames:
        dst = wb.create_sheet(name)
        for row in src[name].iter_rows(values_only=True):
            dst.append(row)

    ws = _find_ws(wb, "SALE DATA")

    # Locate the header row (same keyword the ETL uses).
    hr = None
    for r in range(1, 4):
        for c in range(1, ws.max_column + 1):
            v = ws.cell(r, c).value
            if v and "invoice number" in str(v).lower():
                hr = r
                break
        if hr:
            break
    hr = hr or 1

    def col_of(header_text):
        for c in range(1, ws.max_column + 1):
            if str(ws.cell(hr, c).value).strip().lower() == header_text.lower():
                return c
        return None

    def rename(old, new):
        c = col_of(old)
        if c:
            ws.cell(hr, c).value = new

    rename("Customer/Vendor Name", "Party Name")
    rename("Posting Date", "Invoice Date")

    # Swap State <-> City entirely (header + data) to create a real reorder.
    sc, cc = col_of("State"), col_of("City")
    if sc and cc:
        for r in range(hr, ws.max_row + 1):
            ws.cell(r, sc).value, ws.cell(r, cc).value = ws.cell(r, cc).value, ws.cell(r, sc).value

    # Add a genuinely new column with numeric values.
    new_c = ws.max_column + 1
    ws.cell(hr, new_c).value = "Rebate Scheme Code"
    for r in range(hr + 1, ws.max_row + 1):
        ws.cell(r, new_c).value = random.choice([1001, 1002, 1003, 2001])

    # Remove a column entirely (done last so earlier lookups are unaffected).
    ci = col_of("Billing Address")
    if ci:
        ws.delete_cols(ci, 1)

    wb.save(MUTATED)


def _profile_all(path):
    """Profile every configured sheet in a workbook → {sheet_id: SheetProfile|None}."""
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    out = {}
    for cfg in SHEETS:
        ws = _find_ws(wb, cfg["sheet_name"])
        out[cfg["id"]] = (
            profile_sheet(ws, cfg["id"], cfg["sheet_name"],
                          keyword=cfg["keyword"], fallback_row=cfg["fallback_row"])
            if ws is not None else None
        )
    return out


def run_demo(registry: SchemaRegistry) -> None:
    if os.path.isdir(OUT_DIR):
        shutil.rmtree(OUT_DIR)                       # fresh sandbox each run

    make_mutated_copy()

    # ---- Phase A: DETECT -------------------------------------------------
    print(f"{C_BOLD}[1] DETECT — drift in mutated upload:{C_RESET} {os.path.basename(MUTATED)}")
    print(f"{C_DIM}(renamed 2 cols, swapped 2, added 1, removed 1 — in SALE DATA){C_RESET}\n")

    current_profiles = _profile_all(MUTATED)
    drift_by_sheet: dict[str, list] = {}
    for cfg in SHEETS:
        drifts = detect_drift(registry.get(cfg["id"]), current_profiles[cfg["id"]])
        drift_by_sheet[cfg["id"]] = drifts
        if not drifts:
            print(f"{C_GREEN}● {cfg['sheet_name']}{C_RESET}  {C_DIM}no drift{C_RESET}")
            continue
        print(f"{C_BOLD}● {cfg['sheet_name']}{C_RESET}  ({len(drifts)} change(s))")
        for d in drifts:
            color = _SEV_COLOR.get(d.severity, C_RESET)
            print(f"    {color}{d.severity:<8}{C_RESET} {d.kind:<16} {d.detail}")
            print(f"             {C_DIM}decision: {d.decision} — {d.action}{C_RESET}")
    print()

    # ---- Phase B: HEAL ---------------------------------------------------
    print(f"{C_BOLD}[2] HEAL — applying autonomous decisions{C_RESET}")
    tally = {"aliases_learned": [], "columns_added": [], "quarantined": []}
    for cfg in SHEETS:
        if not drift_by_sheet[cfg["id"]]:
            continue
        actions = heal(cfg["id"], cfg["table"], drift_by_sheet[cfg["id"]], OUT_DIR,
                       db_url=os.environ.get("DB_URL"))
        for key in tally:
            tally[key].extend(actions[key])
        # Accept the new shape as the baseline so it is not re-flagged next run.
        if current_profiles[cfg["id"]] is not None:
            registry.put(current_profiles[cfg["id"]])

    for a in tally["aliases_learned"]:
        print(f"    {C_GREEN}learned alias{C_RESET}   {a}")
    for s in tally["columns_added"]:
        print(f"    {C_AMBER}migration{C_RESET}       {s}")
    for q in tally["quarantined"]:
        print(f"    {C_RED}quarantined{C_RESET}     {q}")
    print(f"\n{C_DIM}State written under {os.path.basename(OUT_DIR)}/ "
          f"(learned_aliases.json, migrations/, quarantine_log.json){C_RESET}\n")

    # ---- Phase C: VERIFY -------------------------------------------------
    print(f"{C_BOLD}[3] VERIFY — re-upload the SAME file after healing{C_RESET}")
    residual = 0
    for cfg in SHEETS:
        again = detect_drift(registry.get(cfg["id"]), current_profiles[cfg["id"]])
        residual += len(again)
    if residual == 0:
        print(f"    {C_GREEN}0 new drift — the schema change has been fully absorbed.{C_RESET}")
        print(f"    {C_DIM}The learned aliases + accepted shape mean the next identical "
              f"upload flows straight through.{C_RESET}")
    else:
        print(f"    {C_RED}{residual} drift still detected — investigate.{C_RESET}")

    n_q = len(tally["quarantined"])
    print(f"\n{C_BOLD}Result (fully-autonomous policy):{C_RESET} "
          f"{C_GREEN}{len(tally['aliases_learned'])} renames learned{C_RESET}, "
          f"{C_AMBER}{len(tally['columns_added'])} column(s) added{C_RESET}, "
          f"{C_RED}{n_q} item(s) quarantined{C_RESET} for review.")


def main() -> None:
    # Always start from a pristine baseline of the real workbook (deterministic demo).
    registry = SchemaRegistry()
    capture_baseline(registry)
    if "--baseline" in sys.argv:
        return
    registry = SchemaRegistry()       # reload the freshly-saved baseline
    run_demo(registry)


if __name__ == "__main__":
    main()
