-- =============================================================================
-- SALES DASHBOARD DATABASE SCHEMA  (Scalable Edition)
-- Source: claude book for etl.xlsx  (6 sheets)
-- DB:     PostgreSQL 15+ (TimescaleDB extension recommended for time-series)
--
-- Sheets → Tables:
--   SALE DATA     → sales_invoices + sales_invoice_lines  (main fact tables)
--   OMC DATA      → omc_sales                             (OMC-specific deals)
--   SALES 24-25   → legacy_sales                          (prior-year ledger)
--   Other         → receivables_aging                     (AR aging snapshots)
--   Sheet7        → omc_po_tracking                       (PO delivery tracking)
--   M-YTD         → Derived via views / materialised views (no raw insert needed)
-- =============================================================================

-- Enable useful extensions
CREATE EXTENSION IF NOT EXISTS pg_trgm;        -- for fuzzy text search (chatbot)
CREATE EXTENSION IF NOT EXISTS btree_gin;      -- for composite GIN indexes
CREATE EXTENSION IF NOT EXISTS unaccent;       -- normalise search terms

-- =============================================================================
-- DIMENSION TABLES
-- =============================================================================

-- ---------------------------------------------------------------------------
-- D1. FISCAL YEARS  (lookup / filter)
-- ---------------------------------------------------------------------------
CREATE TABLE fiscal_years (
    fiscal_year         VARCHAR(10)   PRIMARY KEY,        -- 2024-25, 2025-26 …
    start_date          DATE          NOT NULL,
    end_date            DATE          NOT NULL
);

-- ---------------------------------------------------------------------------
-- D2. ITEM GROUPS  (product category)
-- ---------------------------------------------------------------------------
CREATE TABLE item_groups (
    item_group_name     VARCHAR(100)  PRIMARY KEY,
    description         TEXT,
    sort_order          SMALLINT      DEFAULT 99
);

INSERT INTO item_groups (item_group_name, sort_order) VALUES
    ('Ethanol',   1),
    ('DDGS',      2),
    ('DWGS',      3),
    ('CO2',       4),
    ('DRY ICE',   5),
    ('MAIZE',     6),
    ('Scraps',    7),
    ('Service',   8),
    ('Items',     9),
    ('OTHER',    10),
    ('Discount', 11);

-- ---------------------------------------------------------------------------
-- D3. PRODUCTS / ITEMS
-- ---------------------------------------------------------------------------
CREATE TABLE products (
    item_code           VARCHAR(50)   PRIMARY KEY,
    description         VARCHAR(255),
    item_group_name     VARCHAR(100)  REFERENCES item_groups(item_group_name),
    default_unit        VARCHAR(20),
    chapter_id          VARCHAR(30),                      -- HSN / SAC code
    is_active           BOOLEAN       DEFAULT TRUE,
    -- full-text search vector (auto-populated via trigger)
    search_vector       TSVECTOR
);

CREATE INDEX idx_products_group      ON products(item_group_name);
CREATE INDEX idx_products_fts        ON products USING GIN(search_vector);

-- ---------------------------------------------------------------------------
-- D4. CUSTOMERS  (master dimension)
-- ---------------------------------------------------------------------------
CREATE TABLE customers (
    customer_code       VARCHAR(20)   PRIMARY KEY,
    customer_name       VARCHAR(255)  NOT NULL,
    gstin               VARCHAR(20),
    pan_no              VARCHAR(20),
    tin_no              VARCHAR(20),
    cst_no              VARCHAR(20),
    service_tax_no      VARCHAR(30),
    billing_address     TEXT,
    state               VARCHAR(100),
    city                VARCHAR(100),
    shipping_address    TEXT,
    payment_method_code VARCHAR(50),
    consolidated_bp_code VARCHAR(20),
    consolidated_bp_name VARCHAR(255),
    branch              VARCHAR(100),
    is_omc              BOOLEAN       DEFAULT FALSE,      -- TRUE for BPCL/HPCL/IOCL
    created_at          TIMESTAMPTZ   DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   DEFAULT NOW(),
    search_vector       TSVECTOR
);

CREATE INDEX idx_customers_name_fts  ON customers USING GIN(search_vector);
CREATE INDEX idx_customers_state     ON customers(state);
CREATE INDEX idx_customers_gstin     ON customers(gstin);

-- =============================================================================
-- FACT TABLES  (partitioned for scalability)
-- =============================================================================

-- ---------------------------------------------------------------------------
-- F1. SALES INVOICES  (header — from SALE DATA sheet)
--     Partitioned by fiscal_year so old years stay fast and new years grow cleanly.
-- ---------------------------------------------------------------------------
CREATE TABLE sales_invoices (
    id                  BIGSERIAL,
    transaction_number  VARCHAR(50),
    document_number     VARCHAR(50),
    invoice_number      VARCHAR(50)   NOT NULL,
    series_name         VARCHAR(50),
    document_type       VARCHAR(50),
    trans_cat           VARCHAR(50),
    customer_code       VARCHAR(20),
    customer_name       VARCHAR(255),
    posting_date        DATE          NOT NULL,
    create_date         DATE,
    fiscal_year         VARCHAR(10)   NOT NULL,           -- partition key
    week_label          VARCHAR(20),
    day_of_month        SMALLINT,
    terminal            VARCHAR(100),
    loc_name            VARCHAR(100),
    project_code        VARCHAR(50),
    transporter_name    VARCHAR(255),
    vehicle_no          VARCHAR(50),
    cust_ref_no         VARCHAR(100),
    internal_number     VARCHAR(50),
    gst_type            VARCHAR(20),
    document_total      NUMERIC(18,2),
    freight_base_sum    NUMERIC(18,2),
    rounding_diff       NUMERIC(10,4),
    wtax_amount         NUMERIC(18,2),
    inv_val             NUMERIC(18,2),
    inv_val_cr          NUMERIC(18,6),                   -- inv_val / 10,000,000
    user_name           VARCHAR(100),
    raw_source          JSONB,                            -- original row for audit
    created_at          TIMESTAMPTZ   DEFAULT NOW(),
    PRIMARY KEY (id, fiscal_year)
) PARTITION BY LIST (fiscal_year);

-- Create one partition per year (add more as needed)
CREATE TABLE sales_invoices_2324 PARTITION OF sales_invoices FOR VALUES IN ('2023-24');
CREATE TABLE sales_invoices_2425 PARTITION OF sales_invoices FOR VALUES IN ('2024-25');
CREATE TABLE sales_invoices_2526 PARTITION OF sales_invoices FOR VALUES IN ('2025-26');
CREATE TABLE sales_invoices_2627 PARTITION OF sales_invoices FOR VALUES IN ('2026-27');
CREATE TABLE sales_invoices_default PARTITION OF sales_invoices DEFAULT;

CREATE INDEX idx_si_posting_date    ON sales_invoices(posting_date);
CREATE INDEX idx_si_customer_code   ON sales_invoices(customer_code);
CREATE INDEX idx_si_fiscal_year     ON sales_invoices(fiscal_year);
CREATE INDEX idx_si_invoice_number  ON sales_invoices(invoice_number);
-- Upsert key (includes the partition column, required on partitioned tables).
CREATE UNIQUE INDEX uq_si_invoice   ON sales_invoices(invoice_number, fiscal_year);

-- ---------------------------------------------------------------------------
-- F2. SALES INVOICE LINES  (line items — from SALE DATA sheet)
-- ---------------------------------------------------------------------------
CREATE TABLE sales_invoice_lines (
    id                  BIGSERIAL     PRIMARY KEY,
    invoice_id          BIGINT        NOT NULL,           -- FK → sales_invoices.id
    fiscal_year         VARCHAR(10)   NOT NULL,           -- duplicated for fast joins
    item_code           VARCHAR(50),
    description         VARCHAR(255),
    item_group_name     VARCHAR(100)  REFERENCES item_groups(item_group_name),
    quantity            NUMERIC(18,4),
    unit_of_measure     VARCHAR(20),
    price               NUMERIC(18,4),
    basic_price         NUMERIC(18,2),
    discount_pct        NUMERIC(8,4),
    discount_amount     NUMERIC(18,2),
    tax_category        VARCHAR(50),
    tax_code            VARCHAR(20),
    acct_code           VARCHAR(50),
    taxable_amount      NUMERIC(18,2),
    tax_amount          NUMERIC(18,2),
    cgst_amount         NUMERIC(18,2),
    sgst_amount         NUMERIC(18,2),
    igst_amount         NUMERIC(18,2)
);

CREATE INDEX idx_sil_invoice_id   ON sales_invoice_lines(invoice_id, fiscal_year);
CREATE INDEX idx_sil_item_group   ON sales_invoice_lines(item_group_name);
CREATE INDEX idx_sil_item_code    ON sales_invoice_lines(item_code);
-- Upsert key for the line items (one row per invoice + item).
CREATE UNIQUE INDEX uq_sil_invoice_item ON sales_invoice_lines(invoice_id, item_code);

-- ---------------------------------------------------------------------------
-- F3. OMC SALES  (from OMC DATA sheet)
-- ---------------------------------------------------------------------------
CREATE TABLE omc_sales (
    id                  BIGSERIAL     PRIMARY KEY,
    omc                 VARCHAR(50)   NOT NULL,           -- BPCL, HPCL, IOCL …
    customer_name       VARCHAR(255),
    posting_date        DATE          NOT NULL,
    document_no         VARCHAR(50),
    invoice_number      VARCHAR(50)   NOT NULL,
    po_number           TEXT,                             -- PO NO holds full addresses; must be TEXT
    terminal_name       TEXT,                             -- can hold full addresses; must be TEXT
    fiscal_year         VARCHAR(10),

    -- Product
    item_group_name     VARCHAR(100)  REFERENCES item_groups(item_group_name),
    quantity            NUMERIC(18,4),
    unit_of_measure     VARCHAR(20),
    price               NUMERIC(18,4),
    basic_price         NUMERIC(18,2),
    cal_qty_price       NUMERIC(18,2),

    -- Tax
    tax_category        VARCHAR(50),
    gst_no              VARCHAR(20),
    taxable_amount      NUMERIC(18,2),
    tax_code            VARCHAR(20),
    tax_amount          NUMERIC(18,2),
    cgst_amount         NUMERIC(18,2),
    sgst_amount         NUMERIC(18,2),
    igst_amount         NUMERIC(18,2),
    document_total      NUMERIC(18,2),

    -- Delivery & aging
    delivery_date       DATE,
    no_days             INTEGER,
    ageing_bucket       VARCHAR(20),                      -- 0-30, 31-60, 61-90, 91-120, >120
    ageing_new          VARCHAR(20),

    -- Payment
    payment_status      VARCHAR(50),                      -- Paid, Pending, Partial …
    gbrpl_amount        NUMERIC(18,2),
    omc_bi_h            NUMERIC(18,2),
    diff_g_omc          NUMERIC(18,4),
    paid_amount         NUMERIC(18,2),
    it_tds              NUMERIC(18,4),
    gst_tds             NUMERIC(18,4),
    payment_date        DATE,
    pay_rec_date        DATE,
    remark              TEXT,
    in_cr               NUMERIC(18,6),
    raw_source          JSONB,
    created_at          TIMESTAMPTZ   DEFAULT NOW()
);

CREATE INDEX idx_omc_posting_date    ON omc_sales(posting_date);
CREATE INDEX idx_omc_omc             ON omc_sales(omc);
CREATE INDEX idx_omc_item_group      ON omc_sales(item_group_name);
CREATE INDEX idx_omc_payment_status  ON omc_sales(payment_status);
CREATE INDEX idx_omc_ageing_bucket   ON omc_sales(ageing_bucket);
CREATE INDEX idx_omc_fiscal_year     ON omc_sales(fiscal_year);
CREATE UNIQUE INDEX uq_omc_invoice   ON omc_sales(invoice_number);

-- ---------------------------------------------------------------------------
-- F4. LEGACY SALES 24-25  (from SALES 24-25 sheet — prior-year voucher ledger)
-- ---------------------------------------------------------------------------
CREATE TABLE legacy_sales (
    id                  BIGSERIAL     PRIMARY KEY,
    product_remark      VARCHAR(100),                     -- DDGS, DWGS, Ethanol …
    date                DATE,
    particulars         VARCHAR(255),
    buyer_supplier_name VARCHAR(255),
    buyer_supplier_address TEXT,
    voucher_type        VARCHAR(50),
    voucher_no          VARCHAR(50),
    voucher_ref_no      VARCHAR(50),
    voucher_ref_date    DATE,
    gstin               VARCHAR(20),
    pan_no              VARCHAR(20),
    cst_no              VARCHAR(20),
    quantity            NUMERIC(18,4),
    rate                NUMERIC(18,4),
    value               NUMERIC(18,2),
    gross_total         NUMERIC(18,2),
    sale_of_ddgs        NUMERIC(18,2),
    cgst_output         NUMERIC(18,4),
    sgst_output         NUMERIC(18,4),
    round_off           NUMERIC(10,4),
    igst_output         NUMERIC(18,4),
    cgst_input          NUMERIC(18,4),
    sgst_input          NUMERIC(18,4),
    raw_source          JSONB
);

CREATE INDEX idx_ls_date           ON legacy_sales(date);
CREATE INDEX idx_ls_product_remark ON legacy_sales(product_remark);
-- Upsert key: product + voucher (NULLS NOT DISTINCT so a catalogue row with no
-- voucher stays unique per product and re-runs update instead of duplicating).
CREATE UNIQUE INDEX uq_ls_product_voucher
    ON legacy_sales(product_remark, voucher_no) NULLS NOT DISTINCT;

-- ---------------------------------------------------------------------------
-- F5. RECEIVABLES AGING  (from Other sheet — AR aging snapshots)
--     Each load = a new snapshot_date row, so history is preserved.
-- ---------------------------------------------------------------------------
CREATE TABLE receivables_aging (
    id                  BIGSERIAL     PRIMARY KEY,
    snapshot_date       DATE          NOT NULL DEFAULT CURRENT_DATE,
    customer_code       VARCHAR(20),
    customer_name       VARCHAR(255),
    blanket_agreement   VARCHAR(100),
    doc_no              VARCHAR(50),
    document_type       VARCHAR(50),
    instal_no           VARCHAR(20),
    posting_date        DATE,
    due_date            DATE,
    bp_ref_no           VARCHAR(100),
    balance_due         NUMERIC(18,2),
    future_remit        NUMERIC(18,2),
    payment_method_code VARCHAR(50),
    aging_0_30          NUMERIC(18,2)  DEFAULT 0,
    aging_31_60         NUMERIC(18,2)  DEFAULT 0,
    aging_61_90         NUMERIC(18,2)  DEFAULT 0,
    aging_91_120        NUMERIC(18,2)  DEFAULT 0,
    aging_121_plus      NUMERIC(18,2)  DEFAULT 0,
    doubtful_debt       NUMERIC(18,2)  DEFAULT 0,
    consolidated_bp_code VARCHAR(20),
    consolidated_bp_name VARCHAR(255),
    branch              VARCHAR(100),
    remark              TEXT,
    source              VARCHAR(100),
    in_cr               NUMERIC(18,6),
    raw_source          JSONB,
    created_at          TIMESTAMPTZ    DEFAULT NOW()
);

CREATE INDEX idx_ra_customer_code  ON receivables_aging(customer_code);
CREATE INDEX idx_ra_snapshot_date  ON receivables_aging(snapshot_date);
CREATE INDEX idx_ra_due_date       ON receivables_aging(due_date);

-- ---------------------------------------------------------------------------
-- F6. OMC PO TRACKING  (from Sheet7 — purchase-order delivery tracking)
-- ---------------------------------------------------------------------------
CREATE TABLE omc_po_tracking (
    id                  SERIAL        PRIMARY KEY,
    fiscal_year         VARCHAR(10),
    source              VARCHAR(100),
    omc                 VARCHAR(50),
    terminal            VARCHAR(100),
    po_qty_q1           NUMERIC(18,4),
    po_qty_q2           NUMERIC(18,4),
    po_qty_q3           NUMERIC(18,4),
    may_qty             NUMERIC(18,4),
    jun_qty             NUMERIC(18,4),
    q1_q2_q3_del_qty    NUMERIC(18,4),
    po_qty_q1_q2_q3     NUMERIC(18,4),
    bal_qty             NUMERIC(18,4),
    raw_source          JSONB,
    created_at          TIMESTAMPTZ   DEFAULT NOW()
);

-- omc_po_tracking is a current snapshot loaded with on_conflict: replace
-- (truncate + reload), so no unique key is needed and merged-cell rows are kept.

-- ---------------------------------------------------------------------------
-- F6b. TRANSPORT STATUS  (from Sheet7 — the CC / Count / QTY / INV AMT truck
--      block). Mirrors how DB_Sales.xlsx wires its Truck KPIs from the "TT"
--      pivot: one row per consignment status (Delivered / In-Transit / At
--      Gate); the Grand Total is computed, never stored.
-- ---------------------------------------------------------------------------
CREATE TABLE transport_status (
    id                  SERIAL        PRIMARY KEY,
    status              VARCHAR(50),
    trucks              NUMERIC(18,4),
    qty                 NUMERIC(18,4),
    inv_amount          NUMERIC(18,4),
    raw_source          JSONB,
    created_at          TIMESTAMPTZ   DEFAULT NOW()
);

-- transport_status is a current snapshot loaded with on_conflict: replace.

-- ---------------------------------------------------------------------------
-- F7. M-YTD DAILY SERIES  (from the "M -YTD" sheet — daily invoice value)
--     One row per posting date with the day's total invoice value. The MTD /
--     YTD figures and the monthly table are computed from this.
-- ---------------------------------------------------------------------------
CREATE TABLE mytd_daily (
    id                  BIGSERIAL     PRIMARY KEY,
    posting_date        DATE          NOT NULL,
    inv_value           NUMERIC(18,2),
    fiscal_year         VARCHAR(10),
    raw_source          JSONB,
    created_at          TIMESTAMPTZ   DEFAULT NOW()
);

CREATE UNIQUE INDEX uq_mytd_date    ON mytd_daily(posting_date);
CREATE INDEX        idx_mytd_fy     ON mytd_daily(fiscal_year);

-- ---------------------------------------------------------------------------
-- F8. M-YTD PRODUCT PIVOT  (from the "M -YTD" sheet — product MTD/YTD pivot)
--     Pre-aggregated by Excel: one row per item group with MTD & YTD sales.
--     New products in the pivot auto-appear (upsert on item_group_name).
-- ---------------------------------------------------------------------------
CREATE TABLE mytd_products (
    id                  BIGSERIAL     PRIMARY KEY,
    item_group_name     VARCHAR(100)  NOT NULL,
    mtd_value           NUMERIC(18,2),
    ytd_value           NUMERIC(18,2),
    raw_source          JSONB,
    created_at          TIMESTAMPTZ   DEFAULT NOW()
);

CREATE UNIQUE INDEX uq_mytd_products ON mytd_products(item_group_name);

-- ---------------------------------------------------------------------------
-- F9. OTHER PAYMENT PENDING  (from the "Other" sheet — category summary pivot)
--     One row per Remark/SOURCES category with balance due + aging buckets.
--     The card shows category + balance due; aging is revealed on hover.
-- ---------------------------------------------------------------------------
CREATE TABLE other_pending (
    id                  BIGSERIAL     PRIMARY KEY,
    remark              VARCHAR(100),
    sources             VARCHAR(150),
    b_0_30              NUMERIC(18,2),
    b_31_60             NUMERIC(18,2),
    b_61_90             NUMERIC(18,2),
    b_91_120            NUMERIC(18,2),
    b_121_plus          NUMERIC(18,2),
    balance_due         NUMERIC(18,2),
    raw_source          JSONB,
    created_at          TIMESTAMPTZ   DEFAULT NOW()
);

CREATE UNIQUE INDEX uq_other_pending
    ON other_pending(remark, sources) NULLS NOT DISTINCT;

-- =============================================================================
-- ETL AUDIT / CONTROL TABLES
-- =============================================================================

CREATE TABLE etl_runs (
    id                  SERIAL        PRIMARY KEY,
    run_timestamp       TIMESTAMPTZ   DEFAULT NOW(),
    source_file         VARCHAR(255),
    sheet_name          VARCHAR(100),
    target_table        VARCHAR(100),
    rows_read           INTEGER,
    rows_inserted       INTEGER,
    rows_updated        INTEGER,
    rows_skipped        INTEGER,
    status              VARCHAR(20),                      -- SUCCESS, FAILED, PARTIAL
    error_message       TEXT,
    run_duration_sec    NUMERIC(10,2)
);

-- Schema-drift log: records structural changes the self-healing ETL detected
-- (new sheets auto-loaded, unmapped/new columns, columns that went missing).
CREATE TABLE etl_schema_drift (
    id                  SERIAL        PRIMARY KEY,
    run_timestamp       TIMESTAMPTZ   DEFAULT NOW(),
    sheet_name          VARCHAR(150),
    table_name          VARCHAR(150),
    drift_type          VARCHAR(40),   -- new_sheet | new_column | unmapped_column | missing_column
    detail              TEXT
);

CREATE INDEX idx_drift_ts ON etl_schema_drift(run_timestamp DESC);

-- Request logbook: every API/user request is recorded here (method, path, the
-- chatbot question + generated SQL + rows returned, status, latency). Lets you
-- audit exactly what each user asked and what the API fetched.
CREATE TABLE api_request_log (
    id              BIGSERIAL     PRIMARY KEY,
    ts              TIMESTAMPTZ   DEFAULT NOW(),
    method          VARCHAR(10),
    path            VARCHAR(200),
    query           TEXT,                  -- query string / params
    question        TEXT,                  -- NL question (chat)
    generated_sql   TEXT,                  -- SQL the chatbot produced
    row_count       INTEGER,               -- rows returned
    status_code     INTEGER,
    duration_ms     INTEGER,
    client          VARCHAR(100),
    error           TEXT
);

CREATE INDEX idx_apilog_ts ON api_request_log(ts DESC);

-- Agent logbook: the AI ETL-monitor agent writes every issue it sees in the
-- pipeline here — its diagnosis, the action taken, and severity.
CREATE TABLE etl_agent_log (
    id                  BIGSERIAL     PRIMARY KEY,
    ts                  TIMESTAMPTZ   DEFAULT NOW(),
    run_id              INTEGER,
    sheet_name          VARCHAR(150),
    issue_type          VARCHAR(60),       -- load_error | rename | new_column | new_sheet | type_mismatch | data_quality | healthy
    severity            VARCHAR(20),       -- info | warning | critical
    error_message       TEXT,
    diagnosis           TEXT,
    recommended_action  TEXT,
    action_taken        VARCHAR(40),       -- auto_healed | quarantined | logged | needs_review
    model               VARCHAR(50)
);

CREATE INDEX idx_agentlog_ts ON etl_agent_log(ts DESC);

CREATE TABLE etl_errors (
    id                  SERIAL        PRIMARY KEY,
    etl_run_id          INTEGER       REFERENCES etl_runs(id),
    row_number          INTEGER,
    raw_data            JSONB,
    error_message       TEXT,
    created_at          TIMESTAMPTZ   DEFAULT NOW()
);

-- =============================================================================
-- CHATBOT METADATA TABLES  (for NL → SQL routing)
-- =============================================================================

-- Stores named queries the chatbot can answer by ID
CREATE TABLE chatbot_named_queries (
    id                  SERIAL        PRIMARY KEY,
    query_name          VARCHAR(100)  UNIQUE NOT NULL,    -- "monthly_sales_by_product"
    description         TEXT,                             -- human-readable description
    sql_template        TEXT          NOT NULL,           -- parameterised SQL
    param_names         TEXT[],                           -- e.g. {fiscal_year, item_group}
    visualization_type  VARCHAR(50),                      -- bar, line, pie, table, kpi
    created_at          TIMESTAMPTZ   DEFAULT NOW()
);

-- Chat session log (for context / follow-up questions)
CREATE TABLE chatbot_sessions (
    id                  UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
    session_start       TIMESTAMPTZ   DEFAULT NOW(),
    user_id             VARCHAR(100),
    last_activity       TIMESTAMPTZ   DEFAULT NOW()
);

CREATE TABLE chatbot_messages (
    id                  BIGSERIAL     PRIMARY KEY,
    session_id          UUID          REFERENCES chatbot_sessions(id),
    role                VARCHAR(10)   NOT NULL,           -- user / assistant
    message_text        TEXT,
    generated_sql       TEXT,                             -- SQL the bot produced
    query_result        JSONB,                            -- result snapshot (≤ 1000 rows)
    visualization_spec  JSONB,                            -- Vega-Lite / Chart.js spec
    named_query_id      INTEGER       REFERENCES chatbot_named_queries(id),
    created_at          TIMESTAMPTZ   DEFAULT NOW()
);

-- =============================================================================
-- MATERIALISED VIEWS  (pre-aggregate for fast dashboard loads)
-- =============================================================================

-- MV1: Monthly sales by item group (replaces M-YTD pivot)
CREATE MATERIALIZED VIEW mv_monthly_sales AS
SELECT
    si.fiscal_year,
    DATE_TRUNC('month', si.posting_date)::DATE          AS month_start,
    TO_CHAR(DATE_TRUNC('month', si.posting_date), 'Mon-YYYY') AS month_label,
    sil.item_group_name,
    SUM(sil.taxable_amount)                             AS mtd_taxable,
    SUM(si.inv_val)                                     AS mtd_inv_val,
    SUM(sil.quantity)                                   AS mtd_qty,
    SUM(sil.cgst_amount + sil.sgst_amount + sil.igst_amount) AS mtd_tax
FROM sales_invoices si
JOIN sales_invoice_lines sil ON sil.invoice_id = si.id AND sil.fiscal_year = si.fiscal_year
GROUP BY si.fiscal_year, DATE_TRUNC('month', si.posting_date), sil.item_group_name
WITH DATA;

CREATE UNIQUE INDEX uidx_mv_monthly_sales
    ON mv_monthly_sales(fiscal_year, month_start, item_group_name);

-- MV2: Customer revenue by year
CREATE MATERIALIZED VIEW mv_customer_revenue AS
SELECT
    si.customer_code,
    si.customer_name,
    si.fiscal_year,
    COUNT(DISTINCT si.id)                               AS invoice_count,
    SUM(si.inv_val)                                     AS total_inv_val,
    SUM(sil.quantity)                                   AS total_qty,
    SUM(sil.taxable_amount)                             AS total_taxable,
    SUM(sil.cgst_amount + sil.sgst_amount + sil.igst_amount) AS total_tax
FROM sales_invoices si
JOIN sales_invoice_lines sil ON sil.invoice_id = si.id AND sil.fiscal_year = si.fiscal_year
GROUP BY si.customer_code, si.customer_name, si.fiscal_year
WITH DATA;

CREATE UNIQUE INDEX uidx_mv_customer_revenue
    ON mv_customer_revenue(customer_code, fiscal_year);

-- MV3: OMC aging summary
CREATE MATERIALIZED VIEW mv_omc_aging AS
SELECT
    omc,
    item_group_name,
    fiscal_year,
    payment_status,
    ageing_bucket,
    COUNT(*)                                            AS invoice_count,
    SUM(document_total)                                 AS total_billed,
    SUM(COALESCE(paid_amount, 0))                       AS total_paid,
    SUM(document_total - COALESCE(paid_amount, 0))      AS outstanding
FROM omc_sales
GROUP BY omc, item_group_name, fiscal_year, payment_status, ageing_bucket
WITH DATA;

-- Unique index so REFRESH MATERIALIZED VIEW CONCURRENTLY works (NULLS NOT
-- DISTINCT because the grouping columns can be NULL but GROUP BY collapses them).
CREATE UNIQUE INDEX uidx_mv_omc_aging
    ON mv_omc_aging (omc, item_group_name, fiscal_year, payment_status, ageing_bucket)
    NULLS NOT DISTINCT;

-- Refresh all materialised views (call after each ETL run)
-- REFRESH MATERIALIZED VIEW CONCURRENTLY mv_monthly_sales;
-- REFRESH MATERIALIZED VIEW CONCURRENTLY mv_customer_revenue;
-- REFRESH MATERIALIZED VIEW CONCURRENTLY mv_omc_aging;

-- =============================================================================
-- REGULAR VIEWS  (live, for chatbot queries)
-- =============================================================================

CREATE VIEW v_daily_sales AS
SELECT
    posting_date,
    fiscal_year,
    SUM(inv_val)                                        AS daily_inv_val,
    SUM(SUM(inv_val)) OVER (
        PARTITION BY fiscal_year ORDER BY posting_date
    )                                                   AS ytd_inv_val_cumulative
FROM sales_invoices
GROUP BY posting_date, fiscal_year;

CREATE VIEW v_receivables_aging_summary AS
SELECT
    snapshot_date,
    source,
    SUM(aging_0_30)                                     AS bucket_0_30,
    SUM(aging_31_60)                                    AS bucket_31_60,
    SUM(aging_61_90)                                    AS bucket_61_90,
    SUM(aging_91_120)                                   AS bucket_91_120,
    SUM(aging_121_plus)                                 AS bucket_121_plus,
    SUM(balance_due)                                    AS total_balance_due
FROM receivables_aging
GROUP BY snapshot_date, source;

CREATE VIEW v_omc_po_fulfilment AS
SELECT
    fiscal_year,
    omc,
    terminal,
    source,
    po_qty_q1_q2_q3                                     AS total_po_qty,
    q1_q2_q3_del_qty                                    AS delivered_qty,
    bal_qty                                             AS balance_qty,
    ROUND(
        CASE WHEN po_qty_q1_q2_q3 <> 0
             THEN (q1_q2_q3_del_qty / po_qty_q1_q2_q3) * 100
             ELSE 0 END, 2
    )                                                   AS fulfilment_pct
FROM omc_po_tracking;
