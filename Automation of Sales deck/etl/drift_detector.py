"""
drift_detector.py
-----------------
Diffs a freshly-profiled sheet against its registered baseline, classifies every
difference, and assigns an autonomous decision under the configured policy.

Severity
--------
  SAFE      structure changed but the meaning is unambiguous — a reorder, a moved
            header row, or a rename we are confident about. Auto-heal.
  ASSISTED  an additive change (new column / new sheet) that needs a target. Under
            the *fully-autonomous* policy a new column is added as a nullable
            column (additive + reversible) and its business mapping is flagged.
  BREAKING  a known column/sheet vanished, or a type became incompatible. We never
            invent missing data — quarantine and alert.

Rename inference
----------------
A rename is detected by pairing a *removed* column with an *added* one using both
name similarity AND value-signature overlap. That means a rename is caught even
when the new name looks nothing like the old one ("Vehicle No" -> "Truck No"),
as long as the underlying data matches — which is exactly when name-only matching
fails.

Policy
------
This is the FULLY-AUTONOMOUS policy chosen for the build: heal everything we are
at least AUTO_CONFIDENCE sure of; additive changes auto-apply (nullable only);
only genuine breakage or low-confidence guesses are quarantined.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

from drift_profiler import SheetProfile, ColumnProfile, norm

SAFE, ASSISTED, BREAKING = "SAFE", "ASSISTED", "BREAKING"
AUTO, AUTO_ADD, QUARANTINE = "AUTO_HEAL", "AUTO_ADD_COLUMN", "QUARANTINE"

# Fully-autonomous threshold: heal a rename automatically at/above this score.
AUTO_CONFIDENCE = 0.75
# Below this a removed/added pair is not considered the same column at all.
RENAME_FLOOR = 0.45


@dataclass
class Drift:
    kind: str
    severity: str
    confidence: float
    detail: str
    decision: str
    action: str                       # the concrete self-healing action that would be taken
    meta: dict = field(default_factory=dict)   # structured payload the healer consumes


def _name_ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def _value_overlap(a: ColumnProfile, b: ColumnProfile) -> float:
    sa, sb = set(a.samples), set(b.samples)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _rename_score(old: ColumnProfile, new: ColumnProfile) -> float:
    """Weight data overlap highest — that's what name-only matching misses."""
    values = _value_overlap(old, new)
    name = _name_ratio(old.key, new.key)
    dtype = 1.0 if old.dtype == new.dtype else 0.0
    return round(0.65 * values + 0.25 * name + 0.10 * dtype, 3)


_COMPATIBLE_WIDENINGS = {("integer", "numeric"), ("empty", "text"), ("empty", "numeric"),
                         ("empty", "integer"), ("empty", "date")}


def detect_drift(
    baseline: Optional[SheetProfile],
    current: Optional[SheetProfile],
) -> list[Drift]:
    # --- sheet-level ------------------------------------------------------
    if baseline is None and current is not None:
        return [Drift("NEW_SHEET", ASSISTED, 0.50,
                      f"Sheet '{current.sheet_name}' has no baseline yet.",
                      QUARANTINE, "Propose a target table for the new sheet.")]
    if current is None and baseline is not None:
        return [Drift("SHEET_MISSING", BREAKING, 1.0,
                      f"Configured sheet '{baseline.sheet_name}' is missing from the workbook.",
                      QUARANTINE, "Quarantine the run; alert — required sheet absent.")]
    if baseline is None or current is None:
        return []

    drifts: list[Drift] = []

    if norm(current.sheet_name) != norm(baseline.sheet_name):
        drifts.append(Drift(
            "SHEET_RENAMED", SAFE, 0.95,
            f"Sheet '{baseline.sheet_name}' now appears as '{current.sheet_name}'.",
            AUTO, f"Add '{current.sheet_name}' to sheet_name_aliases."))

    if current.header_row_idx != baseline.header_row_idx:
        drifts.append(Drift(
            "HEADER_MOVED", SAFE, 0.95,
            f"Header row moved from index {baseline.header_row_idx} to {current.header_row_idx}.",
            AUTO, "Keyword header-detection already follows the move — no change needed."))

    # --- column-level -----------------------------------------------------
    base_keys = set(baseline.keys())
    cur_keys = set(current.keys())
    removed = [baseline.get(k) for k in baseline.keys() if k not in cur_keys]
    added = [current.get(k) for k in current.keys() if k not in base_keys]
    common = [k for k in baseline.keys() if k in cur_keys]

    # Infer renames: greedily pair the best removed<->added matches.
    pairs: list[tuple[ColumnProfile, ColumnProfile, float]] = []
    for r in removed:
        for a in added:
            pairs.append((r, a, _rename_score(r, a)))
    pairs.sort(key=lambda p: p[2], reverse=True)

    used_removed: set[str] = set()
    used_added: set[str] = set()
    for r, a, score in pairs:
        if score < RENAME_FLOOR or r.key in used_removed or a.key in used_added:
            continue
        used_removed.add(r.key)
        used_added.add(a.key)
        if score >= AUTO_CONFIDENCE:
            drifts.append(Drift(
                "COLUMN_RENAMED", SAFE, score,
                f"'{r.name}' -> '{a.name}'  (data match {int(_value_overlap(r, a) * 100)}%, "
                f"name match {int(_name_ratio(r.key, a.key) * 100)}%).",
                AUTO, f"Learn alias: map '{a.name}' to the field formerly '{r.name}'.",
                meta={"old": r.name, "new": a.name}))
        else:
            drifts.append(Drift(
                "COLUMN_RENAMED?", ASSISTED, score,
                f"'{r.name}' may have become '{a.name}'  (confidence {int(score * 100)}%).",
                QUARANTINE, "Propose the rename for one-click approval."))

    # Leftover removed columns = genuine removals.
    for r in removed:
        if r.key in used_removed:
            continue
        drifts.append(Drift(
            "COLUMN_REMOVED", BREAKING, 1.0,
            f"Column '{r.name}' ({r.dtype}) is gone — no replacement found by name or data.",
            QUARANTINE, "Quarantine affected rows; alert — cannot invent missing data."))

    # Leftover added columns = genuinely new columns.
    for a in added:
        if a.key in used_added:
            continue
        drifts.append(Drift(
            "COLUMN_ADDED", ASSISTED, 0.50,
            f"New column '{a.name}' ({a.dtype}) — no matching baseline field.",
            AUTO_ADD, f"ALTER TABLE ADD COLUMN \"{norm(a.name).replace(' ', '_')}\" "
                      f"(nullable); flag business mapping as pending.",
            meta={"column": a.name, "dtype": a.dtype}))

    # Type drift on columns that kept their name.
    for k in common:
        b, c = baseline.get(k), current.get(k)
        if b.dtype == c.dtype:
            continue
        if (b.dtype, c.dtype) in _COMPATIBLE_WIDENINGS:
            drifts.append(Drift(
                "TYPE_WIDENED", SAFE, 0.90,
                f"Column '{c.name}' type {b.dtype} -> {c.dtype} (compatible widening).",
                AUTO, "Accept the wider type."))
        else:
            drifts.append(Drift(
                "TYPE_CHANGED", BREAKING, 1.0,
                f"Column '{c.name}' type {b.dtype} -> {c.dtype} (incompatible).",
                QUARANTINE, "Quarantine rows; alert — value type no longer loadable."))

    # Reorder of the columns that exist in both (benign, already handled).
    base_order = [k for k in baseline.keys() if k in cur_keys]
    cur_order = [k for k in current.keys() if k in base_keys]
    if base_order != cur_order and set(base_order) == set(cur_order):
        drifts.append(Drift(
            "COLUMN_REORDERED", SAFE, 1.0,
            "Columns were reordered.",
            AUTO, "No action — columns are matched by name, not position."))

    return drifts
