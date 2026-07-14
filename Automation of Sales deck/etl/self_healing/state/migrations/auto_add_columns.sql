-- 2026-07-02  new column '#REF!' (empty) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "ref" TEXT;
-- 2026-07-02  new column '#REF!' (empty) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "ref" TEXT;
-- 2026-07-02  new column '#REF!' (empty) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "ref" TEXT;
-- 2026-07-07  new column 'Day' (integer) on omc_sales
ALTER TABLE omc_sales ADD COLUMN IF NOT EXISTS "day" BIGINT;
-- 2026-07-07  new column 'C000004' (text) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "c000004" TEXT;
-- 2026-07-07  new column 'AJIJ REHMAN' (text) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "ajij_rehman" TEXT;
-- 2026-07-07  new column '-409.7' (numeric) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "409_7" NUMERIC;
-- 2026-07-07  new column '0.7' (numeric) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "0_7" NUMERIC;
-- 2026-07-07  new column '-410.4' (numeric) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "410_4" NUMERIC;
-- 2026-07-07  new column 'Other' (text) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "other" TEXT;
-- 2026-07-07  new column 'DDGS & DWGS' (text) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "ddgs_dwgs" TEXT;
-- 2026-07-07  new column '-4.0969999999999996e-05' (numeric) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "4_0969999999999996e_05" NUMERIC;
-- 2026-07-07  new column 'C000003' (text) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "c000003" TEXT;
-- 2026-07-07  new column 'Aditya M Darbar' (text) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "aditya_m_darbar" TEXT;
-- 2026-07-07  new column 'Other' (text) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "other" TEXT;
-- 2026-07-07  new column 'DDGS & DWGS' (text) on other_pending
ALTER TABLE other_pending ADD COLUMN IF NOT EXISTS "ddgs_dwgs" TEXT;
