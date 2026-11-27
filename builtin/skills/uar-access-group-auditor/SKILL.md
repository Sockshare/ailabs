---
name: uar-access-group-auditor
description: Audits JSON/CSV/YAML identity group rosters and RBAC manifests to identify inactive/former accounts, standing admin privileges vs. just-in-time eligible access, excessive nested group inheritance, and Segregation of Duties conflicts. Use when conducting User Access Reviews on exported identity rosters.
---

# User Access Review (UAR) & Identity Group Auditor

- **Security Domain:** InfoSec / Identity Governance
- **Standards & Framework:** Least Privilege, Segregation of Duties (SoD) & Quarterly UAR
- **Target File Patterns:** `*.json`, `*.csv`, `*.yaml`, `*.yml`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <roster_dir>` on exported JSON/CSV/YAML access group files.
2. Classify principals into Approved, Review Required, and Denied cohorts with explicit justification.
3. Output a SHA-256 attested UAR summary and Denied Principals CSV.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `UAR-INACTIVE` | **CRITICAL** | Terminated / Inactive / Former User Retained in Access Roster | Revoke access immediately and reconcile identity provider offboarding automation. |
| `UAR-SHARED` | **HIGH** | Shared / Generic Human Account in Privileged Role | Replace shared human logins with individual named identities and audit attribution. |
| `UAR-STANDING` | **MEDIUM** | Permanent Standing Admin Assignment Without Expiry | Convert standing admin entitlements to time-bound Just-in-Time (JIT) approval workflows. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
