"""
RegGuard — RMiT C10/C11 AWS Compliance Copilot (Streamlit in Snowflake)

Modern analytics dashboard: donut gauge + verdict bar chart + KPI cards.
Backend: REGULATION + CONTROLS tables, Cortex Search (REG_SEARCH), Cortex LLM.
UI uses inline CSS/SVG + Plotly (native to SiS) — no external fonts/JS.
"""

import json
import streamlit as st
import plotly.graph_objects as go
from snowflake.snowpark.context import get_active_session

session = get_active_session()
MODEL = "mistral-large2"

# palette
NAVY = "#0b1f33"
BLUE = "#1a73e8"
GREEN = "#12a150"
RED = "#e5484d"
AMBER = "#f5a524"
INK = "#5b6b7b"
BG = "#f4f6fa"

st.set_page_config(page_title="RegGuard", page_icon=":material/verified_user:", layout="wide")

st.markdown(f"""
<style>
#MainMenu, footer, header {{visibility: hidden;}}
.stApp {{background: {BG};}}
.block-container {{padding-top: 1.4rem; max-width: 1240px;}}
section[data-testid="stSidebar"] {{background:{NAVY};}}
section[data-testid="stSidebar"] * {{color:#dfe7f0 !important;}}
.rg-brand {{display:flex; align-items:center; gap:12px; padding:6px 2px 18px 2px;}}
.rg-brand .t {{font-size:1.25rem; font-weight:800; color:#fff; line-height:1;}}
.rg-brand .s {{font-size:.72rem; color:#8fa6c0;}}
.hero {{background:linear-gradient(100deg,{NAVY} 0%,#12365c 60%,{BLUE} 140%);
        border-radius:18px; padding:22px 26px; color:#fff; margin-bottom:18px;
        box-shadow:0 8px 24px rgba(11,31,51,.18);}}
.hero h1 {{font-size:1.5rem; font-weight:800; margin:0;}}
.hero p {{margin:.35rem 0 0 0; color:#c7d6e8; font-size:.86rem;}}
.card {{background:#fff; border-radius:16px; padding:18px 20px;
        box-shadow:0 2px 10px rgba(16,40,70,.06); border:1px solid #eef1f6; height:100%;}}
.card .lbl {{color:{INK}; font-size:.8rem; font-weight:600; display:flex; align-items:center; gap:6px;}}
.card .val {{font-size:2.1rem; font-weight:800; color:{NAVY}; line-height:1.1; margin-top:6px;}}
.card .delta {{font-size:.74rem; font-weight:600;}}
.rg-badge {{display:inline-block; padding:3px 11px; border-radius:20px; font-size:.7rem; font-weight:700; letter-spacing:.3px;}}
.b-gap {{background:#fdecec; color:{RED};}}
.b-review {{background:#fff5e6; color:#9a6400;}}
.b-ok {{background:#e7f6ee; color:{GREEN};}}
.sec-title {{font-weight:800; color:{NAVY}; font-size:1.05rem; margin:4px 0 10px 0;}}
div[data-testid="stDataFrame"] {{border-radius:12px; overflow:hidden;}}
</style>
""", unsafe_allow_html=True)


def q(sql, params=None):
    return session.sql(sql, params=params).to_pandas() if params else session.sql(sql).to_pandas()


def sql_str(s): return s.replace("'", "''")


def badge(v):
    cls = {"Gap": "b-gap", "Needs-review": "b-review", "Compliant": "b-ok"}.get(v, "b-review")
    return f"<span class='rg-badge {cls}'>{v.upper()}</span>"


def run_grading():
    session.sql("TRUNCATE TABLE IF EXISTS RESULTS").collect()
    session.sql(f"""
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
    """).collect()


# --- sidebar ----------------------------------------------------------
with st.sidebar:
    st.markdown(
        "<div class='rg-brand'>"
        "<svg width='30' height='30' viewBox='0 0 24 24' fill='none' stroke='#4c9aff' "
        "stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>"
        "<path d='M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z'/><path d='M9 12l2 2 4-4'/></svg>"
        "<div><div class='t'>RegGuard</div><div class='s'>RMiT Compliance</div></div></div>",
        unsafe_allow_html=True)
    st.markdown(":material/dashboard: **Overview**")
    st.markdown(":material/gavel: **RMiT C10 & C11**")
    st.markdown(":material/cloud: **AWS controls**")
    st.divider()
    if st.button("Run / refresh grading", type="primary", use_container_width=True,
                 icon=":material/autorenew:"):
        with st.spinner("Grading with Cortex…"):
            run_grading()
        st.rerun()
    st.caption("Live scan: run app/local_scanner.py to grade a real AWS account.")

# --- data -------------------------------------------------------------
try:
    score = q("""SELECT COUNT(*) T, COUNT_IF(verdict='Compliant') C,
                        COUNT_IF(verdict='Gap') G, COUNT_IF(verdict='Needs-review') R,
                        ROUND(100.0*COUNT_IF(verdict='Compliant')/NULLIF(COUNT(*),0),0) P
                 FROM RESULTS""")
    has = score["T"][0] > 0
except Exception:
    has = False

st.markdown(
    "<div class='hero'><h1>Compliance Overview</h1>"
    "<p>Bank Negara Malaysia · Risk Management in Technology C10 &amp; C11 · AWS control assurance, "
    "graded by Snowflake Cortex</p></div>", unsafe_allow_html=True)

if not has:
    st.info("Run grading from the sidebar to populate the dashboard.", icon=":material/info:")
    st.stop()

T, C, G, R, P = (int(score[k][0]) for k in ["T", "C", "G", "R", "P"])

# --- KPI cards --------------------------------------------------------
def card(col, icon, label, value, sub, subcolor):
    col.markdown(
        f"<div class='card'><div class='lbl'>{icon} {label}</div>"
        f"<div class='val'>{value}</div>"
        f"<div class='delta' style='color:{subcolor}'>{sub}</div></div>",
        unsafe_allow_html=True)

k1, k2, k3, k4 = st.columns(4)
card(k1, "◆", "Compliance score", f"{P}%", f"{C} of {T} controls", GREEN if P >= 70 else AMBER if P >= 40 else RED)
card(k2, "●", "Compliant", C, "meeting RMiT", GREEN)
card(k3, "▲", "Gaps", G, "need remediation", RED)
card(k4, "■", "Needs review", R, "manual attestation", AMBER)

st.write("")

# --- charts -----------------------------------------------------------
left, right = st.columns([1, 1.3])

with left:
    st.markdown("<div class='sec-title'>Compliance score</div>", unsafe_allow_html=True)
    ring = GREEN if P >= 70 else AMBER if P >= 40 else RED
    fig = go.Figure(go.Pie(values=[P, 100 - P], hole=.72, sort=False,
                           marker_colors=[ring, "#e9edf3"], textinfo="none",
                           hoverinfo="skip"))
    fig.update_layout(showlegend=False, margin=dict(l=0, r=0, t=0, b=0), height=230,
                      annotations=[dict(text=f"<b>{P}%</b>", x=.5, y=.5, font_size=34,
                                        font_color=NAVY, showarrow=False)],
                      paper_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

with right:
    st.markdown("<div class='sec-title'>Controls by verdict</div>", unsafe_allow_html=True)
    bar = go.Figure(go.Bar(
        x=[C, G, R], y=["Compliant", "Gap", "Needs review"], orientation="h",
        marker_color=[GREEN, RED, AMBER], text=[C, G, R], textposition="outside"))
    bar.update_layout(margin=dict(l=0, r=10, t=6, b=0), height=230,
                      xaxis=dict(showgrid=True, gridcolor="#eef1f6", dtick=1, zeroline=False),
                      yaxis=dict(showgrid=False), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font_color=NAVY)
    st.plotly_chart(bar, use_container_width=True, config={"displayModeBar": False})

st.write("")
tab_gaps, tab_all, tab_chat = st.tabs(["Gaps", "All controls", "Ask RegGuard"])

with tab_gaps:
    gaps = q("""SELECT res.rmit_para, res.verdict, res.justification, res.remediation,
                       reg.section, reg.page_no, reg.para_text
                FROM RESULTS res JOIN REGULATION reg ON reg.para_id = res.rmit_para
                WHERE res.verdict <> 'Compliant' ORDER BY res.rmit_para""")
    if gaps.empty:
        st.success("No gaps — all controls compliant.", icon=":material/verified:")
    for _, row in gaps.iterrows():
        with st.container(border=True):
            st.markdown(f"<b>{row['RMIT_PARA']}</b> &nbsp;·&nbsp; {row['SECTION']} "
                        f"&nbsp;&nbsp;{badge(row['VERDICT'])}", unsafe_allow_html=True)
            st.markdown(f":material/description: **Assessment** — {row['JUSTIFICATION']}")
            if row["REMEDIATION"]:
                st.markdown(f":material/build: **Remediation** — {row['REMEDIATION']}")
            with st.expander(f"Citation — RMiT {row['RMIT_PARA']} (p.{int(row['PAGE_NO'])})"):
                st.write(row["PARA_TEXT"])

with tab_all:
    allc = q("""SELECT c.rmit_para AS "Clause", c.title AS "Control", r.verdict AS "Verdict",
                       c.evidence AS "Evidence", r.remediation AS "Remediation"
                FROM CONTROLS c JOIN RESULTS r ON r.control_id = c.control_id
                ORDER BY c.rmit_para""")
    st.dataframe(allc, use_container_width=True, hide_index=True)
    st.download_button("Export compliance report (CSV)", allc.to_csv(index=False),
                       file_name="regguard_rmit_report.csv", mime="text/csv",
                       icon=":material/download:")

with tab_chat:
    st.caption("Answers grounded in RMiT C10/C11 and your scan results.")
    question = st.text_input("Ask about your compliance posture",
                             placeholder="e.g. Which clause 11 controls are we failing?")
    if question:
        search = session.sql(f"""SELECT SNOWFLAKE.CORTEX.SEARCH_PREVIEW('REGGUARD.APP.REG_SEARCH',
              '{{ "query": "{sql_str(question)}",
                  "columns": ["para_id","section","para_text"], "limit": 4 }}') AS R""").collect()
        hits = json.loads(search[0]["R"]).get("results", [])
        context = "\n\n".join(f"{h['para_id']} ({h['section']}): {h['para_text']}" for h in hits)
        findings = q("""SELECT c.rmit_para, c.title, r.verdict, c.evidence
                        FROM CONTROLS c JOIN RESULTS r ON r.control_id=c.control_id""")
        finding_txt = "\n".join(f"{r['RMIT_PARA']} {r['TITLE']}: {r['VERDICT']} — {r['EVIDENCE']}"
                                for _, r in findings.iterrows())
        prompt = ("You are RegGuard, an RMiT compliance copilot. Answer using ONLY the "
                  "regulation excerpts and scan findings below. Cite paragraph numbers "
                  "(e.g. S 10.55). Be concise.\n\n"
                  f"--- REGULATION EXCERPTS ---\n{context}\n\n"
                  f"--- CURRENT SCAN FINDINGS ---\n{finding_txt}\n\n--- QUESTION ---\n{question}")
        ans = session.sql("SELECT SNOWFLAKE.CORTEX.COMPLETE(?, ?) AS A",
                          params=[MODEL, prompt]).collect()[0]["A"]
        st.markdown(ans)
        with st.expander("Sources retrieved"):
            for h in hits:
                st.markdown(f"**{h['para_id']}** · {h['section']}")
                st.write(h["para_text"])
