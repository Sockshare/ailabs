---
name: terraform-iac-security-scanner
description: Audits Terraform (.tf / .tfvars) modules for public S3/GCS buckets, unrestricted 0.0.0.0/0 SSH/RDP/DB ingress, unencrypted disks/databases, disabled logging, and hardcoded secrets. Use when auditing Terraform infrastructure code.
---

# Terraform IaC Security & Misconfiguration Scanner

- **Security Domain:** CloudSec / IaC
- **Standards & Framework:** CIS Cloud Benchmarks & Checkov/TFSec Baseline
- **Target File Patterns:** `*.tf`, `*.tfvars`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <tf_dir>` to identify IaC security misconfigurations.
2. Cross-check ingress ports (22, 3389, 5432, 3306, 6379) to prioritize critical internet exposure.
3. Provide concrete Terraform diff snippets to remediate each finding.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `TF-OPEN-CIDR` | **HIGH** | Unrestricted 0.0.0.0/0 or ::/0 Ingress CIDR | Restrict security group / firewall ingress CIDRs to trusted corporate or load-balancer ranges. |
| `TF-PUB-BUCKET` | **CRITICAL** | Public Cloud Storage ACL / Uniform Access Disabled | Enforce public access blocks and Uniform Bucket-Level Access. |
| `TF-NO-ENC` | **HIGH** | Storage / Database Encryption Explicitly Disabled | Enable KMS encryption at rest and enforce TLS/SSL in transit. |
| `TF-NO-LOG` | **MEDIUM** | Audit / Flow Logging Disabled | Enable cloud audit and VPC flow logs with immutable retention. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
