---
name: siem-log-and-ioc-hunter
description: Parses auth logs, web access logs, firewall logs, Linux syslogs, and cloud audit JSON logs to extract Indicators of Compromise (IPs, URLs, domains, file hashes), detect brute-force/scanning/privilege-escalation bursts, and build chronological attack timelines. Use when triaging logs or hunting suspicious activity.
---

# SIEM Log Analyzer & IoC Threat Hunter

- **Security Domain:** SOC / Blue Team
- **Standards & Framework:** NIST SP 800-92 & Diamond Model
- **Target File Patterns:** `*.log`, `*.txt`, `*.json`, `*.jsonl`, `*.csv`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <logs_dir>` to extract high-signal log anomalies and unique IoCs.
2. Group events by timestamp, actor/IP, and target asset to construct a chronological timeline.
3. Export structured IoC table (IPs, URLs, accounts, hashes) for SIEM blocklists and follow-up investigation.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `SOC-BRUTE` | **HIGH** | Repeated Authentication Failure / Brute-Force Pattern | Correlate source IP frequency, check for subsequent successful login, and block/rate-limit offending sources. |
| `SOC-WEB-PROBE` | **HIGH** | Suspicious Web Traversal / SQLi / Shell Probe in Access Log | Verify HTTP response code (200 vs 403/404) and inspect backend app logs for exploitation. |
| `SOC-PRIVESC` | **CRITICAL** | Suspicious Sudo / Root Escalation or Shadow Access | Validate against approved change tickets and isolate host if unauthorized. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
