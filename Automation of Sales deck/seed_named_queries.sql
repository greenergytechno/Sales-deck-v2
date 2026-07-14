-- =============================================================================
-- SEED DATA: chatbot_named_queries
-- -----------------------------------------------------------------------------
-- Pre-registered, parameterised SELECT templates the chatbot can run WITHOUT
-- asking the LLM to generate SQL. This makes the most common dashboard
-- questions fast, deterministic and safe.
--
-- Parameters are written as :param_name (SQLAlchemy / psycopg named style).
-- The `param_names` array lists which parameters each template expects.
-- The application substitutes them through bound parameters — never string
-- concatenation — so these templates are injection-safe.
--
-- Run AFTER sales_dashboard_schema.sql:
--   psql "$DB_URL" -f seed_named_queries.sql
-- =============================================================================

INSERT INTO chatbot_named_queries
    (query_name, description, sql_template, param_names, visualization_type)
VALUES

-- 1. MTD & YTD total sales for the current (or given) fiscal year ------------
(
    'mtd_ytd_summary',
    'Month-to-date and year-to-date total invoice value for a fiscal year.',
    $sql$
        SELECT
            COALESCE(SUM(mtd_inv_val) FILTER (
                WHERE month_start = DATE_TRUNC('month', CURRENT_DATE)
            ), 0)                                        AS mtd_inv_val,
            COALESCE(SUM(mtd_inv_val), 0)                AS ytd_inv_val,
            COALESCE(SUM(mtd_qty), 0)                    AS ytd_qty
        FROM mv_monthly_sales
        WHERE fiscal_year = :fiscal_year
    $sql$,
    ARRAY['fiscal_year'],
    'kpi'
),

-- 2. Monthly sales split by item group --------------------------------------
(
    'monthly_by_product',
    'Month-wise invoice value per item group for a fiscal year.',
    $sql$
        SELECT
            month_label,
            month_start,
            item_group_name,
            mtd_inv_val,
            mtd_qty
        FROM mv_monthly_sales
        WHERE fiscal_year = :fiscal_year
        ORDER BY month_start, item_group_name
    $sql$,
    ARRAY['fiscal_year'],
    'bar'
),

-- 3. Top 10 customers by invoice value --------------------------------------
(
    'top_customers',
    'Top 10 customers ranked by total invoice value for a fiscal year.',
    $sql$
        SELECT
            customer_name,
            total_inv_val,
            invoice_count
        FROM mv_customer_revenue
        WHERE fiscal_year = :fiscal_year
        ORDER BY total_inv_val DESC NULLS LAST
        LIMIT 10
    $sql$,
    ARRAY['fiscal_year'],
    'bar'
),

-- 4. OMC paid vs outstanding ------------------------------------------------
(
    'omc_payment_status',
    'Billed, paid and outstanding totals per OMC for a fiscal year.',
    $sql$
        SELECT
            omc,
            SUM(total_billed)   AS billed,
            SUM(total_paid)     AS paid,
            SUM(outstanding)    AS outstanding
        FROM mv_omc_aging
        WHERE fiscal_year = :fiscal_year
        GROUP BY omc
        ORDER BY outstanding DESC NULLS LAST
    $sql$,
    ARRAY['fiscal_year'],
    'donut'
),

-- 5. Latest AR aging by bucket ----------------------------------------------
(
    'ar_aging_latest',
    'Most recent receivables-aging snapshot, summed by bucket.',
    $sql$
        SELECT
            bucket_0_30,
            bucket_31_60,
            bucket_61_90,
            bucket_91_120,
            bucket_121_plus,
            total_balance_due
        FROM v_receivables_aging_summary
        WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM receivables_aging)
    $sql$,
    ARRAY[]::TEXT[],
    'stacked_bar'
),

-- 6. OMC PO fulfilment % by terminal ----------------------------------------
(
    'omc_po_fulfilment',
    'Purchase-order delivery fulfilment percentage per OMC terminal.',
    $sql$
        SELECT
            omc,
            terminal,
            total_po_qty,
            delivered_qty,
            balance_qty,
            fulfilment_pct
        FROM v_omc_po_fulfilment
        WHERE fiscal_year = :fiscal_year
        ORDER BY fulfilment_pct DESC NULLS LAST
    $sql$,
    ARRAY['fiscal_year'],
    'progress'
),

-- 7. Daily invoice value with running cumulative ----------------------------
(
    'daily_trend',
    'Daily invoice value and cumulative YTD value for a fiscal year.',
    $sql$
        SELECT
            posting_date,
            daily_inv_val,
            ytd_inv_val_cumulative
        FROM v_daily_sales
        WHERE fiscal_year = :fiscal_year
        ORDER BY posting_date
    $sql$,
    ARRAY['fiscal_year'],
    'line'
),

-- 8. Customers overdue beyond 120 days --------------------------------------
(
    'overdue_120_plus',
    'Customers with balances aged beyond 120 days in the latest snapshot.',
    $sql$
        SELECT
            customer_name,
            aging_121_plus,
            balance_due
        FROM receivables_aging
        WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM receivables_aging)
          AND aging_121_plus > 0
        ORDER BY aging_121_plus DESC
        LIMIT 50
    $sql$,
    ARRAY[]::TEXT[],
    'table'
),

-- 9. Year-over-year product comparison --------------------------------------
(
    'yoy_by_product',
    'Total invoice value per item group across fiscal years (for YoY bars).',
    $sql$
        SELECT
            fiscal_year,
            item_group_name,
            SUM(mtd_inv_val) AS ytd_inv_val
        FROM mv_monthly_sales
        GROUP BY fiscal_year, item_group_name
        ORDER BY fiscal_year, ytd_inv_val DESC
    $sql$,
    ARRAY[]::TEXT[],
    'grouped_bar'
)

ON CONFLICT (query_name) DO UPDATE
    SET description        = EXCLUDED.description,
        sql_template       = EXCLUDED.sql_template,
        param_names        = EXCLUDED.param_names,
        visualization_type = EXCLUDED.visualization_type;
