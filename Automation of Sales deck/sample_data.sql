-- =============================================================================
-- SAMPLE DATA  (optional) — populate the dashboard for a demo / smoke test.
--
-- Loads a small, representative slice of FY 2026-27 so every panel shows real
-- numbers without needing the Excel workbook. The June daily figures are chosen
-- to match the reference report (1.85 / 5.32 / 0.02 / 4.67 / 1.59 Cr).
--
-- Run AFTER sales_dashboard_schema.sql (and seed_named_queries.sql):
--     psql salesdb -f sample_data.sql
--
-- Idempotent-ish: it deletes the FY 2026-27 sample rows it owns first.
-- =============================================================================

BEGIN;

-- Clean prior sample rows (safe to re-run).
DELETE FROM sales_invoice_lines WHERE fiscal_year = '2026-27';
DELETE FROM sales_invoices       WHERE fiscal_year = '2026-27';
DELETE FROM omc_sales            WHERE fiscal_year = '2026-27';
DELETE FROM omc_po_tracking      WHERE fiscal_year = '2026-27';
DELETE FROM receivables_aging    WHERE source IN ('DDGS & DWGS', 'Scrap sales', 'CO2', 'Other sales');

-- ---------------------------------------------------------------------------
-- Customers
-- ---------------------------------------------------------------------------
INSERT INTO customers (customer_code, customer_name, state, is_omc) VALUES
    ('C001', 'Golden Feeds -Dr',  'Tamil Nadu', FALSE),
    ('C002', 'Sunrise Traders',   'Kerala',     FALSE),
    ('BPCL', 'BPCL',              'Maharashtra', TRUE),
    ('HPCL', 'HPCL',              'Maharashtra', TRUE),
    ('IOCL', 'IOCL',              'Maharashtra', TRUE)
ON CONFLICT (customer_code) DO NOTHING;

-- ---------------------------------------------------------------------------
-- Sales invoices (header)   — inv_val drives the daily / 5-day trend
-- ---------------------------------------------------------------------------
INSERT INTO sales_invoices (id, invoice_number, customer_code, customer_name,
                            posting_date, fiscal_year, terminal, inv_val) VALUES
    (9001, 'INV-26-0001', 'C001', 'Golden Feeds -Dr', '2026-04-10', '2026-27', 'Kanur',  152000000),
    (9002, 'INV-26-0002', 'C002', 'Sunrise Traders',  '2026-04-22', '2026-27', 'Cochin', 145000000),
    (9003, 'INV-26-0003', 'C001', 'Golden Feeds -Dr', '2026-05-12', '2026-27', 'Kanur',  210000000),
    (9004, 'INV-26-0004', 'C002', 'Sunrise Traders',  '2026-05-26', '2026-27', 'Cochin', 175000000),
    (9005, 'INV-26-0005', 'C001', 'Golden Feeds -Dr', '2026-06-05', '2026-27', 'Kanur',   18500000),
    (9006, 'INV-26-0006', 'C002', 'Sunrise Traders',  '2026-06-06', '2026-27', 'Cochin',  53200000),
    (9007, 'INV-26-0007', 'C001', 'Golden Feeds -Dr', '2026-06-07', '2026-27', 'Kanur',     200000),
    (9008, 'INV-26-0008', 'C002', 'Sunrise Traders',  '2026-06-08', '2026-27', 'Cochin',  46700000),
    (9009, 'INV-26-0009', 'C001', 'Golden Feeds -Dr', '2026-06-09', '2026-27', 'Kanur',   15900000);

-- ---------------------------------------------------------------------------
-- Sales invoice lines   — product split drives the Daily / Product MTD-YTD panels
-- ---------------------------------------------------------------------------
INSERT INTO sales_invoice_lines (invoice_id, fiscal_year, item_group_name, quantity, taxable_amount) VALUES
    -- Apr
    (9001, '2026-27', 'Ethanol', 1800, 120000000),
    (9001, '2026-27', 'DDGS',     900,  22000000),
    (9001, '2026-27', 'DWGS',     400,  10000000),
    (9002, '2026-27', 'Ethanol', 1500, 100000000),
    (9002, '2026-27', 'CO2',      300,   8000000),
    (9002, '2026-27', 'Service',   10,  37000000),
    -- May
    (9003, '2026-27', 'Ethanol', 2400, 160000000),
    (9003, '2026-27', 'DDGS',    1100,  30000000),
    (9003, '2026-27', 'DWGS',     600,  20000000),
    (9004, '2026-27', 'Ethanol', 1900, 130000000),
    (9004, '2026-27', 'Scraps',   200,   5000000),
    (9004, '2026-27', 'Service',   12,  40000000),
    -- Jun 05-08 (single Ethanol line each, sized to match the trend)
    (9005, '2026-27', 'Ethanol',  280,  18500000),
    (9006, '2026-27', 'Ethanol',  800,  50000000),
    (9006, '2026-27', 'DDGS',     120,   3200000),
    (9007, '2026-27', 'Service',    1,    200000),
    (9008, '2026-27', 'Ethanol',  700,  44000000),
    (9008, '2026-27', 'DWGS',      90,   2700000),
    -- Jun 09 — matches the report: Ethanol 1.41, DDGS 0.11, DWGS 0.03, Service 0.05 (= 1.59 Cr)
    (9009, '2026-27', 'Ethanol',  210,  14000000),
    (9009, '2026-27', 'DDGS',      40,   1100000),
    (9009, '2026-27', 'DWGS',      12,    300000),
    (9009, '2026-27', 'Service',    1,    500000);

-- ---------------------------------------------------------------------------
-- OMC sales   — drives Payment Pending + Transport panels
-- ---------------------------------------------------------------------------
INSERT INTO omc_sales (omc, customer_name, posting_date, invoice_number, fiscal_year,
                       item_group_name, quantity, document_total, ageing_bucket,
                       payment_status, paid_amount) VALUES
    ('BPCL', 'BPCL', '2026-06-02', 'OMC-26-001', '2026-27', 'Ethanol',  120, 360000000, '0-30',  'Paid',       360000000),
    ('BPCL', 'BPCL', '2026-06-04', 'OMC-26-002', '2026-27', 'Ethanol',   80, 125000000, '31-60', 'In-Transit',  92500000),
    ('BPCL', 'BPCL', '2026-06-06', 'OMC-26-003', '2026-27', 'Ethanol',   40,  62000000, '61-90', 'At-Gate',     56000000),
    ('HPCL', 'HPCL', '2026-06-03', 'OMC-26-004', '2026-27', 'Ethanol',  100, 110000000, '0-30',  'Paid',       104000000),
    ('HPCL', 'HPCL', '2026-06-05', 'OMC-26-005', '2026-27', 'Ethanol',   40,  62000000, '31-60', 'In-Transit',  56700000),
    ('IOCL', 'IOCL', '2026-06-04', 'OMC-26-006', '2026-27', 'Ethanol',   40,  61500000, '0-30',  'At-Gate',     55350000),
    ('IOCL', 'IOCL', '2026-06-07', 'OMC-26-007', '2026-27', 'Ethanol',   20,  40000000, '61-90', 'Delivered',   30600000);

-- ---------------------------------------------------------------------------
-- OMC PO tracking   — drives the cylinders / pie / big PO table  (qty in KL)
-- ---------------------------------------------------------------------------
INSERT INTO omc_po_tracking (fiscal_year, source, omc, terminal,
                             po_qty_q1, po_qty_q2, po_qty_q3, may_qty, jun_qty,
                             q1_q2_q3_del_qty, po_qty_q1_q2_q3, bal_qty) VALUES
    ('2026-27', 'Maize', 'BPCL', 'Cochin',     -2106,     0, -2064, 1360, 320,  3760, -4170, -410),
    ('2026-27', 'Maize', 'HPCL', 'Cochin',      -741,     0, -1868,  760, 360,  1840, -2609, -769),
    ('2026-27', 'Maize', 'IOCL', 'Cochin-4222', -2621, -2397, -2365, 1080, 480,  6555, -7383, -828),
    ('2026-27', 'Rice',  'BPCL', 'Cochin',      -1413,     0, -1384,  400,   0,  1760, -2797, -1037),
    ('2026-27', 'Rice',  'HPCL', 'Karur',        -701, -3185, -1809, 1280, 560,  4560, -5695, -1135),
    ('2026-27', 'Rice',  'IOCL', 'Chennai',      -520,     0,     0,    0,   0,   520,  -520,     0);

-- ---------------------------------------------------------------------------
-- Receivables aging snapshot   — drives OMC Pending Details panel  (INR)
-- ---------------------------------------------------------------------------
INSERT INTO receivables_aging (snapshot_date, customer_name, source, balance_due,
                               aging_0_30, aging_31_60, aging_61_90, aging_91_120, aging_121_plus) VALUES
    (CURRENT_DATE, 'Golden Feeds -Dr', 'DDGS & DWGS',  3500000,  4400000,  300000,  700000,        0,  -1900000),
    (CURRENT_DATE, 'Sunrise Traders',  'Scrap sales',   400000,        0,       0,       0,   400000,         0),
    (CURRENT_DATE, 'Golden Feeds -Dr', 'CO2',           880000,  5500000,  500000,  400000,        0,   2400000),
    (CURRENT_DATE, 'Sunrise Traders',  'Other sales',   100000,   200000,       0,       0,   100000,   -200000);

-- ---------------------------------------------------------------------------
-- Keep the serial sequence ahead of the explicit ids we inserted.
-- ---------------------------------------------------------------------------
SELECT setval(pg_get_serial_sequence('sales_invoices', 'id'),
              GREATEST((SELECT MAX(id) FROM sales_invoices), 1));

COMMIT;

-- Refresh the materialised views the dashboard reads from (non-concurrent is
-- fine right after a load).
REFRESH MATERIALIZED VIEW mv_monthly_sales;
REFRESH MATERIALIZED VIEW mv_customer_revenue;
REFRESH MATERIALIZED VIEW mv_omc_aging;
