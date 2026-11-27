---
name: vuln-sla-and-7gate-validator
description: Audits vulnerability ticket exports (CSV/JSON) against severity-based remediation SLAs (Critical 7d/14d, High 30d, Medium 90d) and applies a structured 7-Gate False-Positive validation checklist (prod scope, reachability, auth gate, compensating control, exploitability) to separate True Positives from False Positives. Use for vuln SLA & triage.
---

# Vulnerability SLA Tracker & 7-Gate False-Positive Validator

- **Security Domain:** InfoSec / Vulnerability Management
- **Standards & Framework:** CVSS v4.0, CISA KEV & 7-Gate Adversarial False-Positive Triage
- **Target File Patterns:** `*.json`, `*.csv`, `*.md`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <vuln_exports_dir>` to flag SLA breaches and high-severity open items.
2. Evaluate every finding through the 7-Gate Adversarial Checklist (1. Prod vs Non-Prod, 2. File Exists at HEAD, 3. Reachable Entry Point, 4. Auth/ACL Barrier, 5. Compensating Control, 6. Data Sensitivity, 7. Exploitable Sink).
3. Label each finding definitively as TRUE POSITIVE or FALSE POSITIVE with line-level evidence.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `VULN-OVERDUE` | **CRITICAL** | Overdue / SLA-Breached High or Critical Vulnerability Indicator | Escalate breached Critical/High vulnerabilities immediately with remediation owner and ETA. |
| `VULN-KEV` | **CRITICAL** | Known Exploited Vulnerability (KEV) / Active Exploitation Flag | Prioritize emergency patching or compensating WAF/network containment within 24–72 hours. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
