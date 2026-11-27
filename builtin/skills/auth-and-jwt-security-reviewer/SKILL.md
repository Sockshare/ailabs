---
name: auth-and-jwt-security-reviewer
description: Audits authentication middleware, OAuth2/OIDC flows, JWT verification (alg:none, disabled signature checks, missing exp/aud/iss validation), CSRF protections, and session cookie flags (HttpOnly, Secure, SameSite). Use when reviewing login, session, or token-verification code. Do not use for frontend layout tweaks.
---

# Authentication, OAuth2 & JWT Security Reviewer

- **Security Domain:** AppSec / Identity
- **Standards & Framework:** OWASP A01/A07 & RFC 8725 (JWT BCP)
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.go`, `*.java`, `*.rb`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir>` to flag JWT, session cookie, CORS, and timing flaws.
2. Verify every protected route enforces both authentication (who is the caller) and authorization (can they act on this resource).
3. Confirm JWT validation checks `exp`, `iss`, `aud`, and pinned asymmetric algorithms (`RS256`/`ES256`).

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `AUTH-JWT-NOVERIFY` | **CRITICAL** | JWT Signature Verification Disabled | Enforce explicit asymmetric algorithm allowlist (RS256/ES256) and mandatory signature verification. |
| `AUTH-COOKIE` | **HIGH** | Session Cookie Missing Secure / HttpOnly / SameSite Flags | Set HttpOnly=True, Secure=True, and SameSite='Lax' or 'Strict' on all session cookies. |
| `AUTH-CORS` | **HIGH** | Wildcard CORS With Credentials Allowed | Restrict CORS origins to an explicit allowlist whenever credentials or cookies are used. |
| `AUTH-PASS-COMPARE` | **MEDIUM** | Non-Constant-Time Secret / Token Comparison | Use hmac.compare_digest() or crypto.timingSafeEqual() to prevent timing side-channels. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
