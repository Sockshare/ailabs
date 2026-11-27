---
name: aws-iam-least-privilege-auditor
description: Audits AWS IAM JSON/YAML/Terraform policies and trust relationships for wildcard actions/resources (*:*), iam:PassRole privilege escalation chains, overly broad AssumeRole trusts, and missing MFA conditions. Use when auditing AWS IAM policies or CloudFormation/Terraform IAM modules.
---

# AWS IAM Least-Privilege & Trust Policy Auditor

- **Security Domain:** CloudSec / AWS
- **Standards & Framework:** CIS AWS Foundations & AWS Well-Architected Security
- **Target File Patterns:** `*.json`, `*.yaml`, `*.yml`, `*.tf`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <dir>` to extract IAM policy risks across JSON/YAML/TF files.
2. Check each wildcard or escalation action for compensating Condition keys (`aws:PrincipalOrgID`, `aws:MultiFactorAuthPresent`).
3. Draft least-privilege replacement IAM statements.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `AWS-IAM-WILD` | **CRITICAL** | Wildcard Action or AdministratorAccess Policy | Scope IAM Action and Resource ARNs to minimum required operations and specific resource ARNs. |
| `AWS-IAM-PRIVESC` | **HIGH** | High-Risk IAM Privilege Escalation Action | Constrain iam:PassRole and policy mutation permissions with Resource conditions and Permission Boundaries. |
| `AWS-TRUST-ALL` | **CRITICAL** | Overly Broad Principal Wildcard in Trust/Resource Policy | Restrict Principal to explicit AWS Account IDs, IAM role ARNs, or aws:PrincipalOrgID conditions. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
