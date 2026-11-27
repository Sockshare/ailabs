---
name: nist-csf-and-800-53-mapper
description: Maps technical security configurations, code findings, and operational controls to NIST Cybersecurity Framework 2.0 functions and NIST SP 800-53 Rev. 5 control families (AC, AU, CM, IA, IR, RA, SC, SI). Use when creating NIST compliance crosswalks or control gap analyses.
---

# NIST CSF 2.0 & SP 800-53 Rev. 5 Control Mapper

- **Security Domain:** InfoSec GRC / NIST
- **Standards & Framework:** NIST CSF 2.0 (GV, ID, PR, DE, RS, RC) & NIST SP 800-53 Rev. 5
- **Target File Patterns:** `*.yaml`, `*.yml`, `*.json`, `*.tf`, `*.py`, `*.md`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <dir>` to collect baseline technical control evidence.
2. Crosswalk every finding to NIST CSF 2.0 Category + NIST SP 800-53 Rev. 5 Control ID.
3. Output a structured gap analysis and prioritized remediation roadmap.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `NIST-AC` | **HIGH** | Access Control Policy Gap (AC-3 / PR.AA) | Enforce least-privilege access control policies aligned to NIST AC-3 / AC-6. |
| `NIST-SC` | **HIGH** | System & Communications Protection Gap (SC-8 / SC-28) | Enforce FIPS-validated TLS in transit (SC-8) and encryption at rest (SC-28). |
| `NIST-SI` | **MEDIUM** | System & Information Integrity Gap (SI-2 / SI-10) | Enforce strict input validation (SI-10) and automated vulnerability patching (SI-2). |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
