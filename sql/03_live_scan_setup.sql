-- =====================================================================
-- RegGuard — enable LIVE AWS scanning from Streamlit in Snowflake
-- Creates a network rule (AWS API endpoints) + external access integration
-- so the app's boto3 calls can reach AWS. Run as ACCOUNTADMIN.
-- Endpoints below cover ap-southeast-1 + global (IAM/STS/S3). Add more
-- regional hosts if you scan accounts in other regions.
-- =====================================================================

USE SCHEMA REGGUARD.APP;

CREATE OR REPLACE NETWORK RULE AWS_API_RULE
  MODE = EGRESS
  TYPE = HOST_PORT
  VALUE_LIST = (
    'sts.amazonaws.com',
    'sts.ap-southeast-1.amazonaws.com',
    'iam.amazonaws.com',
    's3.amazonaws.com',
    's3.ap-southeast-1.amazonaws.com',
    'ec2.ap-southeast-1.amazonaws.com',
    'cloudtrail.ap-southeast-1.amazonaws.com',
    'guardduty.ap-southeast-1.amazonaws.com',
    'securityhub.ap-southeast-1.amazonaws.com',
    'config.ap-southeast-1.amazonaws.com',
    'inspector2.ap-southeast-1.amazonaws.com',
    'logs.ap-southeast-1.amazonaws.com'
  );

CREATE OR REPLACE EXTERNAL ACCESS INTEGRATION AWS_ACCESS_INTEGRATION
  ALLOWED_NETWORK_RULES = (AWS_API_RULE)
  ENABLED = TRUE;

GRANT USAGE ON INTEGRATION AWS_ACCESS_INTEGRATION TO ROLE ACCOUNTADMIN;

-- Attach to the Streamlit app so its boto3 calls are allowed out.
ALTER STREAMLIT REGGUARD.APP.REGGUARD_APP
  SET EXTERNAL_ACCESS_INTEGRATIONS = (AWS_ACCESS_INTEGRATION);
