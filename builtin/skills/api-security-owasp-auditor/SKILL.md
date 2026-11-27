---
name: api-security-owasp-auditor
description: Audits REST, GraphQL, gRPC, and OpenAPI 3.x services against OWASP API Security Top 10: BOLA/IDOR, Broken Function-Level Authorization (BFLA), Mass Assignment, missing rate limits, and excessive data exposure. Use when auditing API specs or backend route handlers. Do not use for static HTML pages.
---

# OWASP API Security Top 10 Auditor

- **Security Domain:** AppSec / API Security
- **Standards & Framework:** OWASP API Security Top 10 (2023)
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.yaml`, `*.yml`, `*.json`, `*.go`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir>` to inventory API routes, schemas, and high-risk patterns.
2. Map each endpoint to its required authentication scheme, object-level authorization check (BOLA), and function-level role (BFLA).
3. Flag mass-assignment bindings, missing pagination limits, and verbose error responses.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `API1-BOLA` | **HIGH** | Object-ID Route Parameter Potentially Missing Ownership Check | Verify server-side ownership/tenant ACL check comparing resource owner against authenticated principal. |
| `API3-MASS` | **HIGH** | Potential Mass Assignment From Raw Request Body | Explicitly allowlist editable fields via typed Pydantic/Zod schemas before persistence. |
| `API4-LIMIT` | **MEDIUM** | Unbounded Query / Pagination Limit | Enforce strict page size caps, request body size limits, and per-principal rate limiting. |
| `API8-DEBUG` | **HIGH** | Debug Mode Enabled in Web Service | Disable debug mode and stack-trace exposure in production deployments. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
