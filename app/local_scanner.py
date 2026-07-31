"""
local_scanner.py — RegGuard Live AWS Scanner (runs on YOUR machine).

Enter AWS credentials, scan the real account, push results into Snowflake,
and trigger Cortex grading. View graded results in the Snowflake dashboard.

Run:
    cd regguard
    ./.venv/bin/streamlit run app/local_scanner.py
"""

import os
import sys

import streamlit as st
import plotly.graph_objects as go

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scan"))
from live_scan import build_snapshot_from_keys, run_control_checks  # noqa: E402

from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "load", ".env"))
import snowflake.connector  # noqa: E402

MODEL = "mistral-large2"
DASHBOARD_URL = "https://app.snowflake.com/RZLSKWP/KG88327/#/streamlit-apps/REGGUARD.APP.REGGUARD_APP"

NAVY, BLUE, GREEN, RED, AMBER, INK, BG = ("#0b1f33", "#1a73e8", "#12a150",
                                          "#e5484d", "#f5a524", "#5b6b7b", "#f4f6fa")

st.set_page_config(page_title="RegGuard Live Scanner", page_icon=":material/radar:", layout="wide")

st.markdown(f"""
<style>
#MainMenu, footer, header {{visibility: hidden;}}
.stApp {{background:{BG};}}
.block-container {{padding-top:1.4rem; max-width:1000px;}}
.hero {{background:linear-gradient(100deg,{NAVY} 0%,#12365c 60%,{BLUE} 140%);
        border-radius:18px; padding:20px 26px; color:#fff; margin-bottom:18px;
        box-shadow:0 8px 24px rgba(11,31,51,.18); display:flex; align-items:center; gap:14px;}}
.hero h1 {{font-size:1.35rem; font-weight:800; margin:0;}}
.hero p {{margin:.3rem 0 0 0; color:#c7d6e8; font-size:.82rem;}}
.card {{background:#fff; border-radius:16px; padding:16px 18px;
        box-shadow:0 2px 10px rgba(16,40,70,.06); border:1px solid #eef1f6;}}
.card .lbl {{color:{INK}; font-size:.78rem; font-weight:600;}}
.card .val {{font-size:1.9rem; font-weight:800; color:{NAVY}; margin-top:4px;}}
.rg-badge {{display:inline-block; padding:3px 10px; border-radius:20px; font-size:.7rem; font-weight:700;}}
.b-fail {{background:#fdecec; color:{RED};}}
.b-review {{background:#fff5e6; color:#9a6400;}}
.b-pass {{background:#e7f6ee; color:{GREEN};}}
</style>
""", unsafe_allow_html=True)

st.markdown(
    "<div class='hero'>"
    "<svg width='34' height='34' viewBox='0 0 24 24' fill='none' stroke='#4c9aff' "
    "stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>"
    "<circle cx='12' cy='12' r='10'/><circle cx='12' cy='12' r='5'/><path d='M12 12l7-4'/></svg>"
    "<div><h1>Live AWS Scanner</h1>"
    "<p>Scan a real AWS account and grade it against RMiT §10/§11 with Snowflake Cortex</p></div></div>",
    unsafe_allow_html=True)


def sf_connect():
    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"], user=os.environ["SNOWFLAKE_USER"],
        password=os.getenv("SNOWFLAKE_PASSWORD"),
        authenticator=os.getenv("SNOWFLAKE_AUTHENTICATOR", "snowflake"),
        role=os.getenv("SNOWFLAKE_ROLE", "ACCOUNTADMIN"),
        warehouse=os.getenv("SNOWFLAKE_WAREHOUSE", "REGGUARD_WH"),
        database="REGGUARD", schema="APP")


def push_and_grade(rows):
    conn = sf_connect()
    try:
        cur = conn.cursor()
        cur.execute("TRUNCATE TABLE IF EXISTS CONTROLS")
        cur.executemany(
            "INSERT INTO CONTROLS (control_id, rmit_para, title, status_raw, evidence, scanned_at) "
            "VALUES (%s,%s,%s,%s,%s,%s)", rows)
        cur.execute("TRUNCATE TABLE IF EXISTS RESULTS")
        cur.execute(f"""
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
        """)
        conn.commit()
        cur.execute("""SELECT COUNT(*), COUNT_IF(verdict='Compliant'),
                              COUNT_IF(verdict='Gap'), COUNT_IF(verdict='Needs-review')
                       FROM RESULTS""")
        return cur.fetchone()
    finally:
        conn.close()


left, right = st.columns([1, 1.1])
with left:
    with st.form("creds"):
        st.markdown(":material/key: **AWS credentials**")
        ak = st.text_input("Access Key ID", type="password")
        sk = st.text_input("Secret Access Key", type="password")
        tok = st.text_area("Session Token (recommended)", height=80)
        region = st.selectbox("Region", ["ap-southeast-1", "us-east-1", "us-west-2",
                                         "eu-west-1", "ap-southeast-2"], index=0)
        go_btn = st.form_submit_button("Scan account & grade", type="primary",
                                       icon=":material/play_arrow:", use_container_width=True)
    st.caption(":material/lock: Use temporary STS read-only credentials "
               "(AWS SecurityAudit / ReadOnlyAccess). Keys are never stored.")

with right:
    st.markdown(":material/insights: **Result**")
    slot = st.empty()
    slot.info("Enter credentials and run a scan to see results here.", icon=":material/info:")

if go_btn:
    if not ak or not sk:
        st.error("Access Key ID and Secret Access Key are required.", icon=":material/error:")
    else:
        try:
            with st.spinner("Scanning AWS account (read-only)…"):
                snap = build_snapshot_from_keys(ak, sk, tok.strip() or None, region)
                rows = run_control_checks(snap)
            with st.spinner("Pushing to Snowflake and grading with Cortex…"):
                total, comp, gaps, review = push_and_grade(rows)
            pct = round(100 * comp / total) if total else 0

            with right:
                slot.empty()
                ring = GREEN if pct >= 70 else AMBER if pct >= 40 else RED
                fig = go.Figure(go.Pie(values=[pct, 100 - pct], hole=.72, sort=False,
                                       marker_colors=[ring, "#e9edf3"], textinfo="none", hoverinfo="skip"))
                fig.update_layout(showlegend=False, margin=dict(l=0, r=0, t=0, b=0), height=200,
                                  annotations=[dict(text=f"<b>{pct}%</b>", x=.5, y=.5, font_size=30,
                                                    font_color=NAVY, showarrow=False)],
                                  paper_bgcolor="rgba(0,0,0,0)")
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
                cc = st.columns(3)
                for c, lab, val in [(cc[0], "Compliant", comp), (cc[1], "Gaps", gaps), (cc[2], "Review", review)]:
                    c.markdown(f"<div class='card'><div class='lbl'>{lab}</div>"
                               f"<div class='val'>{val}</div></div>", unsafe_allow_html=True)

            st.success(f"Scanned account {snap.get('account_id','?')} in {region}.",
                       icon=":material/check_circle:")
            if snap.get("errors"):
                with st.expander(f"{len(snap['errors'])} service(s) not fully accessible"):
                    for e in snap["errors"]:
                        st.write("•", e)

            st.markdown(":material/open_in_new: **Full gaps, citations and chat:**")
            st.code(DASHBOARD_URL)
            st.markdown(":material/checklist: **Findings**")
            for cid, para, title, status, evidence, _ in rows:
                cls = {"PASS": "b-pass", "FAIL": "b-fail", "REVIEW": "b-review"}[status]
                st.markdown(f"<span class='rg-badge {cls}'>{status}</span> &nbsp;"
                            f"<b>{para}</b> {title} — {evidence}", unsafe_allow_html=True)
        except Exception as e:
            st.error(f"Scan failed: {e}", icon=":material/error:")
            st.caption("Verify the credentials/session token are valid and the read-only policy is attached.")
