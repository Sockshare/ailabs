---
name: owasp-top10-code-auditor
description: Performs static source-to-sink security reviews across Python, JavaScript, TypeScript, Go, and Java codebases mapped to OWASP Top 10 & ASVS 5.0 (SQLi, DOM XSS, SSRF, Command Injection, Path Traversal, Unsafe Deserialization). Use when auditing application source code for vulnerabilities. Do not use for UI styling.
---

# OWASP Top 10 & ASVS 5.0 Code Auditor

- **Security Domain:** AppSec / SAST
- **Standards & Framework:** OWASP Top 10 (2021) & OWASP ASVS 5.0
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.jsx`, `*.tsx`, `*.go`, `*.java`, `*.php`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir>` to enumerate candidate OWASP Top 10 sinks.
2. Trace each hit backward from sink to entry point (HTTP route / CLI arg / file read) to eliminate dead code and false positives.
3. Verify whether parameterized queries, strict escaping, or authorization middleware mitigate the sink.
4. Emit a prioritized Markdown + canonical SHA-256 JSON remediation report with exact `file://` line references.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `OWASP-A03-CMD` | **CRITICAL** | OS Command Injection via shell=True / os.system | Pass argument arrays with shell=False and strictly allowlist user inputs. |
| `OWASP-A03-SQL` | **HIGH** | Potential String-Formatted SQL Query | Use parameterized prepared statements with bind placeholders. |
| `OWASP-A03-XSS` | **HIGH** | Unsafe DOM Sink (innerHTML / dangerouslySetInnerHTML / eval) | Use textContent, strict DOM sanitization, or framework auto-escaping. |
| `OWASP-A08-DESER` | **CRITICAL** | Unsafe Deserialization (pickle / yaml.load without SafeLoader) | Use JSON or yaml.safe_load() for untrusted data. |
| `OWASP-A10-SSRF` | **MEDIUM** | Outbound HTTP Request Without Explicit Host Allowlist | Validate target scheme/host against an allowlist and block private RFC1918/metadata IPs. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
