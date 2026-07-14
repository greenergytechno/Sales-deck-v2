"""
sheet_detector.py
-----------------
Auto-detects header rows, column positions, and data ranges
regardless of where they appear in the Excel file.
"""

from __future__ import annotations
import re
import logging
from typing import Optional

import pandas as pd
import openpyxl

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Header row detection
# ---------------------------------------------------------------------------

def find_header_row(
    ws: openpyxl.worksheet.worksheet.Worksheet,
    strategy: str,
    keyword: Optional[str] = None,
    search_rows: int = 15,
    fallback_row: int = 0,
) -> int:
    """
    Return the 0-indexed row number of the header row.

    Strategies
    ----------
    keyword        : scan rows for the first cell containing `keyword` (case-insensitive)
    row_number     : use fallback_row directly
    first_nonempty : first row that has >= 3 non-empty cells
    """
    if strategy == "row_number":
        return fallback_row

    if strategy == "keyword" and keyword:
        kw = keyword.strip().lower()
        for row_idx, row in enumerate(ws.iter_rows(max_row=search_rows, values_only=True)):
            for cell in row:
                if cell is not None and kw in str(cell).strip().lower():
                    logger.debug("Header row found at row %d via keyword '%s'", row_idx, keyword)
                    return row_idx
        logger.warning(
            "Keyword '%s' not found in first %d rows — falling back to row %d",
            keyword, search_rows, fallback_row,
        )
        return fallback_row

    if strategy == "first_nonempty":
        for row_idx, row in enumerate(ws.iter_rows(max_row=search_rows, values_only=True)):
            non_empty = sum(1 for c in row if c is not None)
            if non_empty >= 3:
                return row_idx

    return fallback_row


# ---------------------------------------------------------------------------
# Column name resolution
# ---------------------------------------------------------------------------

def resolve_columns(
    raw_headers: list[str | None],
    column_configs: list[dict],
) -> dict[str, int]:
    """
    Match configured column names (and their aliases) to Excel column positions.

    Returns
    -------
    dict  {db_column_name: excel_column_index}
    """
    # Normalise raw headers: strip, lower
    normalised = {
        _norm(h): idx
        for idx, h in enumerate(raw_headers)
        if h is not None
    }

    mapping: dict[str, int] = {}     # db_name → col_index
    unmatched: list[str] = []

    for col_cfg in column_configs:
        db_name = col_cfg["db"]
        candidates = [col_cfg["excel"]] + col_cfg.get("aliases", [])

        matched = False
        for candidate in candidates:
            norm_candidate = _norm(candidate)
            if norm_candidate in normalised:
                mapping[db_name] = normalised[norm_candidate]
                matched = True
                break

        if not matched:
            unmatched.append(col_cfg["excel"])

    if unmatched:
        logger.warning(
            "These configured columns were NOT found in the sheet: %s", unmatched
        )

    return mapping


def _norm(text: str) -> str:
    """Lowercase, collapse whitespace, strip."""
    return re.sub(r"\s+", " ", str(text).strip().lower())


# ---------------------------------------------------------------------------
# Sheet name resolution
# ---------------------------------------------------------------------------

def find_sheet(
    wb: openpyxl.Workbook,
    sheet_name: str,
    aliases: list[str],
) -> Optional[openpyxl.worksheet.worksheet.Worksheet]:
    """
    Find a worksheet by name or alias (case-insensitive).
    Returns None if not found.
    """
    all_names = [sheet_name] + (aliases or [])
    sheet_map = {s.lower(): s for s in wb.sheetnames}

    for candidate in all_names:
        key = candidate.strip().lower()
        if key in sheet_map:
            logger.debug("Sheet '%s' resolved to '%s'", candidate, sheet_map[key])
            return wb[sheet_map[key]]

    logger.warning(
        "Sheet '%s' (aliases: %s) not found in workbook. Available: %s",
        sheet_name, aliases, wb.sheetnames,
    )
    return None


# ---------------------------------------------------------------------------
# DataFrame builder
# ---------------------------------------------------------------------------

def sheet_to_dataframe(
    ws: openpyxl.worksheet.worksheet.Worksheet,
    header_row_idx: int,
    skip_rows_after_header: int = 0,
    skip_if_empty_columns: Optional[list[str]] = None,
    stop_on_keyword: Optional[dict] = None,
) -> pd.DataFrame:
    """
    Convert a worksheet to a DataFrame starting at header_row_idx.
    Applies row-level filtering rules from config.
    """
    all_rows = list(ws.iter_rows(values_only=True))

    if header_row_idx >= len(all_rows):
        logger.error("Header row %d beyond sheet length %d", header_row_idx, len(all_rows))
        return pd.DataFrame()

    headers = [str(h).strip() if h is not None else f"__col_{i}" for i, h in enumerate(all_rows[header_row_idx])]
    data_start = header_row_idx + 1 + skip_rows_after_header
    data_rows = all_rows[data_start:]

    records = []
    for row in data_rows:
        record = dict(zip(headers, row))

        # Stop reading at total/summary rows
        if stop_on_keyword:
            col = stop_on_keyword.get("column", "")
            keywords = [k.lower() for k in stop_on_keyword.get("keywords", [])]
            cell_val = str(record.get(col, "") or "").strip().lower()
            if any(kw in cell_val for kw in keywords):
                logger.debug("Stop keyword hit at value '%s' — ending read", cell_val)
                break

        # Skip rows where key columns are empty (category-separator rows)
        if skip_if_empty_columns:
            if all(record.get(c) is None or str(record.get(c, "")).strip() == "" for c in skip_if_empty_columns):
                continue

        # Skip completely empty rows
        if all(v is None for v in record.values()):
            continue

        records.append(record)

    df = pd.DataFrame(records)
    logger.info("Sheet '%s': %d data rows loaded", ws.title, len(df))
    return df
