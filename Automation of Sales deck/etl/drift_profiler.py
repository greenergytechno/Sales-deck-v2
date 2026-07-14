"""
drift_profiler.py
-----------------
Builds a structural fingerprint ("profile") of one Excel sheet: where the header
row is, what columns exist, and a type + value signature for each column.

A profile is what the drift detector diffs against the schema registry. Value
samples are deliberately retained so a *rename* can be recognised by its data,
not only its column name — a column renamed "Vehicle No" -> "Truck No" still
holds the same values, which is a strong rename signal even when the names look
nothing alike.

Reuses the existing header-detection logic from sheet_detector.py so the proof
sees a sheet exactly the way the real ETL does.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field, asdict
from typing import Any, Optional

from sheet_detector import find_header_row

_SAMPLE_ROWS = 60        # data rows scanned below the header to infer type/values
_SAMPLES_KEPT = 15       # distinct sample values stored per column


def norm(name: Any) -> str:
    """Lowercase, collapse internal whitespace, strip — the column-match key."""
    return " ".join(str(name).strip().lower().split())


@dataclass
class ColumnProfile:
    name: str            # header text as it appears in the sheet
    key: str             # normalised name (match key)
    dtype: str           # integer | numeric | date | boolean | text | empty
    null_ratio: float
    samples: list[str] = field(default_factory=list)


@dataclass
class SheetProfile:
    sheet_id: str
    sheet_name: str
    header_row_idx: int
    columns: list[ColumnProfile]

    def keys(self) -> list[str]:
        return [c.key for c in self.columns]

    def get(self, key: str) -> Optional[ColumnProfile]:
        return next((c for c in self.columns if c.key == key), None)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "SheetProfile":
        cols = [ColumnProfile(**c) for c in d["columns"]]
        return cls(d["sheet_id"], d["sheet_name"], d["header_row_idx"], cols)


def _infer_dtype(values: list[Any]) -> tuple[str, float]:
    non_null = [v for v in values if v is not None and str(v).strip() != ""]
    null_ratio = 1.0 - (len(non_null) / len(values)) if values else 1.0
    if not non_null:
        return "empty", round(null_ratio, 3)

    def is_bool(v):  return isinstance(v, bool)
    def is_int(v):   return isinstance(v, int) and not isinstance(v, bool)
    def is_num(v):   return isinstance(v, (int, float)) and not isinstance(v, bool)
    def is_date(v):  return isinstance(v, (datetime.date, datetime.datetime))

    if all(is_bool(v) for v in non_null):
        dtype = "boolean"
    elif all(is_int(v) for v in non_null):
        dtype = "integer"
    elif all(is_num(v) for v in non_null):
        dtype = "numeric"
    elif all(is_date(v) for v in non_null):
        dtype = "date"
    else:
        dtype = "text"
    return dtype, round(null_ratio, 3)


def profile_sheet(
    ws,
    sheet_id: str,
    sheet_name: str,
    *,
    strategy: str = "keyword",
    keyword: Optional[str] = None,
    fallback_row: int = 0,
    search_rows: int = 15,
) -> SheetProfile:
    """Profile a single worksheet into a SheetProfile."""
    header_row_idx = find_header_row(
        ws, strategy=strategy, keyword=keyword,
        search_rows=search_rows, fallback_row=fallback_row,
    )

    rows: list[tuple] = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        rows.append(row)
        if i >= header_row_idx + _SAMPLE_ROWS:
            break

    if header_row_idx >= len(rows):
        return SheetProfile(sheet_id, sheet_name, header_row_idx, [])

    header = rows[header_row_idx]
    data = rows[header_row_idx + 1:]

    columns: list[ColumnProfile] = []
    for col_idx, raw in enumerate(header):
        if raw is None or str(raw).strip() == "":
            continue
        col_values = [r[col_idx] if col_idx < len(r) else None for r in data]
        dtype, null_ratio = _infer_dtype(col_values)

        seen: set[str] = set()
        samples: list[str] = []
        for v in col_values:
            if v is None or str(v).strip() == "":
                continue
            s = str(v).strip()[:60]
            if s not in seen:
                seen.add(s)
                samples.append(s)
            if len(samples) >= _SAMPLES_KEPT:
                break

        columns.append(ColumnProfile(str(raw).strip(), norm(raw), dtype, null_ratio, samples))

    return SheetProfile(sheet_id, sheet_name, header_row_idx, columns)
