-- 2026-06-17  new column 'Rebate Scheme Code' (integer) on sales_invoices
ALTER TABLE sales_invoices ADD COLUMN IF NOT EXISTS "rebate_scheme_code" BIGINT;
