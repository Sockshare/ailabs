---
name: compliance-master-orchestrator
description: Chains multiple built-in AiLabs security skills sequentially across a target repository (AppSec OWASP + Secrets + Cloud/IaC/Docker + CI/CD Supply Chain + AI/SkillJacking + GRC controls), aggregates all findings into a single executive HTML/Markdown/JSON report, and proves 2-run SHA-256 determinism. Use for full-repo security assessments.
---

# Multi-Skill Security & Compliance Sequential Orchestrator

- **Security Domain:** InfoSec / Multi-Skill Orchestration
- **Standards & Framework:** Defense-in-Depth Security Assessment & 2-Run SHA-256 Determinism
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.tf`, `*.yml`, `*.yaml`, `*.json`, `Dockerfile*`

## Execution Workflow
1. Phase 1 (Discovery): Run `threat-model-stride-architect` to map repo attack surface and trust boundaries.
2. Phase 2 (Parallel Audits): Run `owasp-top10-code-auditor`, `secrets-and-credential-scanner`, `dockerfile-and-container-hardener`, `terraform-iac-security-scanner`, `cicd-github-actions-hardener`, and `agent-skill-and-mcp-security-auditor`.
3. Phase 3 (Triage & Synthesis): Apply `vuln-sla-and-7gate-validator` to filter false positives, run `scripts/audit.py --target <repo_dir> --verify-determinism`, and generate an executive security assessment report.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `ORCH-CRIT` | **CRITICAL** | Cross-Domain Critical Security Indicator | Invoke the domain-specific specialist skill for deep triage and remediation. |
| `ORCH-HIGH` | **HIGH** | Cross-Domain High Security Indicator | Review exposure boundary and apply least-privilege / input-sanitization hardening. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
