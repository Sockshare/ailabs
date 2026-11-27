---
name: mitre-attack-mapper
description: Maps security alerts, incident timelines, log excerpts, or vulnerability reports to MITRE ATT&CK tactics and techniques (Txxxx) and recommends concrete MITRE D3FEND detection & hardening countermeasures. Use when mapping threats or detections to MITRE ATT&CK.
---

# MITRE ATT&CK & D3FEND Threat Mapper

- **Security Domain:** SOC / Threat Intelligence
- **Standards & Framework:** MITRE ATT&CK Enterprise v15 & MITRE D3FEND
- **Target File Patterns:** `*.log`, `*.json`, `*.md`, `*.txt`, `*.yml`, `*.yaml`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <evidence_dir>` to detect candidate ATT&CK technique indicators.
2. Build a Tactic -> Technique ID -> Evidence -> D3FEND Countermeasure coverage matrix.
3. Identify detection blind spots where additional telemetry or Sigma rules are required.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `ATT-T1110` | **HIGH** | T1110 Brute Force / Credential Stuffing Indicator | D3FEND D3-AL (Account Locking), MFA enforcement, and adaptive rate limiting. |
| `ATT-T1059` | **HIGH** | T1059 Command & Scripting Interpreter Activity | D3FEND D3-PSA (Process Spawn Analysis) & Application Allowlisting. |
| `ATT-T1078` | **MEDIUM** | T1078 Valid Accounts / Cloud Token Abuse Indicator | D3FEND D3-UAC (User Account Control), conditional access, and short-lived tokens. |
| `ATT-T1567` | **HIGH** | T1567 Exfiltration Over Web Service / Cloud Storage | D3FEND D3-OTF (Outbound Traffic Filtering), VPC-SC egress controls, and DLP. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
