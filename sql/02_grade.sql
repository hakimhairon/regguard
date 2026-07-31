-- =====================================================================
-- RegGuard — Grading & remediation with Snowflake Cortex
-- Run AFTER load_to_snowflake.py has populated REGULATION + CONTROLS.
-- Produces the RESULTS table: verdict + justification + remediation,
-- grounded in the actual RMiT paragraph text.
-- =====================================================================

USE WAREHOUSE REGGUARD_WH;
USE SCHEMA    REGGUARD.APP;

-- Pick a model available in your region. mistral-large2 and llama3.1-70b
-- are good defaults. Change once here if needed.
SET model = 'mistral-large2';

-- ---------------------------------------------------------------------
-- 1. Grade every control against its mapped RMiT paragraph.
--    One Cortex call per control returns strict JSON we parse into columns.
-- ---------------------------------------------------------------------
TRUNCATE TABLE IF EXISTS RESULTS;

INSERT INTO RESULTS (control_id, rmit_para, verdict, justification, remediation)
WITH raw AS (
  SELECT
    c.control_id,
    c.rmit_para,
    SNOWFLAKE.CORTEX.COMPLETE(
      $model,
      CONCAT(
        'You are a Bank Negara Malaysia RMiT compliance auditor. ',
        'Assess ONE control against the regulation text. ',
        'Respond with STRICT JSON only, no prose, with keys ',
        '"verdict","justification","remediation". ',
        'verdict must be exactly one of: Compliant, Gap, Needs-review. ',
        'justification: one sentence, quote a short phrase from the clause. ',
        'remediation: one concrete AWS action to close the gap (empty string if Compliant). ',
        '\n\n--- REGULATION ', c.rmit_para, ' (', r.section, ') ---\n', r.para_text,
        '\n\n--- CLOUD FINDING ---\n', c.title, ': ', c.evidence,
        '\n\n--- RAW SCAN STATUS ---\n', c.status_raw
      )
    ) AS out
  FROM CONTROLS c
  JOIN REGULATION r ON r.para_id = c.rmit_para
),
graded AS (
  -- Strip any ```json ... ``` fences by extracting the {...} object.
  SELECT control_id, rmit_para,
         TRY_PARSE_JSON(REGEXP_SUBSTR(out, '\\{.*\\}', 1, 1, 's')) AS j
  FROM raw
)
SELECT
  control_id,
  rmit_para,
  COALESCE(j:verdict::string,       'Needs-review')                     AS verdict,
  COALESCE(j:justification::string, 'Could not parse model output.')    AS justification,
  COALESCE(j:remediation::string,   '')                                 AS remediation
FROM graded;

-- ---------------------------------------------------------------------
-- 2. Compliance score (for the dashboard)
-- ---------------------------------------------------------------------
SELECT
  COUNT(*)                                                        AS total_controls,
  COUNT_IF(verdict = 'Compliant')                                 AS compliant,
  COUNT_IF(verdict = 'Gap')                                       AS gaps,
  COUNT_IF(verdict = 'Needs-review')                              AS needs_review,
  ROUND(100.0 * COUNT_IF(verdict = 'Compliant') / COUNT(*), 0)    AS compliance_pct
FROM RESULTS;

-- ---------------------------------------------------------------------
-- 3. Gap list with citations (what the auditor sees)
-- ---------------------------------------------------------------------
SELECT res.rmit_para, res.verdict, res.justification, res.remediation,
       reg.section, reg.page_no
FROM RESULTS res
JOIN REGULATION reg ON reg.para_id = res.rmit_para
WHERE res.verdict <> 'Compliant'
ORDER BY res.rmit_para;

-- ---------------------------------------------------------------------
-- 4. Cortex Search sanity check — semantic retrieval over the regulation.
--    Used by the chat feature to ground natural-language answers.
-- ---------------------------------------------------------------------
SELECT PARSE_JSON(
  SNOWFLAKE.CORTEX.SEARCH_PREVIEW(
    'REGGUARD.APP.REG_SEARCH',
    '{ "query": "multi-factor authentication for critical systems",
       "columns": ["para_id","section","para_text"],
       "limit": 3 }'
  )
)['results'] AS hits;
