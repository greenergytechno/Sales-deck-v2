"""
dashboard_data.py
-----------------
Builds the structured payload for the GBRPL "Daily Sales Report Analysis"
dashboard. Unlike the chatbot's named queries (which go through the chart-spec
abstraction), these are purpose-built panels read directly by the front-end.

Every panel is wrapped in its own try/except so one failing query (or a panel
whose backing data isn't loaded yet) never blanks the whole dashboard.

All money values are returned in Crores (INR / 1e7) to match the report.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)

CR = 1e7  # 1 Crore


def _fy_bounds(fy: str) -> tuple[date | None, date | None]:
    """'2026-27' → (2026-04-01, 2027-03-31). (None, None) if unparseable."""
    try:
        y = int(str(fy).split("-")[0])
        return date(y, 4, 1), date(y + 1, 3, 31)
    except (ValueError, TypeError, IndexError):
        return None, None


def _rows(conn, sql: str, params: dict | None = None) -> list[dict]:
    return [dict(r) for r in conn.execute(text(sql), params or {}).mappings().all()]


def _f(v: Any) -> float | None:
    return float(v) if v is not None else None


def build_sales_dashboard(engine: Engine, fiscal_year: str, schema: str = "public") -> dict:
    """Assemble every panel for one fiscal year. Best-effort per panel."""
    out: dict[str, Any] = {"fiscal_year": fiscal_year, "panels": {}}
    panels = out["panels"]

    with engine.connect() as conn:
        conn.execute(text("SET statement_timeout = 15000"))
        conn.execute(text("SET default_transaction_read_only = on"))

        try:
            ts = conn.execute(text("SELECT MAX(run_timestamp) FROM etl_runs")).scalar()
            out["last_updated"] = ts.isoformat() if ts else None
        except Exception:
            out["last_updated"] = None

        panels["daily_sales"] = _daily_sales(conn, fiscal_year)
        panels["five_day_trend"] = _five_day_trend(conn, fiscal_year)
        panels["monthly_mtd_ytd"] = _monthly_mtd_ytd(conn, fiscal_year)
        panels["product_mtd_ytd"] = _product_mtd_ytd(conn, fiscal_year)
        panels["omc_po_summary"] = _omc_po_summary(conn, fiscal_year)
        panels["omc_po_detail"] = _omc_po_detail(conn, fiscal_year)
        panels["payment_pending"] = _payment_pending(conn, fiscal_year)
        panels["omc_pending"] = _omc_pending(conn)
        panels["transport"] = _transport(conn, fiscal_year)

    return out


def _safe(fn):
    def wrap(*a, **k):
        try:
            return {"ok": True, **fn(*a, **k)}
        except Exception as e:                       # one panel failing is fine
            logger.warning("Panel %s failed: %s", fn.__name__, e)
            return {"ok": False, "error": str(e)}
    return wrap


# ---------------------------------------------------------------------------
# Left column
# ---------------------------------------------------------------------------

@_safe
def _daily_sales(conn, fy: str) -> dict:
    """
    Daily Sales Report — from the SALES 24-25 ledger (legacy_sales),
    SCOPED to the selected fiscal year so it moves in lockstep with the
    year toggle and the timeline. Each product is scanned independently
    for its own latest date WITHIN that fiscal year; products with no
    activity in the year are omitted, and if nothing at all falls in the
    year the panel returns an empty product list (UI shows "No data").

    Self-healing: the product list is the full catalogue of REMARK values seen
    in the sheet (ordered by first appearance), so any brand-new REMARK
    appears automatically with no code change.
    """
    fy_start, fy_end = _fy_bounds(fy)
    rows = _rows(conn, """
        WITH catalog AS (                       -- every product ever seen (self-adapting)
            SELECT product_remark, MIN(id) AS ord
            FROM legacy_sales
            WHERE product_remark IS NOT NULL
            GROUP BY product_remark
        ),
        latest AS (                             -- each product's most-recent date IN the selected FY
            SELECT product_remark, MAX(date) AS d
            FROM legacy_sales
            WHERE product_remark IS NOT NULL AND date IS NOT NULL
              AND date <= CURRENT_DATE
              AND (:s IS NULL OR date >= :s)
              AND (:e IS NULL OR date <= :e)
            GROUP BY product_remark
        ),
        txn AS (                                -- metrics on that latest date (summed if >1 row)
            SELECT ls.product_remark,
                   SUM(ls.quantity)    AS qty,
                   SUM(ls.gross_total) AS gross
            FROM legacy_sales ls
            JOIN latest l
              ON l.product_remark = ls.product_remark AND l.d = ls.date
            GROUP BY ls.product_remark
        )
        SELECT c.product_remark AS product,
               l.d              AS date,
               t.qty            AS qty,
               t.gross          AS gross
        FROM catalog c
        JOIN latest l ON l.product_remark = c.product_remark
        LEFT JOIN txn t ON t.product_remark = c.product_remark
        ORDER BY c.ord
    """, {"s": fy_start, "e": fy_end})
    source = "ledger"

    if not rows:
        # The ledger sheet doesn't cover this fiscal year — fall back to the
        # SALE DATA invoices (sales_invoices + lines), grouped by item group,
        # so the card shows THIS year's sales instead of another year's.
        rows = _rows(conn, """
            WITH latest AS (
                SELECT l.item_group_name AS product, MAX(i.posting_date) AS d
                FROM sales_invoice_lines l
                JOIN sales_invoices i ON i.id = l.invoice_id
                WHERE i.fiscal_year = :fy
                  AND i.posting_date IS NOT NULL AND i.posting_date <= CURRENT_DATE
                  AND l.item_group_name IS NOT NULL
                GROUP BY 1
            ),
            txn AS (
                SELECT l.item_group_name AS product,
                       SUM(l.quantity) AS qty,
                       SUM(COALESCE(l.taxable_amount, 0) + COALESCE(l.tax_amount, 0)) AS gross
                FROM sales_invoice_lines l
                JOIN sales_invoices i ON i.id = l.invoice_id
                JOIN latest x ON x.product = l.item_group_name AND x.d = i.posting_date
                WHERE i.fiscal_year = :fy
                GROUP BY 1
            )
            SELECT x.product, x.d AS date, t.qty, t.gross
            FROM latest x
            LEFT JOIN txn t ON t.product = x.product
            ORDER BY x.product
        """, {"fy": fy})
        source = "invoices"

    products = [
        {"product": r["product"],
         "date": r["date"].isoformat() if r["date"] else None,
         "qty": _f(r["qty"]),
         "gross": _f(r["gross"])}
        for r in rows
    ]
    dates = [r["date"] for r in rows if r["date"]]
    latest = max(dates).isoformat() if dates else None
    return {
        "fiscal_year": fy,
        "source": source if products else None,
        "date": latest,                        # most-recent date in the FY (header badge / KPI)
        "products": products,
        "grand_total_qty": _f(sum((p["qty"] or 0) for p in products)),
        "grand_total_gross": _f(sum((p["gross"] or 0) for p in products)) if products else None,
    }


@_safe
def _five_day_trend(conn, fy: str) -> dict:
    """
    5-day trend from the SALES 24-25 ledger: the daily grand-total gross (all
    products combined) for the latest 5 dates WITHIN the selected fiscal year —
    so the trend always matches the Daily Sales card and the year toggle.
    Empty when the year has no ledger activity.
    """
    fy_start, fy_end = _fy_bounds(fy)
    rows = _rows(conn, """
        SELECT date, SUM(gross_total) AS gross
        FROM legacy_sales
        WHERE date IS NOT NULL AND date <= CURRENT_DATE
          AND (:s IS NULL OR date >= :s)
          AND (:e IS NULL OR date <= :e)
        GROUP BY date
        ORDER BY date DESC
        LIMIT 5
    """, {"s": fy_start, "e": fy_end})
    if not rows:
        # Ledger doesn't cover this year — use the M-YTD daily invoice series.
        rows = _rows(conn, """
            SELECT posting_date AS date, SUM(inv_value) AS gross
            FROM mytd_daily
            WHERE fiscal_year = :fy
              AND posting_date IS NOT NULL AND posting_date <= CURRENT_DATE
            GROUP BY posting_date
            ORDER BY posting_date DESC
            LIMIT 5
        """, {"fy": fy})
    rows = list(reversed(rows))
    return {
        "fiscal_year": fy,
        "year": rows[0]["date"].year if rows else None,
        "labels": [r["date"].isoformat() for r in rows],
        "values": [_f(r["gross"]) for r in rows],
    }


@_safe
def _monthly_mtd_ytd(conn, fy: str) -> dict:
    """
    Monthly table from the M-YTD daily series: each month's total (MTD) and the
    running cumulative (YTD), in Cr — for the SELECTED fiscal year, so the
    MTD/YTD headline cards agree with the year toggle and the timeline.
    Empty when the year has no invoice series. The last row = the headline
    MTD/YTD figures.
    """
    rows = _rows(conn, """
        WITH m AS (
            SELECT date_trunc('month', posting_date)::date AS mstart,
                   SUM(inv_value) AS mtd
            FROM mytd_daily
            WHERE fiscal_year = :fy
              AND posting_date IS NOT NULL
              AND posting_date <= CURRENT_DATE
            GROUP BY 1
        )
        SELECT TO_CHAR(mstart, 'Mon') AS month,
               mtd / :cr                                AS mtd_cr,
               SUM(mtd) OVER (ORDER BY mstart) / :cr     AS ytd_cr
        FROM m
        ORDER BY mstart
    """, {"cr": CR, "fy": fy})
    if not rows:
        # No invoice series for this year — build the months from the ledger.
        fy_start, fy_end = _fy_bounds(fy)
        rows = _rows(conn, """
            WITH m AS (
                SELECT date_trunc('month', date)::date AS mstart,
                       SUM(gross_total) AS mtd
                FROM legacy_sales
                WHERE date IS NOT NULL AND date <= CURRENT_DATE
                  AND (:s IS NULL OR date >= :s)
                  AND (:e IS NULL OR date <= :e)
                GROUP BY 1
            )
            SELECT TO_CHAR(mstart, 'Mon') AS month,
                   mtd / :cr                                AS mtd_cr,
                   SUM(mtd) OVER (ORDER BY mstart) / :cr     AS ytd_cr
            FROM m
            ORDER BY mstart
        """, {"cr": CR, "s": fy_start, "e": fy_end})
    return {"fiscal_year": fy, "rows": [
        {"month": r["month"], "mtd_cr": _f(r["mtd_cr"]), "ytd_cr": _f(r["ytd_cr"])}
        for r in rows
    ]}


@_safe
def _product_mtd_ytd(conn, fy: str) -> dict:
    """
    Product-wise MTD / YTD (in Cr) read straight from the M-YTD product pivot
    (mytd_products). Pre-aggregated by Excel; a new product in the pivot
    auto-appears. `fy` is ignored — the pivot is the latest snapshot.
    """
    rows = _rows(conn, """
        SELECT item_group_name AS product,
               mtd_value / :cr AS mtd_cr,
               ytd_value / :cr AS ytd_cr
        FROM mytd_products
        ORDER BY id
    """, {"cr": CR})
    total_mtd = sum((r["mtd_cr"] or 0) for r in rows)
    return {
        "rows": [
            {"product": r["product"], "mtd_cr": _f(r["mtd_cr"]), "ytd_cr": _f(r["ytd_cr"])}
            for r in rows
        ],
        "grand_total_mtd_cr": _f(total_mtd),
    }


# ---------------------------------------------------------------------------
# Right column — OMC PO
# ---------------------------------------------------------------------------

@_safe
def _omc_po_summary(conn, fy: str) -> dict:
    """Quarterly PO totals, delivered/pending, for cylinders + pie (in KL).
    omc_po_tracking is a current snapshot, so it is not year-filtered."""
    r = conn.execute(text("""
        SELECT COALESCE(SUM(ABS(po_qty_q1)), 0) AS po_q1,
               COALESCE(SUM(ABS(po_qty_q2)), 0) AS po_q2,
               COALESCE(SUM(ABS(po_qty_q3)), 0) AS po_q3,
               COALESCE(SUM(ABS(po_qty_q1_q2_q3)), 0) AS po_total,
               COALESCE(SUM(q1_q2_q3_del_qty), 0) AS delivered,
               COALESCE(SUM(ABS(bal_qty)), 0) AS balance
        FROM omc_po_tracking
    """)).mappings().first() or {}
    po_total = _f(r.get("po_total")) or 0
    delivered = _f(r.get("delivered")) or 0
    balance = _f(r.get("balance")) or 0
    denom = delivered + balance
    return {
        "q1": _f(r.get("po_q1")), "q2": _f(r.get("po_q2")), "q3": _f(r.get("po_q3")),
        "po_total": po_total, "delivered": delivered, "balance": balance,
        "delivery_pct": round(delivered / denom * 100, 1) if denom else 0.0,
        "pending_pct": round(balance / denom * 100, 1) if denom else 0.0,
    }


@_safe
def _omc_po_detail(conn, fy: str) -> dict:
    """Source/OMC/terminal PO breakdown (the big Maize/Rice table)."""
    rows = _rows(conn, """
        SELECT source, omc, terminal,
               po_qty_q1, po_qty_q2, po_qty_q3,
               may_qty, jun_qty,
               q1_q2_q3_del_qty, po_qty_q1_q2_q3, bal_qty
        FROM omc_po_tracking
        ORDER BY source NULLS LAST, omc NULLS LAST, terminal NULLS LAST
    """)
    text_cols = {"source", "omc", "terminal"}
    norm = [
        {k: (v if k in text_cols else _f(v)) for k, v in r.items()}
        for r in rows
    ]
    return {"rows": norm}


# ---------------------------------------------------------------------------
# Right column — payments / aging
# ---------------------------------------------------------------------------

@_safe
def _payment_pending(conn, fy: str) -> dict:
    """
    Other Payment Pending — from the "Other" sheet category pivot (other_pending).
    One row per category (Remark/SOURCES) with its Balance Due; the aging buckets
    are returned too so the UI can reveal them on hover. Total Due = SUM(balance).
    The merged 'Remark' cell is forward-filled. `fy` is ignored.
    """
    rows = _rows(conn, """
        SELECT
            COALESCE(o.remark, (
                SELECT o2.remark FROM other_pending o2
                WHERE o2.id <= o.id AND o2.remark IS NOT NULL
                ORDER BY o2.id DESC LIMIT 1
            ))                               AS remark,
            o.sources                        AS sources,
            o.balance_due / :cr              AS balance_cr,
            o.b_0_30     / :cr               AS b_0_30,
            o.b_31_60    / :cr               AS b_31_60,
            o.b_61_90    / :cr               AS b_61_90,
            o.b_91_120   / :cr               AS b_91_120,
            o.b_121_plus / :cr               AS b_121
        FROM other_pending o
        ORDER BY o.id
    """, {"cr": CR})
    out = []
    for r in rows:
        label = f"{r['remark']} — {r['sources']}" if r["remark"] else (r["sources"] or "")
        out.append({
            "category": label,
            "balance_cr": _f(r["balance_cr"]),
            "aging": {
                "0-30": _f(r["b_0_30"]), "31-60": _f(r["b_31_60"]), "61-90": _f(r["b_61_90"]),
                "91-120": _f(r["b_91_120"]), "121+": _f(r["b_121"]),
            },
        })
    total = sum((r["balance_cr"] or 0) for r in rows)
    return {"rows": out, "total_pending_cr": _f(total)}


@_safe
def _omc_pending(conn) -> dict:
    """Receivables aging by source from the latest snapshot (in Cr)."""
    rows = _rows(conn, """
        SELECT COALESCE(source, 'Other') AS source,
               SUM(aging_0_30)    / :cr AS b_0_30,
               SUM(aging_31_60)   / :cr AS b_31_60,
               SUM(aging_61_90)   / :cr AS b_61_90,
               SUM(aging_91_120)  / :cr AS b_91_120,
               SUM(aging_121_plus)/ :cr AS b_121,
               SUM(balance_due)   / :cr AS balance_cr
        FROM receivables_aging
        WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM receivables_aging)
        GROUP BY COALESCE(source, 'Other')
        ORDER BY 1
    """, {"cr": CR})
    total = sum((r["balance_cr"] or 0) for r in rows)
    return {
        "rows": [
            {"source": r["source"], "b_0_30": _f(r["b_0_30"]), "b_31_60": _f(r["b_31_60"]),
             "b_61_90": _f(r["b_61_90"]), "b_91_120": _f(r["b_91_120"]),
             "b_121": _f(r["b_121"]), "balance_cr": _f(r["balance_cr"])}
            for r in rows
        ],
        "total_pending_cr": _f(total),
    }


def build_timeline(engine: Engine, fiscal_year: str, granularity: str = "daily",
                   schema: str = "public") -> dict:
    """
    Time-series for the sidebar comparison widget.

    Sourced from the MTD/YTD daily invoice series (mytd_daily) so the timeline
    is populated for every fiscal year the year-selector offers.

    granularity: 'daily' (last 30 days), 'weekly' (last 16 weeks),
                 'monthly' (all months of the FY). Values in Cr.
    Returns the series plus a current-vs-previous comparison of the last two points.
    """
    granularity = (granularity or "daily").lower()
    with engine.connect() as conn:
        conn.execute(text("SET statement_timeout = 15000"))
        conn.execute(text("SET default_transaction_read_only = on"))

        if granularity == "monthly":
            rows = _rows(conn, """
                SELECT TO_CHAR(DATE_TRUNC('month', posting_date), 'Mon YYYY') AS label,
                       DATE_TRUNC('month', posting_date) AS ord,
                       SUM(inv_value) / :cr AS value_cr,
                       NULL::numeric        AS qty
                FROM mytd_daily
                WHERE fiscal_year = :fy AND posting_date IS NOT NULL
                  AND posting_date <= CURRENT_DATE
                GROUP BY DATE_TRUNC('month', posting_date)
                ORDER BY DATE_TRUNC('month', posting_date)
            """, {"fy": fiscal_year, "cr": CR})
        elif granularity == "weekly":
            rows = _rows(conn, """
                SELECT TO_CHAR(DATE_TRUNC('week', posting_date), 'DD Mon YY') AS label,
                       DATE_TRUNC('week', posting_date) AS ord,
                       SUM(inv_value) / :cr AS value_cr,
                       NULL::numeric        AS qty
                FROM mytd_daily
                WHERE fiscal_year = :fy AND posting_date IS NOT NULL
                  AND posting_date <= CURRENT_DATE
                GROUP BY DATE_TRUNC('week', posting_date)
                ORDER BY DATE_TRUNC('week', posting_date)
                DESC LIMIT 16
            """, {"fy": fiscal_year, "cr": CR})
            rows = list(reversed(rows))
        else:  # daily
            granularity = "daily"
            rows = _rows(conn, """
                SELECT TO_CHAR(posting_date, 'DD Mon YY') AS label,
                       posting_date AS ord,
                       SUM(inv_value) / :cr AS value_cr,
                       NULL::numeric        AS qty
                FROM mytd_daily
                WHERE fiscal_year = :fy AND posting_date IS NOT NULL
                  AND posting_date <= CURRENT_DATE
                GROUP BY posting_date
                ORDER BY posting_date DESC
                LIMIT 30
            """, {"fy": fiscal_year, "cr": CR})
            rows = list(reversed(rows))

        if not rows:
            # The invoice series doesn't cover this fiscal year — fall back to
            # the SALES 24-25 ledger so the timeline matches the Daily Sales
            # card for years like 2024-25.
            fy_start, fy_end = _fy_bounds(fiscal_year)
            trunc = {"monthly": "month", "weekly": "week"}.get(granularity, "day")
            fmt = {"monthly": "Mon YYYY", "weekly": "DD Mon YY"}.get(granularity, "DD Mon YY")
            limit = {"monthly": 12, "weekly": 16}.get(granularity, 30)
            rows = _rows(conn, f"""
                SELECT TO_CHAR(DATE_TRUNC('{trunc}', date), '{fmt}') AS label,
                       DATE_TRUNC('{trunc}', date) AS ord,
                       SUM(gross_total) / :cr AS value_cr,
                       SUM(quantity)          AS qty
                FROM legacy_sales
                WHERE date IS NOT NULL AND date <= CURRENT_DATE
                  AND (:s IS NULL OR date >= :s)
                  AND (:e IS NULL OR date <= :e)
                GROUP BY DATE_TRUNC('{trunc}', date)
                ORDER BY DATE_TRUNC('{trunc}', date) DESC
                LIMIT {limit}
            """, {"cr": CR, "s": fy_start, "e": fy_end})
            rows = list(reversed(rows))

    points = [{"label": r["label"], "value_cr": _f(r["value_cr"]), "qty": _f(r["qty"])} for r in rows]
    cur = points[-1]["value_cr"] if points else None
    prev = points[-2]["value_cr"] if len(points) >= 2 else None
    delta_pct = None
    if cur is not None and prev:
        delta_pct = round((cur - prev) / prev * 100, 1)
    return {
        "granularity": granularity,
        "fiscal_year": fiscal_year,
        "points": points,
        "current": cur,
        "previous": prev,
        "delta_pct": delta_pct,
        "total_cr": _f(sum((p["value_cr"] or 0) for p in points)) if points else 0.0,
    }


@_safe
def _transport(conn, fy: str) -> dict:
    """
    Transport / truck summary — wired the same way DB_Sales.xlsx wires it: the
    workbook's truck-status block (Sheet7 CC/Count/QTY/INV AMT, the "TT" pivot
    in the original) is loaded into transport_status, one row per status, and
    the Grand Total is the SUM over those rows (the dashboard's =SUM(N6:N8)).
    Falls back to the old omc_sales payment-status approximation only when the
    snapshot table is empty. Snapshot data, so `fy` is not applied.
    """
    rows = _rows(conn, """
        SELECT status, trucks, qty, inv_amount
        FROM transport_status
        WHERE status IS NOT NULL
    """)
    if rows:
        def pick(*needles):
            for r in rows:
                s = (r["status"] or "").lower()
                if any(n in s for n in needles):
                    return int(r["trucks"] or 0)
            return 0
        return {
            "delivered": pick("deliver"),
            "in_transit": pick("transit"),
            "at_gate": pick("gate"),
            "total_trucks": int(sum((r["trucks"] or 0) for r in rows)),
            "qty": _f(sum((r["qty"] or 0) for r in rows)),
            "amount": _f(sum((r["inv_amount"] or 0) for r in rows)),
            "source": "workbook",
        }

    r = conn.execute(text("""
        SELECT
            COUNT(*)                                                          AS total,
            COUNT(*) FILTER (WHERE payment_status ILIKE 'paid%')             AS delivered,
            COUNT(*) FILTER (WHERE payment_status ILIKE '%transit%')         AS in_transit,
            COUNT(*) FILTER (WHERE payment_status ILIKE '%gate%')            AS at_gate,
            COALESCE(SUM(quantity), 0)                                       AS qty,
            COALESCE(SUM(document_total), 0)                                 AS amount
        FROM omc_sales
        WHERE fiscal_year = :fy
    """), {"fy": fy}).mappings().first() or {}
    return {
        "delivered": int(r.get("delivered") or 0),
        "in_transit": int(r.get("in_transit") or 0),
        "at_gate": int(r.get("at_gate") or 0),
        "total_trucks": int(r.get("total") or 0),
        "qty": _f(r.get("qty")),
        "amount": _f(r.get("amount")),
        "source": "approximation",
    }
