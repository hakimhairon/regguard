"""
Cortx API — FastAPI backend for the React dashboard.

Serves compliance data from Snowflake and runs Cortex grading / chat / live AWS
scan. Credentials come from ../../load/.env (same file the loader uses).

Run:
    cd regguard
    ./.venv/bin/uvicorn web.backend.main:app --reload --port 8000
"""

import json
import os
import sys
import uuid
import datetime

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# reuse the shared live-scan logic
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "scan"))
from live_scan import build_snapshot_from_keys, run_control_checks, validate_credentials  # noqa: E402

from dotenv import load_dotenv
load_dotenv(os.path.join(HERE, "..", "..", "load", ".env"))
import snowflake.connector  # noqa: E402

MODEL = "mistral-large2"

app = FastAPI(title="Cortx API")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)


def connect():
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"], user=os.environ["SNOWFLAKE_USER"],
        password=os.getenv("SNOWFLAKE_PASSWORD"),
        authenticator=os.getenv("SNOWFLAKE_AUTHENTICATOR", "snowflake"),
        role=os.getenv("SNOWFLAKE_ROLE", "ACCOUNTADMIN"),
        warehouse=os.getenv("SNOWFLAKE_WAREHOUSE", "REGGUARD_WH"),
        database="REGGUARD", schema="APP")


def query(sql, params=None):
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute(sql, params or [])
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    finally:
        conn.close()


GRADE_SQL = f"""
INSERT INTO RESULTS (control_id, rmit_para, verdict, justification, remediation)
WITH raw AS (
  SELECT c.control_id, c.rmit_para,
    SNOWFLAKE.CORTEX.COMPLETE('{MODEL}', CONCAT(
      'You are a Bank Negara Malaysia RMiT compliance auditor. ',
      'Assess ONE control against the regulation text. ',
      'Respond with STRICT JSON only with keys "verdict","justification","remediation". ',
      'verdict is exactly one of: Compliant, Gap, Needs-review. ',
      'justification: one sentence quoting a short phrase from the clause. ',
      'remediation: one concrete AWS action (empty if Compliant). ',
      '\n--- REGULATION ', c.rmit_para, ' (', r.section, ') ---\n', r.para_text,
      '\n--- CLOUD FINDING ---\n', c.title, ': ', c.evidence,
      '\n--- RAW SCAN STATUS ---\n', c.status_raw)) AS out
  FROM CONTROLS c JOIN REGULATION r ON r.para_id = c.rmit_para
),
graded AS (
  SELECT control_id, rmit_para,
         TRY_PARSE_JSON(REGEXP_SUBSTR(out, '\\\\{{.*\\\\}}', 1, 1, 's')) AS j
  FROM raw
)
SELECT control_id, rmit_para,
  COALESCE(j:verdict::string,'Needs-review'),
  COALESCE(j:justification::string,'Could not parse model output.'),
  COALESCE(j:remediation::string,'')
FROM graded
"""


def grade(conn):
    cur = conn.cursor()
    cur.execute("TRUNCATE TABLE IF EXISTS RESULTS")
    cur.execute(GRADE_SQL)
    conn.commit()


def snapshot_history(conn, source, account_id=None, region=None, acct_id=None, acct_label=None):
    """Save the current CONTROLS+RESULTS as a reviewable historical run."""
    sid = uuid.uuid4().hex[:12]
    cur = conn.cursor()
    cur.execute("""SELECT COUNT(*), COUNT_IF(verdict='Compliant'), COUNT_IF(verdict='Gap'),
                          COUNT_IF(verdict='Needs-review'),
                          ROUND(100.0*COUNT_IF(verdict='Compliant')/NULLIF(COUNT(*),0),0)
                   FROM RESULTS""")
    total, comp, gaps, review, pct = cur.fetchone()
    cur.execute("""INSERT INTO SCAN_RUNS
        (scan_id, scanned_at, account_id, region, source, total, compliant, gaps, review, pct, acct_id, acct_label)
        VALUES (%s, CURRENT_TIMESTAMP(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                [sid, account_id, region, source, total, comp, gaps, review, int(pct or 0), acct_id, acct_label])
    cur.execute("""INSERT INTO SCAN_ITEMS
        (scan_id, rmit_para, control_id, title, status_raw, verdict, justification, remediation, evidence, acct_id, acct_label)
        SELECT %s, c.rmit_para, c.control_id, c.title, c.status_raw,
               r.verdict, r.justification, r.remediation, c.evidence, %s, %s
        FROM CONTROLS c JOIN RESULTS r ON r.control_id = c.control_id""", [sid, acct_id, acct_label])
    conn.commit()
    return sid


# ---------------------------------------------------------------------
# Latest run per account (the basis for the aggregated Overview).
LATEST_CTE = """
WITH latest AS (
  SELECT acct_id, MAX(scanned_at) mx FROM SCAN_RUNS
  WHERE acct_id IS NOT NULL GROUP BY acct_id
),
lr AS (
  SELECT r.scan_id, r.acct_label
  FROM SCAN_RUNS r JOIN latest l ON r.acct_id = l.acct_id AND r.scanned_at = l.mx
)
"""


@app.get("/api/score")
def score():
    rows = query(f"""
        WITH latest AS (
          SELECT acct_id, MAX(scanned_at) mx FROM SCAN_RUNS
          WHERE acct_id IS NOT NULL GROUP BY acct_id
        ),
        runs AS (
          SELECT r.* FROM SCAN_RUNS r JOIN latest l ON r.acct_id=l.acct_id AND r.scanned_at=l.mx
        )
        SELECT COALESCE(SUM(total),0) TOTAL, COALESCE(SUM(compliant),0) COMPLIANT,
               COALESCE(SUM(gaps),0) GAPS, COALESCE(SUM(review),0) REVIEW,
               COALESCE(ROUND(100.0*SUM(compliant)/NULLIF(SUM(total),0),0),0) PCT,
               COUNT(*) ACCOUNTS
        FROM runs""")
    return rows[0] if rows else {"TOTAL": 0}


@app.get("/api/by-account")
def by_account():
    """Latest run per account, broken down by verdict — powers Overview charts."""
    return query("""
        WITH latest AS (
          SELECT acct_id, MAX(scanned_at) mx FROM SCAN_RUNS
          WHERE acct_id IS NOT NULL GROUP BY acct_id
        )
        SELECT r.acct_label AS LABEL, r.pct AS PCT, r.total AS TOTAL,
               r.compliant AS COMPLIANT, r.gaps AS GAPS, r.review AS REVIEW
        FROM SCAN_RUNS r JOIN latest l ON r.acct_id = l.acct_id AND r.scanned_at = l.mx
        ORDER BY r.acct_label""")


@app.get("/api/gaps")
def gaps():
    return query(f"""{LATEST_CTE}
        SELECT lr.acct_label, i.rmit_para, i.verdict, i.justification, i.remediation,
               reg.section, reg.page_no, reg.para_text
        FROM SCAN_ITEMS i JOIN lr ON i.scan_id = lr.scan_id
        JOIN REGULATION reg ON reg.para_id = i.rmit_para
        WHERE i.verdict <> 'Compliant'
        ORDER BY lr.acct_label, i.rmit_para""")


@app.get("/api/controls")
def controls():
    return query(f"""{LATEST_CTE}
        SELECT lr.acct_label, i.rmit_para, i.title, i.verdict, i.evidence, i.remediation
        FROM SCAN_ITEMS i JOIN lr ON i.scan_id = lr.scan_id
        ORDER BY lr.acct_label, i.rmit_para""")


@app.get("/api/regulation")
def regulation():
    return query("""SELECT para_id, clause, section, para_text, page_no
                    FROM REGULATION ORDER BY page_no, para_id""")


class ChatIn(BaseModel):
    question: str


@app.post("/api/chat")
def chat(body: ChatIn):
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("""SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('REGGUARD.APP.REG_SEARCH', %s)""",
                    [json.dumps({"query": body.question,
                                 "columns": ["para_id", "section", "para_text"], "limit": 4})])
        hits = json.loads(cur.fetchone()[0]).get("results", [])
        context = "\n\n".join(f"{h['para_id']} ({h['section']}): {h['para_text']}" for h in hits)
        cur.execute(f"""{LATEST_CTE}
            SELECT lr.acct_label, i.rmit_para, i.title, i.verdict, i.evidence
            FROM SCAN_ITEMS i JOIN lr ON i.scan_id = lr.scan_id""")
        findings = "\n".join(f"[{lbl}] {a} {b}: {v} — {e}" for lbl, a, b, v, e in cur.fetchall())
        prompt = ("You are Cortx, an RMiT compliance copilot. Answer using ONLY the "
                  "regulation excerpts and scan findings below. Cite paragraph numbers "
                  "(e.g. S 10.55). Be concise.\n\n"
                  f"--- REGULATION EXCERPTS ---\n{context}\n\n"
                  f"--- CURRENT SCAN FINDINGS ---\n{findings}\n\n--- QUESTION ---\n{body.question}")
        cur.execute("SELECT SNOWFLAKE.CORTEX.COMPLETE(%s,%s)", [MODEL, prompt])
        answer = cur.fetchone()[0]
        return {"answer": answer, "sources": hits}
    finally:
        conn.close()


@app.post("/api/grade")
def regrade():
    conn = connect()
    try:
        grade(conn)
        snapshot_history(conn, source="manual")
        return {"status": "ok"}
    finally:
        conn.close()


class ScanIn(BaseModel):
    access_key: str
    secret_key: str
    session_token: str | None = None
    region: str = "ap-southeast-1"


@app.post("/api/scan")
def scan(body: ScanIn):
    try:
        snap = build_snapshot_from_keys(body.access_key, body.secret_key,
                                        body.session_token or None, body.region)
        rows = run_control_checks(snap)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"AWS scan failed: {e}")
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("TRUNCATE TABLE IF EXISTS CONTROLS")
        cur.executemany(
            "INSERT INTO CONTROLS (control_id, rmit_para, title, status_raw, evidence, scanned_at) "
            "VALUES (%s,%s,%s,%s,%s,%s)", rows)
        grade(conn)
        sid = snapshot_history(conn, source="live", account_id=snap.get("account_id"),
                               region=body.region)
        return {"status": "ok", "scan_id": sid, "account_id": snap.get("account_id"),
                "region": body.region, "errors": snap.get("errors", [])}
    finally:
        conn.close()


@app.get("/api/history")
def history():
    return query("""SELECT scan_id, scanned_at, account_id, region, source,
                           total, compliant, gaps, review, pct
                    FROM SCAN_RUNS ORDER BY scanned_at DESC LIMIT 100""")


@app.get("/api/history/{scan_id}")
def history_detail(scan_id: str):
    run = query("SELECT * FROM SCAN_RUNS WHERE scan_id = %s", [scan_id])
    items = query("""SELECT rmit_para, title, status_raw, verdict, justification,
                            remediation, evidence
                     FROM SCAN_ITEMS WHERE scan_id = %s ORDER BY rmit_para""", [scan_id])
    return {"run": run[0] if run else None, "items": items}


# ---------------------------------------------------------------------
# Account registry — stored LOCALLY (gitignored). Secrets never leave this
# machine and are never written to Snowflake. Use read-only credentials.
# ---------------------------------------------------------------------
ACCOUNTS_FILE = os.path.join(HERE, "accounts.json")


def _load_accounts():
    if os.path.exists(ACCOUNTS_FILE):
        try:
            return json.load(open(ACCOUNTS_FILE))
        except Exception:
            return []
    return []


def _save_accounts(a):
    json.dump(a, open(ACCOUNTS_FILE, "w"))


def _public(a):
    return {"id": a["id"], "label": a["label"], "region": a["region"],
            "account_id": a.get("account_id"), "last_pct": a.get("last_pct"),
            "last_scanned": a.get("last_scanned")}


class AccountIn(BaseModel):
    label: str
    access_key: str
    secret_key: str
    session_token: str | None = None
    region: str = "ap-southeast-1"


@app.get("/api/accounts")
def list_accounts():
    return [_public(a) for a in _load_accounts()]


@app.post("/api/accounts")
def add_account(body: AccountIn):
    try:
        ident = validate_credentials(body.access_key, body.secret_key,
                                     body.session_token or None, body.region)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"AWS validation failed: {e}")
    accts = _load_accounts()
    acc = {"id": uuid.uuid4().hex[:8], "label": body.label,
           "access_key": body.access_key, "secret_key": body.secret_key,
           "session_token": body.session_token, "region": body.region,
           "account_id": ident.get("account_id")}
    accts.append(acc)
    _save_accounts(accts)
    return _public(acc)


class AccountEdit(BaseModel):
    label: str | None = None
    region: str | None = None
    access_key: str | None = None
    secret_key: str | None = None
    session_token: str | None = None


@app.put("/api/accounts/{aid}")
def edit_account(aid: str, body: AccountEdit):
    accts = _load_accounts()
    acc = next((a for a in accts if a["id"] == aid), None)
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    if body.label is not None:
        acc["label"] = body.label
    if body.region is not None:
        acc["region"] = body.region
    # Rotate credentials only if new ones are supplied; re-validate against AWS.
    if body.access_key or body.secret_key:
        ak = body.access_key or acc["access_key"]
        sk = body.secret_key or acc["secret_key"]
        st = body.session_token if body.session_token is not None else acc.get("session_token")
        try:
            ident = validate_credentials(ak, sk, st or None, acc["region"])
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"AWS validation failed: {e}")
        acc["access_key"], acc["secret_key"], acc["session_token"] = ak, sk, st
        acc["account_id"] = ident.get("account_id")
    _save_accounts(accts)
    return _public(acc)


@app.delete("/api/accounts/{aid}")
def delete_account(aid: str):
    _save_accounts([a for a in _load_accounts() if a["id"] != aid])
    return {"status": "ok"}


def _scan_and_store(acc):
    snap = build_snapshot_from_keys(acc["access_key"], acc["secret_key"],
                                    acc.get("session_token"), acc["region"])
    rows = run_control_checks(snap)
    conn = connect()
    try:
        cur = conn.cursor()
        cur.execute("TRUNCATE TABLE IF EXISTS CONTROLS")
        cur.executemany(
            "INSERT INTO CONTROLS (control_id, rmit_para, title, status_raw, evidence, scanned_at) "
            "VALUES (%s,%s,%s,%s,%s,%s)", rows)
        grade(conn)
        label = snap.get("account_id") or acc["label"]
        sid = snapshot_history(conn, source="live", account_id=label, region=acc["region"],
                               acct_id=acc["id"], acct_label=acc["label"])
        cur.execute("""SELECT ROUND(100.0*COUNT_IF(verdict='Compliant')/NULLIF(COUNT(*),0),0)
                       FROM RESULTS""")
        pct = int(cur.fetchone()[0] or 0)
    finally:
        conn.close()
    return sid, pct, snap


@app.post("/api/accounts/{aid}/scan")
def scan_account(aid: str):
    accts = _load_accounts()
    acc = next((a for a in accts if a["id"] == aid), None)
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    try:
        sid, pct, snap = _scan_and_store(acc)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Scan failed: {e}")
    acc["account_id"] = snap.get("account_id")
    acc["last_pct"] = pct
    acc["last_scanned"] = datetime.datetime.utcnow().isoformat()
    _save_accounts(accts)
    return {"status": "ok", "scan_id": sid, "pct": pct, "errors": snap.get("errors", [])}


@app.get("/api/accounts/{aid}/results")
def account_results(aid: str):
    """Latest scan results + history for a single account (its dashboard)."""
    accts = _load_accounts()
    acc = next((a for a in accts if a["id"] == aid), None)
    if not acc:
        raise HTTPException(status_code=404, detail="Account not found")
    runs = query("""SELECT scan_id, scanned_at, account_id, region, source,
                           total, compliant, gaps, review, pct
                    FROM SCAN_RUNS WHERE acct_id = %s ORDER BY scanned_at DESC""", [aid])
    latest = runs[0] if runs else None
    items = []
    if latest:
        items = query("""SELECT i.rmit_para, i.title, i.status_raw, i.verdict, i.justification,
                                i.remediation, i.evidence, reg.section, reg.page_no, reg.para_text
                         FROM SCAN_ITEMS i
                         LEFT JOIN REGULATION reg ON reg.para_id = i.rmit_para
                         WHERE i.scan_id = %s ORDER BY i.rmit_para""", [latest["SCAN_ID"]])
    return {"account": _public(acc), "latest": latest, "items": items, "history": runs}


class RunIn(BaseModel):
    account_ids: list[str]


@app.post("/api/run")
def run_grading(body: RunIn):
    """Scan + grade the selected accounts in one action (the single Run button)."""
    accts = _load_accounts()
    results = []
    for aid in body.account_ids:
        acc = next((a for a in accts if a["id"] == aid), None)
        if not acc:
            results.append({"id": aid, "ok": False, "error": "not found"})
            continue
        try:
            sid, pct, snap = _scan_and_store(acc)
            acc["account_id"] = snap.get("account_id")
            acc["last_pct"] = pct
            acc["last_scanned"] = datetime.datetime.utcnow().isoformat()
            results.append({"id": aid, "label": acc["label"], "ok": True, "pct": pct,
                            "errors": snap.get("errors", [])})
        except Exception as e:
            results.append({"id": aid, "label": acc["label"], "ok": False, "error": str(e)})
    _save_accounts(accts)
    return {"status": "ok", "results": results}


# ---------------------------------------------------------------------
# Remediation Action Center — turns non-compliant findings into a work
# queue. Status is tracked LOCALLY (gitignored), keyed by account+control.
# ---------------------------------------------------------------------
REMEDIATION_FILE = os.path.join(HERE, "remediation_status.json")


def _load_rem_status():
    if os.path.exists(REMEDIATION_FILE):
        try:
            return json.load(open(REMEDIATION_FILE))
        except Exception:
            return {}
    return {}


def _save_rem_status(d):
    json.dump(d, open(REMEDIATION_FILE, "w"))


@app.get("/api/remediations")
def remediations():
    rows = query("""
        WITH latest AS (
          SELECT acct_id, MAX(scanned_at) mx FROM SCAN_RUNS
          WHERE acct_id IS NOT NULL GROUP BY acct_id
        ),
        lr AS (
          SELECT r.scan_id, r.acct_id, r.acct_label
          FROM SCAN_RUNS r JOIN latest l ON r.acct_id = l.acct_id AND r.scanned_at = l.mx
        )
        SELECT lr.acct_id AS ACCT_ID, lr.acct_label AS ACCT_LABEL, i.control_id AS CONTROL_ID,
               i.rmit_para AS RMIT_PARA, i.title AS TITLE, i.verdict AS VERDICT,
               i.evidence AS EVIDENCE, i.remediation AS REMEDIATION, i.justification AS JUSTIFICATION,
               reg.section AS SECTION, reg.page_no AS PAGE_NO, reg.para_text AS PARA_TEXT
        FROM SCAN_ITEMS i JOIN lr ON i.scan_id = lr.scan_id
        LEFT JOIN REGULATION reg ON reg.para_id = i.rmit_para
        WHERE i.verdict <> 'Compliant'
        ORDER BY lr.acct_label, i.rmit_para""")
    status = _load_rem_status()
    for r in rows:
        r["STATUS"] = status.get(f"{r['ACCT_ID']}:{r['CONTROL_ID']}", "open")
        r["PRIORITY"] = "High" if r["VERDICT"] == "Gap" else "Medium"
    return rows


class RemStatusIn(BaseModel):
    acct_id: str
    control_id: str
    status: str


@app.post("/api/remediations/status")
def set_rem_status(body: RemStatusIn):
    if body.status not in ("open", "in_progress", "resolved"):
        raise HTTPException(status_code=400, detail="Invalid status")
    d = _load_rem_status()
    d[f"{body.acct_id}:{body.control_id}"] = body.status
    _save_rem_status(d)
    return {"status": "ok"}


@app.get("/api/health")
def health():
    return {"status": "ok"}
