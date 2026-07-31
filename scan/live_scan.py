#!/usr/bin/env python3
"""
live_scan.py — Build an AWS snapshot from explicit credentials and evaluate
the 10 RMiT C10/C11 controls. Read-only AWS calls only.

Used by app/local_scanner.py (local Streamlit with a credential form). Kept
separate from aws_control_scan.py so both the CLI and the local UI can share it.
"""

import datetime as dt

MIN_LOG_RETENTION_DAYS = 3 * 365
SENSITIVE_PORTS = {22, 3389, 3306, 5432, 6379, 27017}


def validate_credentials(access_key, secret_key, session_token, region):
    """Lightweight credential check — STS identity only, no resource scan."""
    import boto3
    kw = dict(aws_access_key_id=access_key, aws_secret_access_key=secret_key, region_name=region)
    if session_token:
        kw["aws_session_token"] = session_token
    ident = boto3.Session(**kw).client("sts").get_caller_identity()
    return {"account_id": ident.get("Account")}


def build_snapshot_from_keys(access_key, secret_key, session_token, region):
    import boto3
    kw = dict(aws_access_key_id=access_key, aws_secret_access_key=secret_key, region_name=region)
    if session_token:
        kw["aws_session_token"] = session_token
    sess = boto3.Session(**kw)

    snap = {"region": region, "iam_users": [], "iam_policies": [], "cloudtrail": {},
            "guardduty": {}, "securityhub": {}, "aws_config": {}, "kms": {},
            "s3_buckets": [], "security_groups": [], "errors": [],
            "environments": {"prod_separate_account": None},
            "incident_response": {"cirp_documented": False,
                                  "attestation_note": "CIRP is an organisational control — attest manually."}}

    # Identity check — fails fast on bad credentials.
    ident = sess.client("sts").get_caller_identity()
    snap["account_id"] = ident.get("Account")

    iam = sess.client("iam")
    try:
        for u in iam.list_users().get("Users", []):
            mfa = iam.list_mfa_devices(UserName=u["UserName"]).get("MFADevices", [])
            snap["iam_users"].append({"name": u["UserName"], "mfa_enabled": bool(mfa)})
    except Exception as e:
        snap["errors"].append(f"IAM users: {e}")

    try:
        for p in iam.list_policies(Scope="Local", MaxItems=50).get("Policies", []):
            ver = iam.get_policy_version(PolicyArn=p["Arn"], VersionId=p["DefaultVersionId"])
            doc = ver["PolicyVersion"]["Document"]
            stmts = doc.get("Statement", []) if isinstance(doc, dict) else []
            for stx in (stmts if isinstance(stmts, list) else [stmts]):
                act, res = stx.get("Action"), stx.get("Resource")
                if stx.get("Effect") == "Allow" and act in ("*", ["*"]) and res in ("*", ["*"]):
                    snap["iam_policies"].append({"name": p["PolicyName"]})
    except Exception as e:
        snap["errors"].append(f"IAM policies: {e}")

    try:
        trails = sess.client("cloudtrail").describe_trails().get("trailList", [])
        snap["cloudtrail"] = {"enabled": bool(trails),
                              "multi_region": any(t.get("IsMultiRegionTrail") for t in trails),
                              "log_retention_days": 0}
    except Exception as e:
        snap["cloudtrail"] = {"enabled": False}; snap["errors"].append(f"CloudTrail: {e}")

    try:
        snap["guardduty"]["enabled"] = bool(sess.client("guardduty").list_detectors().get("DetectorIds"))
    except Exception:
        snap["guardduty"]["enabled"] = False
    try:
        sess.client("securityhub").describe_hub(); snap["securityhub"]["enabled"] = True
    except Exception:
        snap["securityhub"]["enabled"] = False
    try:
        recs = sess.client("config").describe_configuration_recorders().get("ConfigurationRecorders", [])
        snap["aws_config"]["enabled"] = bool(recs)
    except Exception:
        snap["aws_config"]["enabled"] = False

    try:
        kms = sess.client("kms"); cmk = 0
        for k in kms.list_keys().get("Keys", [])[:50]:
            if kms.describe_key(KeyId=k["KeyId"])["KeyMetadata"].get("KeyManager") == "CUSTOMER":
                cmk += 1
        snap["kms"] = {"customer_managed_keys": cmk, "aws_managed_only": cmk == 0}
    except Exception as e:
        snap["kms"] = {"customer_managed_keys": 0, "aws_managed_only": True}; snap["errors"].append(f"KMS: {e}")

    try:
        s3 = sess.client("s3")
        for b in s3.list_buckets().get("Buckets", []):
            name = b["Name"]; public = False
            try:
                pab = s3.get_public_access_block(Bucket=name)["PublicAccessBlockConfiguration"]
                public = not all(pab.values())
            except Exception:
                public = True
            snap["s3_buckets"].append({"name": name, "public": public})
    except Exception as e:
        snap["errors"].append(f"S3: {e}")

    try:
        ec2 = sess.client("ec2")
        for sg in ec2.describe_security_groups().get("SecurityGroups", []):
            ingress = []
            for perm in sg.get("IpPermissions", []):
                port = perm.get("FromPort")
                for rng in perm.get("IpRanges", []):
                    ingress.append({"cidr": rng.get("CidrIp"), "port": port})
            snap["security_groups"].append({"id": sg["GroupId"], "ingress": ingress})
    except Exception as e:
        snap["errors"].append(f"EC2/SG: {e}")

    return snap


def run_control_checks(s):
    # --- Control-group checks (RMiT C10/C11) --------------------------------
    # Each maps a clause RANGE to the AWS evidence RegGuard can collect read-only.
    # rmit_para anchors to the FIRST clause of the range (a real REGULATION
    # para_id) so Cortex grading + citation joins still resolve; the full range
    # is shown in the title.

    def env_segregation():
        # 10.7 — correct account/VPC, SG/IAM isolation, subnet & prod/non-prod split
        n_sg = len(s.get("security_groups", []))
        return ("REVIEW",
                f"Verify workloads run in the correct AWS account/VPC with subnet "
                f"segregation, Security Group/IAM isolation and production/non-production "
                f"separation. Observed {n_sg} security group(s); account/VPC topology not "
                f"enumerated in this read-only scan.")

    def patch_eol():
        # 10.17–10.19 — patching & end-of-life
        return ("REVIEW",
                "Requires Amazon Inspector findings and Systems Manager Inventory / Patch "
                "Manager data (AMI currency, OS & package versions, unsupported software) — "
                "not collected in this read-only scan.")

    def cryptography():
        # 10.20–10.23 — encryption at rest/in transit, key management
        k = s.get("kms", {})
        cmk = k.get("customer_managed_keys", 0)
        if k.get("aws_managed_only") or cmk == 0:
            return ("FAIL",
                    "No customer-managed KMS keys — encryption-at-rest key control for "
                    "EBS/RDS/S3/EFS is not established.")
        return ("PASS",
                f"{cmk} customer-managed KMS key(s) available for EBS/RDS/S3/EFS encryption; "
                f"verify SSE, ACM/TLS configuration and Secrets Manager/Parameter Store "
                f"encryption use them.")

    def resilience():
        # 10.24–10.35 — resilience & availability
        return ("REVIEW",
                "Requires EC2 Auto Scaling, Multi-AZ (incl. RDS Multi-AZ), ALB/NLB, "
                "ECS/EKS HA, Route 53 health-check and DR configuration data — not "
                "collected in this read-only scan.")

    def network_security():
        # 10.36–10.43 — network security & resilience
        f = []
        for sg in s.get("security_groups", []):
            for r in sg.get("ingress", []):
                if r.get("cidr") == "0.0.0.0/0" and r.get("port") in SENSITIVE_PORTS:
                    f.append(f"{sg['id']} exposes port {r['port']} to 0.0.0.0/0")
        for b in s.get("s3_buckets", []):
            if b.get("public"):
                f.append(f"S3 '{b['name']}' is public")
        if f:
            return ("FAIL", "Perimeter exposure: " + "; ".join(f) +
                    ". Also verify NACLs, VPC Flow Logs and NAT/PrivateLink design.")
        return ("PASS",
                "No sensitive ports open to the internet and no public S3 buckets; "
                "verify NACLs, VPC Flow Logs and NAT/PrivateLink/VPC-endpoint design.")

    def backup_recovery():
        # 10.44–10.45 — backup & recovery
        return ("REVIEW",
                "Requires AWS Backup jobs/vaults, RDS/EBS snapshot inventory, retention "
                "settings and restore-test evidence — not collected in this read-only scan.")

    def cloud_services_security():
        # 10.50–10.52 — resource config vs AWS best practices
        missing = []
        if not s.get("aws_config", {}).get("enabled"):
            missing.append("AWS Config")
        if not s.get("securityhub", {}).get("enabled"):
            missing.append("Security Hub")
        if missing:
            return ("FAIL",
                    f"Cloud-service security baseline incomplete: {', '.join(missing)} not "
                    f"enabled — resource configuration is not tracked against AWS best "
                    f"practices.")
        return ("PASS",
                "AWS Config and Security Hub enabled — resource configuration is tracked "
                "against AWS best practices (see AWS Artifact for shared responsibility).")

    def iam_access_control():
        # 10.53–10.57 — IAM, least privilege, MFA, activity logging retention
        probs = []
        users = s.get("iam_users", [])
        no_mfa = [u["name"] for u in users if not u.get("mfa_enabled")]
        if no_mfa:
            probs.append(f"{len(no_mfa)} of {len(users)} IAM users lack MFA "
                         f"({', '.join(no_mfa)})")
        wild = [p["name"] for p in s.get("iam_policies", [])]
        if wild:
            probs.append(f"wildcard '*:*' policy: {', '.join(wild)}")
        ct = s.get("cloudtrail", {})
        if not ct.get("enabled"):
            probs.append("CloudTrail disabled — activity not logged")
        elif ct.get("log_retention_days", 0) < MIN_LOG_RETENTION_DAYS:
            probs.append(f"activity-log retention {ct.get('log_retention_days', 0)} days "
                         f"(< 3 years)")
        if probs:
            return ("FAIL", "Access-control gaps: " + "; ".join(probs) +
                    ". Also verify IAM Access Analyzer, instance profiles/roles and "
                    "root-account restrictions.")
        return ("PASS",
                "MFA enforced, no '*:*' policies and activity-log retention >= 3 years; "
                "verify IAM Access Analyzer and root-account restrictions.")

    def cyber_risk_mgmt():
        # 11.1–11.3 — risk inventory & compliance visibility
        missing = []
        if not s.get("aws_config", {}).get("enabled"):
            missing.append("AWS Config")
        if not s.get("securityhub", {}).get("enabled"):
            missing.append("Security Hub")
        if not s.get("guardduty", {}).get("enabled"):
            missing.append("GuardDuty")
        if missing:
            return ("FAIL",
                    f"Cyber risk visibility gaps: {', '.join(missing)} not enabled — "
                    f"resource inventory / compliance dashboards incomplete.")
        return ("PASS",
                "AWS Config, Security Hub and GuardDuty enabled — resource inventory and "
                "compliance dashboards available for cyber risk management.")

    def cyber_operations():
        # 11.8–11.11 — detective controls & vulnerability findings
        missing = []
        if not s.get("guardduty", {}).get("enabled"):
            missing.append("GuardDuty")
        if not s.get("securityhub", {}).get("enabled"):
            missing.append("Security Hub")
        if not s.get("cloudtrail", {}).get("enabled"):
            missing.append("CloudTrail")
        if missing:
            return ("FAIL",
                    f"Cyber operations gaps: {', '.join(missing)} not enabled — "
                    f"detection / vulnerability findings not fully covered.")
        return ("PASS",
                "Detective controls active (GuardDuty, Security Hub, CloudTrail); "
                "verify Amazon Inspector findings and EventBridge security automation.")

    def incident_response():
        # 11.12–11.17 — incident response & recovery
        note = s.get("incident_response", {}).get(
            "attestation_note", "CIRP requires manual attestation.")
        return ("REVIEW",
                note + " Also verify recovery via AWS Backup restore, Systems Manager "
                "Automation and CloudTrail/CloudWatch/EventBridge incident integrations.")

    catalog = [
        ("ENV_SEGREGATION",         "S 10.7",  "Environment Segregation (C10.7)",                       env_segregation),
        ("PATCH_EOL",               "S 10.17", "Patch & End-of-Life (C10.17–10.19)",                    patch_eol),
        ("CRYPTOGRAPHY",            "S 10.20", "Cryptography (C10.20–10.23)",                           cryptography),
        ("RESILIENCE_AVAILABILITY", "S 10.24", "Infrastructure Resilience & Availability (C10.24–10.35)", resilience),
        ("NETWORK_SECURITY",        "S 10.36", "Network Security & Resilience (C10.36–10.43)",          network_security),
        ("BACKUP_RECOVERY",         "S 10.44", "Backup & Recovery (C10.44–10.45)",                      backup_recovery),
        ("CLOUD_SERVICES_SECURITY", "S 10.50", "Cloud Services Security (C10.50–10.52)",                cloud_services_security),
        ("IAM_ACCESS_CONTROL",      "S 10.53", "IAM & Access Control (C10.53–10.57)",                   iam_access_control),
        ("CYBER_RISK_MGMT",         "S 11.1",  "Cyber Risk Management (C11.1–11.3)",                    cyber_risk_mgmt),
        ("CYBER_OPERATIONS",        "S 11.8",  "Cyber Operations (C11.8–11.11)",                        cyber_operations),
        ("INCIDENT_RESPONSE",       "S 11.12", "Incident Response & Recovery (C11.12–11.17)",           incident_response),
    ]
    now = dt.datetime.utcnow().isoformat()
    return [(cid, para, title, *fn(), now) for cid, para, title, fn in catalog]
