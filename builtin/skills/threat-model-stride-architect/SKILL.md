---
name: threat-model-stride-architect
description: Analyzes repository structure, API boundaries, data stores, and trust zones to produce a complete STRIDE threat model (Spoofing, Tampering, Repudiation, Information Disclosure, DoS, Elevation of Privilege), Mermaid data-flow diagram, and prioritized controls. Use when threat-modeling an app or design doc.
---

# STRIDE Threat Modeling & Architecture Reviewer

- **Security Domain:** AppSec / Architecture
- **Standards & Framework:** STRIDE, OWASP Threat Modeling & PASTA
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.yaml`, `*.yml`, `*.json`, `*.md`, `*.tf`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <repo_dir>` to map entry points, storage boundaries, and external integrations.
2. Draw a Mermaid data-flow diagram marking trust boundaries (Public/Client -> App -> Storage/External APIs).
3. Evaluate every crossing against all 6 STRIDE categories and assign Likelihood, Impact, and Concrete Mitigations.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `TM-ENTRY` | **INFO** | External HTTP/API Entry Point Discovered | Document trust boundary crossing, authn/authz controls, and input validation. |
| `TM-STORE` | **INFO** | Data Persistence / Storage Boundary Discovered | Verify encryption at rest, access control isolation, and backup/audit logging. |
| `TM-SUBPROC` | **MEDIUM** | Subprocess / External Command Execution Boundary | Enforce command allowlisting, argument isolation, and least-privilege OS user. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
