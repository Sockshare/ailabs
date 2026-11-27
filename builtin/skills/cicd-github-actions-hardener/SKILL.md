---
name: cicd-github-actions-hardener
description: Audits .github/workflows/*.yml files for unpinned third-party actions (mutable tags instead of commit SHAs), pull_request_target script injection, excessive GITHUB_TOKEN write-all permissions, and unsafe expression interpolation. Use when reviewing CI/CD workflow files.
---

# CI/CD & GitHub Actions Pipeline Hardener

- **Security Domain:** Supply Chain / CI/CD
- **Standards & Framework:** OWASP CI/CD Top 10 & OpenSSF Scorecard
- **Target File Patterns:** `*.yml`, `*.yaml`

## Execution Workflow
1. Run `python3 scripts/audit.py --target .github/workflows` to detect CI/CD supply-chain hazards.
2. Verify every workflow declares explicit minimal `permissions:` and pins third-party actions to commit SHAs.
3. Output a hardened workflow YAML diff.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `CICD-UNPINNED` | **HIGH** | Third-Party Action Pinned to Mutable Tag Instead of Full Commit SHA | Pin external actions to an immutable 40-character commit SHA with version comment. |
| `CICD-PRT` | **CRITICAL** | High-Risk pull_request_target Trigger | Avoid checking out untrusted fork PR code under pull_request_target with write tokens/secrets. |
| `CICD-INJ` | **CRITICAL** | Direct GitHub Expression Interpolation Inside Shell run: Block | Pass untrusted event strings via environment variables (`env:`) and quote them in bash. |
| `CICD-PERM` | **HIGH** | Overbroad GITHUB_TOKEN permissions: write-all | Set top-level `permissions: read-all` or `{}` and grant minimal job-level scopes. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
