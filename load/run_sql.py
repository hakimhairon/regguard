#!/usr/bin/env python3
"""
run_sql.py — Execute a .sql file against Snowflake (multi-statement).

Uses the same .env credentials as load_to_snowflake.py. Handles the
`SET var = ...;` session variables used in 02_grade.sql.

Usage:
    python run_sql.py ../sql/01_setup.sql
    python run_sql.py ../sql/02_grade.sql --role ACCOUNTADMIN
    python run_sql.py --check          # just verify connectivity + Cortex
"""

import argparse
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
    pass


def connect(role=None):
    for k in ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER"):
        if not os.getenv(k):
            sys.exit(f"Missing env var {k} (see load/.env.example)")
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        password=os.getenv("SNOWFLAKE_PASSWORD"),
        authenticator=os.getenv("SNOWFLAKE_AUTHENTICATOR", "snowflake"),
        role=role or os.getenv("SNOWFLAKE_ROLE", "ACCOUNTADMIN"),
        warehouse=os.getenv("SNOWFLAKE_WAREHOUSE", "REGGUARD_WH"),
    )


def _split_statements(sql):
    """Split into executable statements, dropping full-line comments and blanks."""
    cleaned = []
    for line in sql.splitlines():
        stripped = line.strip()
        if stripped.startswith("--") or not stripped:
            continue
        cleaned.append(line)
    text = "\n".join(cleaned)
    stmts = [s.strip() for s in text.split(";")]
    return [s for s in stmts if s]


def run_file(conn, path):
    print(f"\n=== Executing {os.path.basename(path)} ===")
    cur = conn.cursor()
    for stmt in _split_statements(open(path).read()):
        cur.execute(stmt)
        label = " ".join(stmt.split()[:6])
        if cur.description:
            rows = cur.fetchall()
            cols = [c[0] for c in cur.description]
            if rows and not (len(rows) == 1 and str(rows[0][0]).startswith("Statement executed")):
                print(f"\n[{label} ...]")
                print(" | ".join(cols))
                for r in rows[:20]:
                    print(" | ".join(str(x)[:80] for x in r))
        else:
            print(f"ok: {label} ...")
    print(f"--- done: {os.path.basename(path)} ---")


def check(conn):
    cur = conn.cursor()
    cur.execute("SELECT CURRENT_ACCOUNT(), CURRENT_ROLE(), CURRENT_REGION()")
    acct, role, region = cur.fetchone()
    print(f"Connected. account={acct} role={role} region={region}")
    try:
        cur.execute("SELECT SNOWFLAKE.CORTEX.COMPLETE('mistral-large2', 'Reply with OK only.')")
        print("Cortex COMPLETE:", cur.fetchone()[0].strip()[:40])
    except Exception as e:
        print("Cortex COMPLETE FAILED:", str(e)[:200])
        print(">> mistral-large2 may not be enabled in this region. "
              "Try llama3.1-70b or enable cross-region inference.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sql_file", nargs="?", help="Path to .sql file")
    ap.add_argument("--role", help="Override role for this run")
    ap.add_argument("--check", action="store_true", help="Only test connectivity + Cortex")
    args = ap.parse_args()

    conn = connect(args.role)
    try:
        if args.check or not args.sql_file:
            check(conn)
        else:
            run_file(conn, args.sql_file)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
