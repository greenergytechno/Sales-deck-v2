"""
visualizer.py
-------------
Turns a query result-set into a chart specification the front-end can render
directly with Chart.js. The decision is rule-based (fast, deterministic) and
can be overridden by an explicit hint (e.g. a named query's stored viz type or
a hint returned by the LLM).

Spec shape returned to the client:
    {
        "type": "bar" | "line" | "donut" | "kpi" | "table" | "stacked_bar" |
                 "grouped_bar" | "progress",
        "title": str,
        "labels": [...],            # x-axis / category labels
        "datasets": [{"label": str, "data": [...]}],
        "columns": [...],           # always present, for a fallback table view
        "rows": [[...], ...],
    }
"""

from __future__ import annotations

from typing import Any, Optional

# Columns that look like a measure (y-axis value) vs a dimension (label).
_NUMERIC_HINTS = (
    "val", "amount", "amt", "qty", "quantity", "total", "sum", "count",
    "paid", "outstanding", "billed", "balance", "pct", "percent", "rate",
    "taxable", "tax", "cr", "due", "bucket_",
)
_DATE_HINTS = ("date", "month_start", "month", "day")


def _is_numeric(values: list[Any]) -> bool:
    seen = False
    for v in values:
        if v is None:
            continue
        seen = True
        if not isinstance(v, (int, float)):
            return False
    return seen


def _classify_columns(columns: list[str], rows: list[list[Any]]):
    """Split columns into (label_cols, measure_cols) using name + type hints."""
    label_cols, measure_cols = [], []
    for i, col in enumerate(columns):
        col_l = col.lower()
        col_values = [r[i] for r in rows] if rows else []
        looks_numeric = any(h in col_l for h in _NUMERIC_HINTS) or _is_numeric(col_values)
        looks_dim = any(h in col_l for h in _DATE_HINTS) or not looks_numeric
        if looks_numeric and not any(h in col_l for h in _DATE_HINTS):
            measure_cols.append(i)
        else:
            label_cols.append(i)
    return label_cols, measure_cols


def build_chart_spec(
    columns: list[str],
    rows: list[list[Any]],
    title: str = "",
    hint: Optional[str] = None,
) -> dict:
    """
    Build a chart spec from a result-set.

    `hint` (optional) forces a chart type — used by named queries that already
    know how they should be drawn.
    """
    spec: dict[str, Any] = {
        "title": title,
        "columns": columns,
        "rows": rows,
    }

    n_rows = len(rows)
    n_cols = len(columns)

    # Empty result → table (lets the UI show "no data").
    if n_rows == 0 or n_cols == 0:
        spec["type"] = "table"
        spec["labels"] = []
        spec["datasets"] = []
        return spec

    label_cols, measure_cols = _classify_columns(columns, rows)

    # Single number → KPI card.
    if hint == "kpi" or (n_rows == 1 and len(measure_cols) >= 1 and len(label_cols) == 0):
        kpis = [
            {"label": columns[i], "value": rows[0][i]}
            for i in (measure_cols or range(n_cols))
        ]
        spec["type"] = "kpi"
        spec["kpis"] = kpis
        spec["labels"] = [columns[i] for i in (measure_cols or range(n_cols))]
        spec["datasets"] = [{"label": "value", "data": [rows[0][i] for i in (measure_cols or range(n_cols))]}]
        return spec

    # Respect an explicit hint when the data supports it.
    chart_type = hint
    if chart_type not in (
        "bar", "line", "donut", "stacked_bar", "grouped_bar", "progress", "table",
    ):
        chart_type = None

    if chart_type is None:
        # Infer.
        first_label_col = label_cols[0] if label_cols else 0
        label_name = columns[first_label_col].lower()
        time_series = any(h in label_name for h in _DATE_HINTS)

        if not measure_cols:
            chart_type = "table"
        elif time_series:
            chart_type = "line"
        elif len(measure_cols) == 1 and n_rows <= 8 and _looks_part_of_whole(columns, measure_cols):
            chart_type = "donut"
        else:
            chart_type = "bar"

    # Build labels + datasets. Pick the most useful label column rather than
    # blindly the first one — prefer a descriptive, populated column (a *name*)
    # over an empty code/id column, so bars aren't labelled with blanks.
    label_idx = _pick_label_col(columns, rows, label_cols)
    labels = [_stringify(r[label_idx]) for r in rows]

    if chart_type in ("donut",) and measure_cols:
        m = measure_cols[0]
        datasets = [{"label": columns[m], "data": [r[m] for r in rows]}]
    else:
        datasets = [
            {"label": columns[m], "data": [r[m] for r in rows]}
            for m in (measure_cols or [])
        ]

    spec["type"] = chart_type
    spec["labels"] = labels
    spec["datasets"] = datasets
    return spec


def _pick_label_col(columns: list[str], rows: list[list], label_cols: list[int]) -> int:
    """
    Choose which text column labels the x-axis / categories.

    Prefers a descriptive, well-populated column (e.g. customer_name) and avoids
    empty code/id columns — some views carry a customer_code that is blank while
    customer_name holds the real label.
    """
    if not label_cols:
        return 0

    def nonempty(i: int) -> int:
        return sum(1 for r in rows if r[i] not in (None, ""))

    def score(i: int) -> float:
        c = columns[i].lower()
        s = 0.0
        if any(k in c for k in ("name", "label", "description", "product",
                                "item", "category", "source", "month", "day", "date")):
            s += 3
        if any(k in c for k in ("code", "_id", "id", "_no", "number")):
            s -= 2
        s += nonempty(i) / max(len(rows), 1)     # reward populated columns
        return s

    best = max(label_cols, key=score)
    # If the top pick is entirely empty but another label column has values, use that.
    if nonempty(best) == 0:
        populated = [i for i in label_cols if nonempty(i) > 0]
        if populated:
            best = max(populated, key=score)
    return best


def _looks_part_of_whole(columns: list[str], measure_cols: list[int]) -> bool:
    """Heuristic: a single paid/outstanding/share measure suits a donut."""
    for i in measure_cols:
        c = columns[i].lower()
        if any(k in c for k in ("paid", "outstanding", "share", "pct", "percent")):
            return True
    return False


def _stringify(v: Any) -> str:
    if v is None:
        return ""
    return str(v)
