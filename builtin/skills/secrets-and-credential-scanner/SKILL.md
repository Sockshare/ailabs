---
name: secrets-and-credential-scanner
description: Scans repositories, config files, scripts, and environment files for hardcoded API keys, private PEM keys, JWTs, cloud access tokens, and database connection strings with passwords. Use when auditing repos for secret leaks prior to commit or release. Do not use for binary asset compression.
---

# Secrets & Credential Leak Scanner

- **Security Domain:** AppSec / Secret Hygiene
- **Standards & Framework:** CWE-798 & OWASP A02/A07
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.json`, `*.yaml`, `*.yml`, `*.env*`, `*.sh`, `*.tf`, `*.cfg`, `*.ini`, `*.md`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir>` to locate secret patterns and high-risk credential literals.
2. Exclude synthetic unit-test placeholders (`example`, `dummy`, `REDACTED`) via contextual review.
3. Check `.gitignore` to confirm `.env`, `*.pem`, and `*.key` files are ignored.
4. Provide concrete rotation steps and secret-manager integration snippets.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `SEC-PEM` | **CRITICAL** | Embedded Private Cryptographic Key Material | Remove private key from source control, rotate immediately, and load from a secrets manager. |
| `SEC-AWS` | **CRITICAL** | Hardcoded AWS Access Key ID | Revoke the IAM access key and migrate to short-lived OIDC / IAM role credentials. |
| `SEC-GH` | **CRITICAL** | Hardcoded GitHub Personal Access Token | Revoke the token in GitHub Settings and inject via runtime environment secret. |
| `SEC-CLOUD` | **HIGH** | Hardcoded Cloud / LLM API Key Literal | Rotate API key immediately and read exclusively from environment variables or Vault. |
| `SEC-DBURI` | **HIGH** | Database Connection URI With Embedded Password | Move database credentials to secret environment variables or IAM database auth. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
