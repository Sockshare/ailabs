---
name: gdpr-pii-dataflow-lineage-scanner
description: Scans schemas, SQL DDL, API models, and logging statements for personal data fields (email, phone, IP, SSN, address, birthdate), flagging PII logged to plaintext stdout/files or stored without retention/TTL policies. Use when auditing privacy-by-design or GDPR/CCPA data flows.
---

# GDPR & CCPA PII Dataflow Lineage Scanner

- **Security Domain:** InfoSec / Privacy
- **Standards & Framework:** EU GDPR (Art. 5, 25, 32) & CCPA/CPRA
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.sql`, `*.json`, `*.yaml`, `*.yml`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir>` to inventory PII fields and plaintext logging risks.
2. Trace PII collection -> storage -> third-party egress -> deletion lifecycle.
3. Emit a GDPR Article 30 Record of Processing Activities (RoPA) summary table.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `PRIV-LOG-PII` | **HIGH** | Personal Data Potentially Written to Application Logs | Redact or pseudonymize PII before writing structured telemetry or debug logs. |
| `PRIV-SCHEMA-PII` | **INFO** | PII Field Detected in Data Schema (Verify Retention & Encryption) | Document lawful basis, retention TTL, encryption at rest, and DSAR deletion path. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
