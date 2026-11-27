---
name: soc2-continuous-control-monitor
description: Evaluates application configs, CI/CD logs, and infrastructure policies against AICPA SOC 2 Type I & Type II Trust Services Criteria (CC1–CC9, A1, PI1, C1, P1–P8), flagging missing encryption, audit logging, and change-management approvals with SHA-256 evidence manifests. Use when preparing or verifying SOC 2 readiness.
---

# AICPA SOC 2 Type II Continuous Control Monitor

- **Security Domain:** InfoSec GRC / SOC 2
- **Standards & Framework:** AICPA Trust Services Criteria (Security, Availability, Processing Integrity, Confidentiality, Privacy)
- **Target File Patterns:** `*.yaml`, `*.yml`, `*.json`, `*.tf`, `*.py`, `*.md`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <project_dir>` to gather SOC 2 technical control evidence.
2. Map each check to Trust Services Criteria (CC6, CC7, CC8, A1, C1, P1–P8) and separate True Positives from Compensating Controls.
3. Generate a SHA-256 attested auditor evidence summary.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `SOC2-CC6.1` | **HIGH** | Weak Access Control / Public Endpoint Without Auth Middleware | Enforce MFA/SSO authentication and least-privilege RBAC for CC6.1 compliance. |
| `SOC2-CC7.2` | **MEDIUM** | Audit / Security Event Logging Disabled | Enable tamper-evident security audit logs with >=1-year retention (CC7.2). |
| `SOC2-CC8.1` | **HIGH** | Direct Push to Main / Skipped Change Review Check | Require peer code review and automated CI verification prior to production deploy (CC8.1). |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
