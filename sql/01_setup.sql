-- =====================================================================
-- RegGuard — Snowflake setup
-- RMiT §10 (Technology Operations Mgmt) & §11 (Cybersecurity Mgmt)
-- AWS compliance copilot: Cortex Search + Cortex LLM + Streamlit
-- Run top to bottom with a role that can create DB/WH/Cortex Search
-- (ACCOUNTADMIN, or a role with the needed CREATE privileges).
-- =====================================================================

-- ---------------------------------------------------------------------
-- 0. Sanity check: is Cortex available in this region?
--    If this returns text, you're good. If it errors, enable cross-region
--    inference or use a region where Cortex LLM functions are supported.
-- ---------------------------------------------------------------------
-- SELECT SNOWFLAKE.CORTEX.COMPLETE('mistral-large2', 'Reply with the word OK.');

-- ---------------------------------------------------------------------
-- 1. Compute (small + auto-suspend to protect credits)
-- ---------------------------------------------------------------------
CREATE WAREHOUSE IF NOT EXISTS REGGUARD_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND   = 60
  AUTO_RESUME    = TRUE
  INITIALLY_SUSPENDED = TRUE;

-- ---------------------------------------------------------------------
-- 2. Credit guardrail — hard cap so you can't burn through your $400
-- ---------------------------------------------------------------------
CREATE RESOURCE MONITOR IF NOT EXISTS REGGUARD_MON
  WITH CREDIT_QUOTA = 50
  FREQUENCY = MONTHLY
  START_TIMESTAMP = IMMEDIATELY
  TRIGGERS
    ON 75  PERCENT DO NOTIFY
    ON 90  PERCENT DO NOTIFY
    ON 100 PERCENT DO SUSPEND;

ALTER WAREHOUSE REGGUARD_WH SET RESOURCE_MONITOR = REGGUARD_MON;

-- ---------------------------------------------------------------------
-- 3. Container
-- ---------------------------------------------------------------------
CREATE DATABASE IF NOT EXISTS REGGUARD;
CREATE SCHEMA   IF NOT EXISTS REGGUARD.APP;

USE WAREHOUSE REGGUARD_WH;
USE SCHEMA    REGGUARD.APP;

-- ---------------------------------------------------------------------
-- 4. Stage for the RMiT PDF (optional: in-Snowflake parsing)
-- ---------------------------------------------------------------------
CREATE STAGE IF NOT EXISTS REG_DOCS
  DIRECTORY  = (ENABLE = TRUE)
  ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE');

-- ---------------------------------------------------------------------
-- 5. REGULATION — one row per RMiT paragraph (§10 / §11)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS REGULATION (
  para_id    STRING,   -- 'S 10.55', 'S 11.9'
  clause     STRING,   -- '10' or '11'
  section    STRING,   -- 'Access Control', 'Cybersecurity Operations'
  para_text  STRING,   -- full paragraph text
  page_no    INT
);

-- ---------------------------------------------------------------------
-- 6. CONTROLS — one row per AWS check result (evidence from the scan)
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS CONTROLS (
  control_id   STRING,  -- 'MFA_ENABLED'
  rmit_para    STRING,  -- 'S 10.55'
  title        STRING,  -- 'MFA for critical systems'
  status_raw   STRING,  -- 'PASS' / 'FAIL' from the scan
  evidence     STRING,  -- '3 of 8 IAM users lack MFA'
  scanned_at   TIMESTAMP_NTZ
);

-- ---------------------------------------------------------------------
-- 7. RESULTS — graded output written by the Cortex LLM step
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS RESULTS (
  control_id     STRING,
  rmit_para      STRING,
  verdict        STRING,   -- Compliant / Gap / Needs-review
  justification  STRING,   -- one line, quotes the clause
  remediation    STRING,   -- agentic fix plan
  graded_at      TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- ---------------------------------------------------------------------
-- 8. Cortex Search over the regulation text (semantic retrieval)
--    Rebuilds automatically as REGULATION changes (TARGET_LAG).
-- ---------------------------------------------------------------------
CREATE OR REPLACE CORTEX SEARCH SERVICE REG_SEARCH
  ON para_text
  ATTRIBUTES para_id, clause, section
  WAREHOUSE   = REGGUARD_WH
  TARGET_LAG  = '1 hour'
  AS (
    SELECT para_id, clause, section, para_text
    FROM REGGUARD.APP.REGULATION
  );

-- ---------------------------------------------------------------------
-- 9. Role + grants (least-privilege app role)
-- ---------------------------------------------------------------------
CREATE ROLE IF NOT EXISTS REGGUARD_ROLE;

GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE REGGUARD_ROLE;
GRANT USAGE ON WAREHOUSE REGGUARD_WH TO ROLE REGGUARD_ROLE;
GRANT USAGE ON DATABASE  REGGUARD    TO ROLE REGGUARD_ROLE;
GRANT USAGE ON SCHEMA    REGGUARD.APP TO ROLE REGGUARD_ROLE;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA REGGUARD.APP TO ROLE REGGUARD_ROLE;
GRANT SELECT, INSERT, UPDATE, DELETE ON FUTURE TABLES IN SCHEMA REGGUARD.APP TO ROLE REGGUARD_ROLE;
GRANT USAGE ON CORTEX SEARCH SERVICE REG_SEARCH TO ROLE REGGUARD_ROLE;
GRANT READ, WRITE ON STAGE REG_DOCS TO ROLE REGGUARD_ROLE;

-- Grant the role to yourself (replace with your user) so you can test:
-- GRANT ROLE REGGUARD_ROLE TO USER <YOUR_USER>;

-- Done. Next: load REGULATION + CONTROLS (see load/load_to_snowflake.py),
-- then run sql/02_grade.sql to grade, then deploy the Streamlit app.
