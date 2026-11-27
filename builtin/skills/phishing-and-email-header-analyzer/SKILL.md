---
name: phishing-and-email-header-analyzer
description: Parses raw .eml files and email headers to verify SPF, DKIM, and DMARC alignment, trace Received SMTP relay hops, flag From vs. Reply-To/Return-Path spoofing, and extract suspicious/punycode links. Use when triaging suspected phishing emails.
---

# Phishing & Email Header (.eml) Triage Analyzer

- **Security Domain:** SOC / Email Security
- **Standards & Framework:** RFC 7208 (SPF), RFC 6376 (DKIM), RFC 7489 (DMARC)
- **Target File Patterns:** `*.eml`, `*.msg.txt`, `*headers*.txt`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <eml_file_or_dir>` to parse auth results, hops, and suspicious links.
2. Compare `From:`, `Return-Path:`, and `Reply-To:` domains for spoofing mismatches.
3. Defang all extracted URLs (`hxxp://`) and IPs (`1[.]2[.]3[.]4`) in the final triage report.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `EML-AUTH-FAIL` | **CRITICAL** | SPF / DKIM / DMARC Failure Detected in Authentication-Results | Treat message as spoofed/untrusted; quarantine and inspect sending relay IP. |
| `EML-PUNYCODE` | **HIGH** | Punycode / Homograph Domain (xn--) Detected | Inspect decoded IDN domain for lookalike brand impersonation. |
| `EML-URGENCY` | **MEDIUM** | Credential-Harvesting / Urgent Wire Language Pattern | Correlate with sender domain age and redirect chain before advising user. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
