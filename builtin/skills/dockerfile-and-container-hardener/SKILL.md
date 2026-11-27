---
name: dockerfile-and-container-hardener
description: Audits Dockerfiles and docker-compose files for root execution, unpinned :latest base images, curl|sh remote scripts, leaked build secrets in ENV/ARG, exposed Docker socket mounts, and missing multi-stage/distroless hardening. Use when reviewing Dockerfiles or container configs.
---

# Dockerfile & Container Image Hardener

- **Security Domain:** CloudSec / Containers
- **Standards & Framework:** CIS Docker Benchmark & NIST SP 800-190
- **Target File Patterns:** `Dockerfile*`, `*.dockerfile`, `docker-compose*.yml`, `docker-compose*.yaml`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir>` on all Dockerfiles and compose manifests.
2. Confirm every Dockerfile switches to a non-root `USER` and includes a `HEALTHCHECK` or minimal distroless runtime stage.
3. Produce a hardened multi-stage Dockerfile recommendation.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `DKR-LATEST` | **MEDIUM** | Unpinned Base Image Tag (:latest or untagged) | Pin base images to an immutable digest (`@sha256:...`) or exact patch version. |
| `DKR-CURLSH` | **HIGH** | Unverified Pipe-to-Shell Download in Image Build | Download versioned artifacts, verify SHA-256 checksums, then install cleanly. |
| `DKR-SOCK` | **CRITICAL** | Docker Socket Mounted Into Container | Never mount docker.sock into application containers; it grants host-root equivalence. |
| `DKR-SECRET` | **HIGH** | Secret Passed via Dockerfile ENV/ARG | Use BuildKit `--mount=type=secret` and runtime secret injection instead of baked ENV/ARG layers. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
