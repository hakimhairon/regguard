#!/usr/bin/env python3
"""
load_to_snowflake.py — Load REGULATION and CONTROLS into Snowflake.

Reads:
  ../ingest/regulation.json   (from parse_rmit.py)
  ../scan/controls.json       (from aws_control_scan.py)

Writes to REGGUARD.APP.REGULATION and REGGUARD.APP.CONTROLS (truncate + insert).

Credentials come from environment / .env (see .env.example). Never hard-code them.

Usage:
    python load_to_snowflake.py
    python load_to_snowflake.py --regulation ../ingest/regulation.json --controls ../scan/controls.json
"""

import argparse
import json
import os
import sys

try:
    import snowflake.connector
except ImportError:
    sys.exit("Missing dependency: pip install snowflake-connector-python")

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv is optional; env vars may be set another way


def connect():
    required = ["SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER"]
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        sys.exit(f"Missing env vars: {', '.join(missing)} (see .env.example)")

    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        password=os.getenv("SNOWFLAKE_PASSWORD"),
        authenticator=os.getenv("SNOWFLAKE_AUTHENTICATOR", "snowflake"),
        role=os.getenv("SNOWFLAKE_ROLE", "REGGUARD_ROLE"),
        warehouse=os.getenv("SNOWFLAKE_WAREHOUSE", "REGGUARD_WH"),
        database=os.getenv("SNOWFLAKE_DATABASE", "REGGUARD"),
        schema=os.getenv("SNOWFLAKE_SCHEMA", "APP"),
    )


def load_regulation(cur, path):
    rows = json.load(open(path))
    cur.execute("TRUNCATE TABLE IF EXISTS REGULATION")
    cur.executemany(
        "INSERT INTO REGULATION (para_id, clause, section, para_text, page_no) "
        "VALUES (%(para_id)s, %(clause)s, %(section)s, %(para_text)s, %(page_no)s)",
        rows,
    )
    return len(rows)


def load_controls(cur, path):
    rows = json.load(open(path))
    cur.execute("TRUNCATE TABLE IF EXISTS CONTROLS")
    cur.executemany(
        "INSERT INTO CONTROLS (control_id, rmit_para, title, status_raw, evidence, scanned_at) "
        "VALUES (%(control_id)s, %(rmit_para)s, %(title)s, %(status_raw)s, %(evidence)s, %(scanned_at)s)",
        rows,
    )
    return len(rows)


def refresh_search_service(cur):
    """Recreate the Cortex Search service so it indexes the freshly loaded rows.
    (A service created before data exists would index 0 rows.)"""
    try:
        cur.execute("""
            CREATE OR REPLACE CORTEX SEARCH SERVICE REG_SEARCH
              ON para_text ATTRIBUTES para_id, clause, section
              WAREHOUSE = REGGUARD_WH TARGET_LAG = '1 hour'
              AS (SELECT para_id, clause, section, para_text FROM REGGUARD.APP.REGULATION)
        """)
        return True
    except Exception as e:
        print(f"WARN: could not refresh Cortex Search service ({str(e)[:120]}). "
              "Recreate it manually after loading if search returns no hits.")
        return False


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description="Load RegGuard data into Snowflake.")
    ap.add_argument("--regulation", default=os.path.join(here, "..", "ingest", "regulation.json"))
    ap.add_argument("--controls", default=os.path.join(here, "..", "scan", "controls.json"))
    args = ap.parse_args()

    conn = connect()
    try:
        cur = conn.cursor()
        n_reg = load_regulation(cur, args.regulation)
        n_ctl = load_controls(cur, args.controls)
        refreshed = refresh_search_service(cur)
        conn.commit()
        print(f"Loaded {n_reg} regulation paragraphs and {n_ctl} controls into Snowflake.")
        if refreshed:
            print("Cortex Search service REG_SEARCH refreshed with current data.")
        print("Next: run sql/02_grade.sql to grade with Cortex, then deploy the Streamlit app.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
