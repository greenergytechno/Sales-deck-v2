"""
transformer.py
--------------
Applies per-column transforms and derived-column formulas
defined in etl_config.yaml.
"""

from __future__ import annotations
import re
import logging
from datetime import datetime, date
from typing import Any, Optional

import pandas as pd
import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Individual value transforms
# ---------------------------------------------------------------------------

def apply_transform(value: Any, transform: Optional[str]) -> Any:
    """Apply a named transform to a single cell value."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None

    # Skip Excel formula strings
    if isinstance(value, str) and value.strip().startswith("="):
        return None

    if transform is None:
        return _clean_str(value)

    t = transform.lower()

    if t == "date":
        return _to_date(value)
    if t == "numeric":
        return _to_numeric(value)
    if t == "int":
        v = _to_numeric(value)
        return int(v) if v is not None else None
    if t == "bool":
        return str(value).strip().lower() in ("yes", "true", "1", "y")
    if t == "upper":
        return str(value).strip().upper()
    if t == "lower":
        return str(value).strip().lower()

    return _clean_str(value)


def _to_date(value: Any) -> Optional[date]:
    if isinstance(value, (datetime, date)):
        return value.date() if isinstance(value, datetime) else value
    if isinstance(value, str):
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%m/%d/%Y", "%d-%b-%Y", "%d %b %Y"):
            try:
                return datetime.strptime(value.strip(), fmt).date()
            except ValueError:
                continue
    return None


def _to_numeric(value: Any) -> Optional[float]:
    if isinstance(value, (int, float)):
        return float(value) if not np.isnan(float(value)) else None
    if isinstance(value, str):
        cleaned = re.sub(r"[₹,\s]", "", value.strip())
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _clean_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    s = str(value).strip()
    return s if s else None


# ---------------------------------------------------------------------------
# Apply transforms to a whole DataFrame column
# ---------------------------------------------------------------------------

def transform_column(series: pd.Series, transform: Optional[str]) -> pd.Series:
    out = series.apply(lambda v: apply_transform(v, transform))
    # Pin the pandas dtype so the staging table gets a real numeric/timestamp
    # column type. Without this, a column of Python floats/dates lands as an
    # `object` Series → pandas creates a TEXT staging column → the upsert's
    # `INSERT ... SELECT` into a NUMERIC/DATE column fails with a type mismatch.
    if transform in ("numeric", "int"):
        out = pd.to_numeric(out, errors="coerce")
    elif transform == "date":
        out = pd.to_datetime(out, errors="coerce")
    return out


# ---------------------------------------------------------------------------
# Derived column formulas
# ---------------------------------------------------------------------------

def apply_derived_columns(df: pd.DataFrame, derived_configs: list[dict]) -> pd.DataFrame:
    """Compute derived columns (e.g. fiscal_year) and add to the DataFrame."""
    for derived in derived_configs:
        db_col = derived["db"]
        formula = derived.get("formula", "")
        source = derived.get("source")
        only_if_missing = derived.get("only_if_missing", False)
        constant_value = derived.get("value")

        # Skip if column already exists and populated (and only_if_missing is set)
        if only_if_missing and db_col in df.columns and df[db_col].notna().any():
            logger.debug("Skipping derived '%s' — already present", db_col)
            continue

        if formula == "fiscal_year_from_date" and source and source in df.columns:
            df[db_col] = df[source].apply(_fiscal_year_from_date)

        elif formula == "constant":
            if constant_value == "auto":
                # Derive from a date column if one exists; otherwise fall back to
                # the current fiscal year so the column is never NULL (a NULL
                # here breaks ON CONFLICT dedup → duplicates on every re-run).
                derived = None
                for date_col in ["posting_date", "date", "Date", "Posting Date"]:
                    if date_col in df.columns:
                        col = df[date_col].dropna()
                        if not col.empty:
                            derived = _fiscal_year_from_date(col.iloc[0])
                            break
                df[db_col] = derived or _current_fiscal_year()
            else:
                df[db_col] = constant_value

        elif formula == "fallback" and db_col in df.columns:
            # Fill NULLs in db_col from the first non-null of `sources`, with an
            # optional prefix — e.g. a missing invoice_number becomes
            # "TXN-48915" so NOT NULL / dedup keys still work.
            prefix = derived.get("prefix", "")
            for src in derived.get("sources", []):
                if src not in df.columns:
                    continue
                mask = df[db_col].isna() & df[src].notna()
                if mask.any():
                    df.loc[mask, db_col] = df.loc[mask, src].map(
                        lambda v: prefix + (str(int(v)) if isinstance(v, float) and v == int(v) else str(v))
                    )

        logger.debug("Derived column '%s' computed", db_col)

    return df


def _current_fiscal_year() -> str:
    """Current Indian fiscal year ('2025-26' style) based on today's date."""
    return _fiscal_year_from_date(date.today())


def _fiscal_year_from_date(d: Any) -> Optional[str]:
    """Return '2025-26' style fiscal year for a date (Indian FY: April–March)."""
    if d is None:
        return None
    if isinstance(d, datetime):
        d = d.date()
    if isinstance(d, date):
        if d.month >= 4:
            return f"{d.year}-{str(d.year + 1)[2:]}"
        else:
            return f"{d.year - 1}-{str(d.year)[2:]}"
    return None


# ---------------------------------------------------------------------------
# Full DataFrame transform pass
# ---------------------------------------------------------------------------

def transform_dataframe(
    df: pd.DataFrame,
    column_configs: list[dict],
    col_mapping: dict[str, int],
    derived_configs: list[dict],
) -> pd.DataFrame:
    """
    1. Rename raw Excel columns to DB column names.
    2. Apply per-column type transforms.
    3. Compute derived columns.
    4. Return cleaned DataFrame with only DB columns.
    """
    # Build reverse map: excel_col_index → db_col_name
    raw_headers = list(df.columns)

    # Build a mapping from raw header name → db name + transform
    transform_map: dict[str, tuple[str, Optional[str]]] = {}
    for col_cfg in column_configs:
        db_name = col_cfg["db"]
        if db_name not in col_mapping:
            continue
        col_idx = col_mapping[db_name]
        if col_idx < len(raw_headers):
            raw_name = raw_headers[col_idx]
            transform_map[raw_name] = (db_name, col_cfg.get("transform"))

    # Rename + transform
    renamed: dict[str, pd.Series] = {}
    for raw_name, (db_name, transform) in transform_map.items():
        if raw_name in df.columns:
            renamed[db_name] = transform_column(df[raw_name], transform)

    result = pd.DataFrame(renamed)

    # Derived columns
    result = apply_derived_columns(result, derived_configs or [])

    logger.info("Transformed DataFrame: %d rows, %d columns", len(result), len(result.columns))
    return result
