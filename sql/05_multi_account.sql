-- =====================================================================
-- RegGuard — multi-account tagging
-- Adds registry account id/label to history so the Overview can aggregate
-- the latest run per account.
-- Run once: python load/run_sql.py sql/05_multi_account.sql
-- =====================================================================
USE SCHEMA REGGUARD.APP;

ALTER TABLE SCAN_RUNS  ADD COLUMN IF NOT EXISTS acct_id STRING;
ALTER TABLE SCAN_RUNS  ADD COLUMN IF NOT EXISTS acct_label STRING;
ALTER TABLE SCAN_ITEMS ADD COLUMN IF NOT EXISTS acct_id STRING;
ALTER TABLE SCAN_ITEMS ADD COLUMN IF NOT EXISTS acct_label STRING;
