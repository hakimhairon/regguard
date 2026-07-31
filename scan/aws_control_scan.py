#!/usr/bin/env python3
"""
aws_control_scan.py — Evaluate ~10 RMiT C10/C11 controls against an AWS account.

Two modes:
  --snapshot FILE   read a JSON snapshot (safe, reproducible — recommended for demo)
  --live            call AWS via boto3 to build the snapshot from a real account
                    (read-only Describe/List/Get calls only)

Output: controls.json  ->  [{control_id, rmit_para, title, status_raw, evidence, ...}]
Consumed by ../load/load_to_snowflake.py to fill the CONTROLS table.

Each control maps a machine-checkable cloud fact to a specific RMiT paragraph.
Verdicts are intentionally raw here (PASS / FAIL / REVIEW); the *reasoning and
citation* happen in Snowflake via Cortex (sql/02_grade.sql).

Usage:
    python aws_control_scan.py --snapshot sample_snapshot.json --out controls.json
"""

import argparse
import datetime as dt
import json
import sys

# 3 years, per S 10.57 ("Activity logs must be maintained for at least three [years]").
MIN_LOG_RETENTION_DAYS = 3 * 365
SENSITIVE_PORTS = {22, 3389, 3306, 5432, 6379, 27017}


# --- Control-group checks -------------------------------------------------
# Each maps a RMiT clause RANGE to the AWS evidence RegGuard can collect
# read-only. Returns (status, evidence); status in {"PASS","FAIL","REVIEW"}.
# rmit_para anchors to the FIRST clause of the range (a real REGULATION
# para_id) so downstream Cortex grading + citation joins still resolve.

def chk_env_segregation(s):
    # 10.7 — correct account/VPC, SG/IAM isolation, subnet & prod/non-prod split
    n_sg = len(s.get("security_groups", []))
    return "REVIEW", (
        f"Verify workloads run in the correct AWS account/VPC with subnet segregation, "
        f"Security Group/IAM isolation and production/non-production separation. Observed "
        f"{n_sg} security group(s); account/VPC topology not enumerated in this scan.")


def chk_patch_eol(s):
    # 10.17–10.19 — patching & end-of-life
    return "REVIEW", (
        "Requires Amazon Inspector findings and Systems Manager Inventory / Patch Manager "
        "data (AMI currency, OS & package versions, unsupported software) — not collected "
        "in this scan.")


def chk_cryptography(s):
    # 10.20–10.23 — encryption at rest/in transit, key management
    kms = s.get("kms", {})
    cmk = kms.get("customer_managed_keys", 0)
    if kms.get("aws_managed_only") or cmk == 0:
        return "FAIL", ("No customer-managed KMS keys — encryption-at-rest key control for "
                        "EBS/RDS/S3/EFS is not established.")
    return "PASS", (f"{cmk} customer-managed KMS key(s) available for EBS/RDS/S3/EFS "
                    f"encryption; verify SSE, ACM/TLS and Secrets Manager/Parameter Store "
                    f"encryption use them.")


def chk_resilience(s):
    # 10.24–10.35 — resilience & availability
    return "REVIEW", (
        "Requires EC2 Auto Scaling, Multi-AZ (incl. RDS Multi-AZ), ALB/NLB, ECS/EKS HA, "
        "Route 53 health-check and DR configuration data — not collected in this scan.")


def chk_network_security(s):
    # 10.36–10.43 — network security & resilience
    findings = []
    for sg in s.get("security_groups", []):
        for rule in sg.get("ingress", []):
            if rule.get("cidr") == "0.0.0.0/0" and rule.get("port") in SENSITIVE_PORTS:
                findings.append(f"{sg['id']} exposes port {rule['port']} to 0.0.0.0/0")
    for b in s.get("s3_buckets", []):
        if b.get("public"):
            findings.append(f"S3 bucket '{b['name']}' is public")
    if not findings:
        return "PASS", ("No sensitive ports open to the internet and no public S3 buckets; "
                        "verify NACLs, VPC Flow Logs and NAT/PrivateLink/VPC-endpoint design.")
    return "FAIL", ("Perimeter exposure: " + "; ".join(findings) +
                    ". Also verify NACLs, VPC Flow Logs and NAT/PrivateLink design.")


def chk_backup_recovery(s):
    # 10.44–10.45 — backup & recovery
    return "REVIEW", (
        "Requires AWS Backup jobs/vaults, RDS/EBS snapshot inventory, retention settings "
        "and restore-test evidence — not collected in this scan.")


def chk_cloud_services_security(s):
    # 10.50–10.52 — resource config vs AWS best practices
    missing = []
    if not s.get("aws_config", {}).get("enabled"):
        missing.append("AWS Config")
    if not s.get("securityhub", {}).get("enabled"):
        missing.append("Security Hub")
    if missing:
        return "FAIL", (f"Cloud-service security baseline incomplete: {', '.join(missing)} "
                        f"not enabled — resource configuration not tracked against AWS best "
                        f"practices.")
    return "PASS", ("AWS Config and Security Hub enabled — resource configuration is tracked "
                    "against AWS best practices (see AWS Artifact for shared responsibility).")


def chk_iam_access_control(s):
    # 10.53–10.57 — IAM, least privilege, MFA, activity logging retention
    probs = []
    users = s.get("iam_users", [])
    no_mfa = [u["name"] for u in users if not u.get("mfa_enabled")]
    if no_mfa:
        probs.append(f"{len(no_mfa)} of {len(users)} IAM users lack MFA ({', '.join(no_mfa)})")
    wild = []
    for p in s.get("iam_policies", []):
        for st in p.get("statements", []):
            if st.get("effect") == "Allow" and st.get("action") == "*" and st.get("resource") == "*":
                wild.append(p["name"])
    if wild:
        probs.append(f"wildcard '*:*' policy: {', '.join(wild)}")
    ct = s.get("cloudtrail", {})
    if not ct.get("enabled"):
        probs.append("CloudTrail disabled — activity not logged")
    elif ct.get("log_retention_days", 0) < MIN_LOG_RETENTION_DAYS:
        probs.append(f"activity-log retention {ct.get('log_retention_days', 0)} days (< 3 years)")
    if probs:
        return "FAIL", ("Access-control gaps: " + "; ".join(probs) +
                        ". Also verify IAM Access Analyzer, instance profiles/roles and "
                        "root-account restrictions.")
    return "PASS", ("MFA enforced, no '*:*' policies and activity-log retention >= 3 years; "
                    "verify IAM Access Analyzer and root-account restrictions.")


def chk_cyber_risk_mgmt(s):
    # 11.1–11.3 — risk inventory & compliance visibility
    missing = []
    if not s.get("aws_config", {}).get("enabled"):
        missing.append("AWS Config")
    if not s.get("securityhub", {}).get("enabled"):
        missing.append("Security Hub")
    if not s.get("guardduty", {}).get("enabled"):
        missing.append("GuardDuty")
    if missing:
        return "FAIL", (f"Cyber risk visibility gaps: {', '.join(missing)} not enabled — "
                        f"resource inventory / compliance dashboards incomplete.")
    return "PASS", ("AWS Config, Security Hub and GuardDuty enabled — resource inventory and "
                    "compliance dashboards available for cyber risk management.")


def chk_cyber_operations(s):
    # 11.8–11.11 — detective controls & vulnerability findings
    missing = []
    if not s.get("guardduty", {}).get("enabled"):
        missing.append("GuardDuty")
    if not s.get("securityhub", {}).get("enabled"):
        missing.append("Security Hub")
    if not s.get("cloudtrail", {}).get("enabled"):
        missing.append("CloudTrail")
    if missing:
        return "FAIL", (f"Cyber operations gaps: {', '.join(missing)} not enabled — "
                        f"detection / vulnerability findings not fully covered.")
    return "PASS", ("Detective controls active (GuardDuty, Security Hub, CloudTrail); verify "
                    "Amazon Inspector findings and EventBridge security automation.")


def chk_incident_response(s):
    # 11.12–11.17 — incident response & recovery
    ir = s.get("incident_response", {})
    note = ir.get("attestation_note", "CIRP requires manual attestation.")
    return "REVIEW", (note + " Also verify recovery via AWS Backup restore, Systems Manager "
                      "Automation and CloudTrail/CloudWatch/EventBridge incident integrations.")


CONTROLS = [
    ("ENV_SEGREGATION",         "S 10.7",  "Environment Segregation (C10.7)",                          chk_env_segregation),
    ("PATCH_EOL",               "S 10.17", "Patch & End-of-Life (C10.17–10.19)",                       chk_patch_eol),
    ("CRYPTOGRAPHY",            "S 10.20", "Cryptography (C10.20–10.23)",                              chk_cryptography),
    ("RESILIENCE_AVAILABILITY", "S 10.24", "Infrastructure Resilience & Availability (C10.24–10.35)",  chk_resilience),
    ("NETWORK_SECURITY",        "S 10.36", "Network Security & Resilience (C10.36–10.43)",             chk_network_security),
    ("BACKUP_RECOVERY",         "S 10.44", "Backup & Recovery (C10.44–10.45)",                         chk_backup_recovery),
    ("CLOUD_SERVICES_SECURITY", "S 10.50", "Cloud Services Security (C10.50–10.52)",                   chk_cloud_services_security),
    ("IAM_ACCESS_CONTROL",      "S 10.53", "IAM & Access Control (C10.53–10.57)",                      chk_iam_access_control),
    ("CYBER_RISK_MGMT",         "S 11.1",  "Cyber Risk Management (C11.1–11.3)",                       chk_cyber_risk_mgmt),
    ("CYBER_OPERATIONS",        "S 11.8",  "Cyber Operations (C11.8–11.11)",                           chk_cyber_operations),
    ("INCIDENT_RESPONSE",       "S 11.12", "Incident Response & Recovery (C11.12–11.17)",              chk_incident_response),
]


def run_checks(snapshot):
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    rows = []
    for cid, para, title, fn in CONTROLS:
        status, evidence = fn(snapshot)
        rows.append({
            "control_id": cid,
            "rmit_para": para,
            "title": title,
            "status_raw": status,
            "evidence": evidence,
            "scanned_at": now,
        })
    return rows


# --- Live mode (optional): build a snapshot from a real AWS account -------
def build_live_snapshot(profile=None, region="ap-southeast-1"):
    try:
        import boto3
    except ImportError:
        sys.exit("Live mode needs boto3: pip install boto3")

    sess = boto3.Session(profile_name=profile, region_name=region)
    iam = sess.client("iam")
    snap = {"region": region, "iam_users": [], "iam_policies": [],
            "cloudtrail": {}, "guardduty": {}, "securityhub": {}, "inspector": {},
            "aws_config": {}, "kms": {}, "s3_buckets": [], "security_groups": [],
            "environments": {}, "incident_response": {"cirp_documented": False}}

    # IAM users + MFA
    for u in iam.list_users().get("Users", []):
        mfa = iam.list_mfa_devices(UserName=u["UserName"]).get("MFADevices", [])
        snap["iam_users"].append({"name": u["UserName"], "mfa_enabled": bool(mfa)})

    # CloudTrail
    ct = sess.client("cloudtrail").describe_trails().get("trailList", [])
    snap["cloudtrail"] = {"enabled": bool(ct),
                          "multi_region": any(t.get("IsMultiRegionTrail") for t in ct),
                          "log_retention_days": 0}  # retention lives in the log group; left for enrichment

    # GuardDuty / Security Hub / Inspector / Config
    try:
        snap["guardduty"]["enabled"] = bool(sess.client("guardduty").list_detectors().get("DetectorIds"))
    except Exception:
        snap["guardduty"]["enabled"] = False
    try:
        sess.client("securityhub").describe_hub()
        snap["securityhub"]["enabled"] = True
    except Exception:
        snap["securityhub"]["enabled"] = False

    # S3 public + encryption (best-effort)
    s3 = sess.client("s3")
    for b in s3.list_buckets().get("Buckets", []):
        name = b["Name"]
        public = False
        try:
            pab = s3.get_public_access_block(Bucket=name)["PublicAccessBlockConfiguration"]
            public = not all(pab.values())
        except Exception:
            public = True
        snap["s3_buckets"].append({"name": name, "public": public, "default_encryption": True})

    # Security groups
    ec2 = sess.client("ec2")
    for sg in ec2.describe_security_groups().get("SecurityGroups", []):
        ingress = []
        for perm in sg.get("IpPermissions", []):
            port = perm.get("FromPort")
            for rng in perm.get("IpRanges", []):
                ingress.append({"cidr": rng.get("CidrIp"), "port": port})
        snap["security_groups"].append({"id": sg["GroupId"], "ingress": ingress})

    return snap


def main():
    ap = argparse.ArgumentParser(description="Scan AWS controls against RMiT C10/C11.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--snapshot", help="Path to a JSON account snapshot")
    src.add_argument("--live", action="store_true", help="Build snapshot from a live AWS account (read-only)")
    ap.add_argument("--profile", help="AWS profile (live mode)")
    ap.add_argument("--region", default="ap-southeast-1", help="AWS region (live mode)")
    ap.add_argument("--out", default="controls.json", help="Output JSON path")
    args = ap.parse_args()

    if args.live:
        snapshot = build_live_snapshot(args.profile, args.region)
    else:
        snapshot = json.load(open(args.snapshot))

    rows = run_checks(snapshot)
    with open(args.out, "w") as f:
        json.dump(rows, f, indent=2)

    passed = sum(1 for r in rows if r["status_raw"] == "PASS")
    failed = sum(1 for r in rows if r["status_raw"] == "FAIL")
    review = sum(1 for r in rows if r["status_raw"] == "REVIEW")
    print(f"Scanned {len(rows)} controls -> {args.out}")
    print(f"  PASS {passed}   FAIL {failed}   REVIEW {review}")
    for r in rows:
        mark = {"PASS": "OK ", "FAIL": "XX ", "REVIEW": "?? "}[r["status_raw"]]
        print(f"  {mark} {r['rmit_para']:8} {r['control_id']}")


if __name__ == "__main__":
    main()
