---
name: web-headers-and-tls-posture-auditor
description: Audits web server configurations and backend frameworks (Flask, FastAPI, Express, Nginx, Caddy, Python HTTP) for wildcard CORS with credentials, insecure cookie flags, disabled TLS certificate verification, and weak SSL/TLS protocol versions. Use when hardening web APIs and reverse proxies.
---

# Web Security Headers, Cookies & TLS Posture Auditor

- **Domain:** AppSec & SAST
- **Standards & Framework:** OWASP Secure Headers Project & Mozilla TLS Guidelines
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.conf`, `*.nginx`, `*.yaml`, `*.yml`, `*.json`, `*.html`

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
| `WEB-TLS-NOVERIFY` | **CRITICAL** | Disabled TLS Certificate Verification (verify=False / rejectUnauthorized: false) | Enable strict TLS certificate verification and configure trusted CA bundles instead of disabling validation. |
| `WEB-CORS-CREDS-STAR` | **HIGH** | Overly Permissive CORS Wildcard Near Credentials Configuration | Never combine wildcard '*' origins with credentials; allowlist exact trusted origins explicitly. |
| `WEB-COOKIE-INSECURE` | **MEDIUM** | Cookie Configured With HttpOnly=False or Secure=False | Set HttpOnly=True, Secure=True, and SameSite=Lax/Strict on all session and authentication cookies. |
| `WEB-WEAK-TLS` | **HIGH** | Deprecated SSL/TLS Protocol Version (SSLv2 / SSLv3 / TLSv1.0 / TLSv1.1) | Enforce TLS 1.2+ (prefer TLS 1.3) across all reverse proxies and HTTP clients. |
