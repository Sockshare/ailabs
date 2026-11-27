---
name: gcp-iam-and-vpcsc-auditor
description: Audits GCP IAM bindings, Terraform/YAML cloud configs, VPC firewall rules, and VPC Service Controls perimeters for primitive roles (roles/owner, roles/editor), allUsers/allAuthenticatedUsers exposure, service-account key sprawl, and overbroad perimeter bypasses. Use when reviewing GCP cloud security configurations.
---

# GCP IAM, Firewall & VPC Service Controls Auditor

- **Security Domain:** CloudSec / GCP
- **Standards & Framework:** CIS Google Cloud Platform Foundation Benchmark
- **Target File Patterns:** `*.tf`, `*.yaml`, `*.yml`, `*.json`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <gcp_config_dir>` to inspect IAM, VPC firewalls, and VPC-SC policies.
2. Verify VPC Service Controls perimeters enforce restricted services and minimize egress/ingress wildcards.
3. Produce prioritized least-privilege IAM and firewall remediation patches.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `GCP-PRIM-ROLE` | **HIGH** | Primitive IAM Role Binding (roles/owner or roles/editor) | Replace primitive roles with predefined or custom least-privilege IAM roles. |
| `GCP-PUBLIC` | **CRITICAL** | Public Principal Binding (allUsers / allAuthenticatedUsers) | Remove public bindings unless explicitly serving intentional public static assets. |
| `GCP-SA-KEY` | **HIGH** | Static Service Account Key Resource Provisioned | Prefer Workload Identity Federation and short-lived impersonation over static JSON keys. |
| `GCP-FW-OPEN` | **HIGH** | Overly Broad VPC Firewall Source Range (0.0.0.0/0) | Use Identity-Aware Proxy (IAP 35.235.240.0/20) or private VPC ranges for admin ports. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
