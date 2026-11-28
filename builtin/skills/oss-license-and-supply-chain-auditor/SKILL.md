---
name: oss-license-and-supply-chain-auditor
description: Audits dependency manifests (requirements.txt, package.json, pyproject.toml, Cargo.toml, go.mod) for unpinned wildcard versions, suspicious npm preinstall/postinstall shell hooks, insecure HTTP package URLs, and copyleft GPL/AGPL license declarations. Use before shipping or adding third-party packages.
---

# OSS License & Dependency Supply-Chain Auditor

- **Domain:** Supply Chain & CI/CD
- **Standards & Framework:** SPDX License Hygiene & OpenSSF Supply Chain Best Practices
- **Target File Patterns:** `requirements*.txt`, `package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, `Pipfile`, `LICENSE*`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir> --verify-determinism` to detect deterministic findings.
2. Inspect each flagged line in context to verify true positives vs. intentional test fixtures.
3. Apply minimal surgical fixes and re-run `scripts/audit.py` to confirm resolution.

## Automated CLI Scanner (`scripts/audit.py`)
```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Remediation |
| :--- | :--- | :--- | :--- |
| `OSS-INSTALL-HOOK` | **CRITICAL** | Suspicious Package Lifecycle Script Invoking Network Download or Shell | Inspect and remove arbitrary shell/download install hooks; run npm with --ignore-scripts in CI. |
| `OSS-UNPINNED-STAR` | **MEDIUM** | Wildcard or 'latest' Floating Dependency Version | Pin exact semantic versions and commit lockfiles (package-lock.json / poetry.lock) with SHA hashes. |
| `OSS-HTTP-DEP` | **HIGH** | Cleartext HTTP Dependency Source URL | Fetch dependencies strictly over HTTPS with hash verification. |
| `OSS-COPYLEFT-CHECK` | **INFO** | Strong Copyleft License Reference Detected (AGPL / GPL) | Verify license compatibility with your organization's distribution and commercial terms. |
