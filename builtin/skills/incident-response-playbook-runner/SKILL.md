---
name: incident-response-playbook-runner
description: Guides structured defensive Incident Response across Preparation, Detection & Analysis, Containment, Eradication, Recovery, and Post-Incident Lessons Learned—producing timestamped timelines, evidence chains of custody, and executive blameless post-mortems. Use when managing or documenting a security incident.
---

# NIST SP 800-61 Incident Response Playbook Runner

- **Security Domain:** SOC / Incident Response
- **Standards & Framework:** NIST SP 800-61 Rev. 3 & SANS PICERL
- **Target File Patterns:** `*.md`, `*.json`, `*.log`, `*.txt`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <incident_dir>` to inspect notes/logs for uncontained indicators.
2. Walk through PICERL phases: Triage Severity -> Containment -> Evidence Preservation (SHA-256) -> Eradication -> Recovery.
3. Generate a structured Executive Post-Mortem with 5-Whys Root Cause Analysis and measurable action items.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `IR-UNCONTAINED` | **HIGH** | Active Compromise / Unrevoked Credential Indicator in Incident Notes | Execute immediate containment: revoke sessions/tokens, isolate affected host/VPC, preserve volatile evidence. |
| `IR-NO-HASH` | **MEDIUM** | Evidence File Referenced Without SHA-256 Chain-of-Custody Hash | Compute and log SHA-256 digests for all preserved forensic artifacts. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
