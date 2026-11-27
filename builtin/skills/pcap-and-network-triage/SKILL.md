---
name: pcap-and-network-triage
description: Analyzes exported PCAP text summaries, Zeek/Suricata JSON logs, and netflow CSVs to spot DNS tunneling (high-entropy long subdomains), periodic C2 beaconing, cleartext credentials, and unusual outbound ports. Use when triaging network capture summaries or Zeek logs.
---

# Network Telemetry, Zeek & PCAP Summary Triage

- **Security Domain:** SOC / Network Security
- **Standards & Framework:** NIST SP 800-94 & Zeek Network Telemetry
- **Target File Patterns:** `*.log`, `*.json`, `*.jsonl`, `*.csv`, `*.txt`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <net_logs_dir>` to flag DNS anomalies, cleartext auth, and unusual ports.
2. Aggregate top talkers by bytes transferred and connection interval regularity.
3. Deliver a concise network containment and firewall-hardening summary.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `NET-DNS-TUNNEL` | **HIGH** | Long High-Entropy Subdomain (Possible DNS Tunneling) | Inspect TXT/NULL DNS query volume and block unauthorized external DNS resolvers. |
| `NET-CLEARTEXT` | **HIGH** | Cleartext Legacy Protocol Traffic (Telnet/FTP/HTTP Basic Auth) | Migrate services to SSH/SFTP/TLS 1.3 and rotate any credentials sent in cleartext. |
| `NET-C2-PORT` | **MEDIUM** | Unusual Non-Standard Outbound Port Indicator | Verify owning process on source host and restrict egress firewall policy. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
