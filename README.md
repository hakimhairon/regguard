# 🛡️ RegGuard — RMiT §10/§11 AWS Compliance Copilot on Snowflake

RegGuard is an AI-native compliance copilot for Malaysian financial institutions.
It reads an AWS account's configuration, checks it against **Bank Negara Malaysia's
Risk Management in Technology (RMiT)** policy — clauses **10 (Technology Operations
Management)** and **11 (Cybersecurity Management)** — tells you where you're
non-compliant **with the exact paragraph quoted as evidence**, and drafts the fix.

Built for the **Snowflake CoCo CLI Hackathon** (Track: Domain-Specific AI Copilot).
Uses **Cortex Search** (semantic retrieval over the regulation), **Cortex LLM**
(`COMPLETE` for grading, Q&A, remediation) and **Streamlit in Snowflake** (UI).

---

## Architecture

```
RMiT PDF (§10 & §11) ──parse──► REGULATION table ──► Cortex Search (semantic index)
                                                             │
AWS account snapshot ──scan──►  CONTROLS table               │ retrieve clause
                                        │                    ▼
                                        └────────► Cortex LLM (grade · answer · remediate)
                                                             │
                                                             ▼
                                                   RESULTS  ──►  Streamlit in Snowflake
                                                                 (score · gaps · chat · report)
```

The winning loop: **AWS config → match RMiT clause → detect gap → draft remediation.**

---

## What each control checks (§10 / §11 → AWS evidence)

Controls are grouped by RMiT clause range. Each row anchors to the first clause
of its range (a real `REGULATION.para_id`) so Cortex grading and citations
resolve; the full range is shown in the control title.

| Control group | RMiT | AWS evidence |
|---|---|---|
| Environment Segregation | §10.7 | correct AWS account/VPC, Security Groups, IAM isolation, subnet segregation, prod/non-prod separation |
| Patch & End-of-Life | §10.17–10.19 | Amazon Inspector, Systems Manager Inventory, Patch Manager, AMI currency, OS/package versions, unsupported software |
| Cryptography | §10.20–10.23 | EBS/RDS/S3/EFS encryption, KMS CMKs, ACM certs, TLS, Secrets Manager/Parameter Store encryption |
| Infrastructure Resilience & Availability | §10.24–10.35 | EC2 Auto Scaling, Multi-AZ, ALB/NLB, RDS Multi-AZ, ECS/EKS HA, Route 53 health checks, CloudWatch, DR |
| Network Security & Resilience | §10.36–10.43 | VPC, Security Groups, NACLs, route tables, NAT/Internet GW, PrivateLink, VPC endpoints, Network Firewall, VPC Flow Logs |
| Backup & Recovery | §10.44–10.45 | AWS Backup jobs/vaults, RDS/EBS snapshots, retention, restore-test evidence |
| Cloud Services Security | §10.50–10.52 | resource config vs AWS best practices, AWS Config, Security Hub, AWS Artifact (shared responsibility) |
| IAM & Access Control | §10.53–10.57 | instance profiles, IAM roles, least privilege, Access Analyzer, Secrets Manager, temp credentials, MFA, activity-log retention, root restrictions |
| Cyber Risk Management | §11.1–11.3 | AWS Config, Security Hub, SSM Inventory, Inspector, GuardDuty, resource inventory, compliance dashboards |
| Cyber Operations | §11.8–11.11 | Amazon Inspector, GuardDuty, Security Hub, CloudTrail, CloudWatch, AWS Config, EventBridge, vulnerability findings |
| Incident Response & Recovery | §11.12–11.17 | CloudTrail, CloudWatch Logs, EventBridge, AWS Backup restore, SSM Automation, recovery procedures (customer evidence) |

> Groups whose evidence the read-only scan does not yet collect (patch,
> resilience, backup, environment segregation, incident response) return
> **REVIEW** with a note naming the required AWS source, rather than a false
> PASS/FAIL.

---

## Project layout

```
regguard/
├── sql/
│   ├── 01_setup.sql          # warehouse, DB, tables, Cortex Search, role, credit cap
│   └── 02_grade.sql          # Cortex grading + score + gap list + search check
├── ingest/
│   ├── parse_rmit.py         # RMiT PDF → regulation.json (§10/§11 paragraphs)
│   └── regulation.json       # generated
├── scan/
│   ├── aws_control_scan.py   # 10 control checks (--snapshot | --live)
│   ├── sample_snapshot.json  # synthetic acme-bank account (safe demo)
│   └── controls.json         # generated
├── load/
│   ├── load_to_snowflake.py  # load REGULATION + CONTROLS
│   └── .env.example          # Snowflake credentials template
├── app/
│   └── streamlit_app.py      # Streamlit-in-Snowflake UI
└── requirements.txt
```

---

## End-to-end run

### 0. Prerequisites
- Snowflake account with **Cortex** available in-region. Verify:
  ```sql
  SELECT SNOWFLAKE.CORTEX.COMPLETE('mistral-large2', 'Reply OK.');
  ```
- Python 3.9+ locally.

### 1. Local setup
```bash
cd regguard
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Parse the regulation
```bash
python ingest/parse_rmit.py --pdf ~/Downloads/rmit.pdf --out ingest/regulation.json
# -> 77 paragraphs (57 §10, 20 §11)
```

### 3. Scan AWS controls (safe demo mode)
```bash
python scan/aws_control_scan.py --snapshot scan/sample_snapshot.json --out scan/controls.json
# -> 11 controls (2 PASS / 4 FAIL / 5 REVIEW)
# For a real account (read-only): python scan/aws_control_scan.py --live --profile myprofile
```

### 4. Provision Snowflake
Run `sql/01_setup.sql` in a Snowsight worksheet (as ACCOUNTADMIN or equivalent).
Then grant the role to your user: `GRANT ROLE REGGUARD_ROLE TO USER <you>;`

### 5. Load data
```bash
cp load/.env.example load/.env    # fill in your account/user/password
python load/load_to_snowflake.py
```

### 6. Grade with Cortex
Run `sql/02_grade.sql` (or click **Run / refresh grading** in the app).

### 7. Deploy the UI
Snowsight → **Streamlit** → **+ Streamlit App** → warehouse `REGGUARD_WH`,
database `REGGUARD`, schema `APP` → paste `app/streamlit_app.py` → Run.

---

## Demo script (~3 min)
1. Open the app → **Compliance ~18%**, 4 gaps, 5 needs-review.
2. **Gaps tab** → expand `S 10.53` (IAM & Access Control) → shows MFA/least-privilege/log-retention gaps + the quoted clause.
3. **Ask RegGuard** → *"Which clause 11 controls are we failing?"* → grounded answer with citations.
4. Expand a gap's **Remediation** → concrete AWS fix (the agentic step).
5. **All controls tab** → **Export compliance report**.

## Live AWS scanning (real account)

Trial Snowflake accounts **cannot make outbound AWS calls** from Streamlit-in-
Snowflake (External Access Integrations are disabled on trials). So live scanning
runs from a **local Streamlit scanner** that scans the real account and pushes
findings into Snowflake for Cortex grading:

```bash
cd regguard
./.venv/bin/pip install boto3 streamlit          # once
./.venv/bin/streamlit run app/local_scanner.py
```

Enter **temporary STS credentials** (access key + secret + session token) for a
**read-only** role (AWS `SecurityAudit` or `ReadOnlyAccess` policy is ideal).
The scanner writes to CONTROLS, runs grading, and the Snowflake dashboard then
shows the real account's gaps and citations.

> On a non-trial account, run `sql/03_live_scan_setup.sql` to enable the same
> credential form *inside* the Snowflake app via an External Access Integration.

## Notes
- The synthetic snapshot keeps the demo reproducible and credential-free.
- Live scans use only read-only `Describe/List/Get` AWS calls.
- Credits: an XS warehouse with auto-suspend + a 50-credit resource monitor cap
  keeps total spend well under a few dollars for the whole build.
