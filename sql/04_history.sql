-- =====================================================================
-- RegGuard — scan history
-- Every scan/grade is snapshotted here so past runs can be reviewed.
-- Run once: python load/run_sql.py sql/04_history.sql
-- =====================================================================

USE SCHEMA REGGUARD.APP;

CREATE TABLE IF NOT EXISTS SCAN_RUNS (
  scan_id     STRING,
  scanned_at  TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
  account_id  STRING,
  region      STRING,
  source      STRING,          -- 'live' | 'manual' | 'synthetic'
  total       INT,
  compliant   INT,
  gaps        INT,
  review      INT,
  pct         INT
);

CREATE TABLE IF NOT EXISTS SCAN_ITEMS (
  scan_id       STRING,
  rmit_para     STRING,
  control_id    STRING,
  title         STRING,
  status_raw    STRING,
  verdict       STRING,
  justification STRING,
  remediation   STRING,
  evidence      STRING
);

GRANT SELECT, INSERT, UPDATE, DELETE ON SCAN_RUNS  TO ROLE REGGUARD_ROLE;
GRANT SELECT, INSERT, UPDATE, DELETE ON SCAN_ITEMS TO ROLE REGGUARD_ROLE;
