---
name: zero-standing-privilege-checker
description: Audits service-account and machine-role access definitions to ensure zero standing human membership in production automation groups, enforcing machine-only lockdown tiers (L0–L6) and flagging untagged zero-human groups for review. Use when verifying zero-standing-privilege or service-account isolation.
---

# Zero-Standing-Privilege (ZSP) & Machine Role Lockdown Checker

- **Security Domain:** InfoSec / Zero Trust Identity
- **Standards & Framework:** Zero Standing Privilege (ZSP) & Service Account Isolation
- **Target File Patterns:** `*.json`, `*.yaml`, `*.yml`, `*.tf`, `*.csv`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <iam_dir>` to check service roles and automation groups.
2. Separate compliant locked machine roles, violating human-populated roles, and untagged Review-Required groups.
3. Produce a Zero-Standing-Privilege remediation report.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `ZSP-HUMAN-IN-SVC` | **CRITICAL** | Human Member Found Inside Machine/Service Role Group | Remove standing human members from machine-only roles; require JIT break-glass elevation. |
| `ZSP-UNLOCKED` | **HIGH** | Service Role Missing Machine-Only Enforcement Flag | Enable strict machine-only lockdown enforcement on production service roles. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
