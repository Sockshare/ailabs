---
name: iso27001-and-cis-benchmark-auditor
description: Audits Linux, Docker, Kubernetes, and application configurations against ISO/IEC 27001:2022 Annex A controls (A.5–A.8) and CIS Benchmarks (SSH hardening, password policy, file permissions, TLS hygiene). Use when checking systems against ISO 27001 or CIS hardening baselines.
---

# ISO/IEC 27001:2022 & CIS Benchmark Auditor

- **Security Domain:** InfoSec GRC / Benchmarks
- **Standards & Framework:** ISO/IEC 27001:2022 Annex A & CIS Benchmarks
- **Target File Patterns:** `*.conf`, `*.cfg`, `*.yaml`, `*.yml`, `*.json`, `*.sh`, `Dockerfile*`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <config_dir>` to check baseline hardening rules.
2. Map each Pass/Fail control to ISO/IEC 27001:2022 Annex A and CIS Benchmark IDs.
3. Emit a clean executive + engineering remediation table.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `CIS-SSH-ROOT` | **CRITICAL** | SSH Root Login or Password Authentication Enabled | Set PermitRootLogin no and PasswordAuthentication no in sshd_config (CIS Linux). |
| `ISO-A8.24` | **HIGH** | Deprecated Cryptographic / TLS Protocol Enabled | Enforce TLS 1.2 and TLS 1.3 exclusively (ISO 27001 A.8.24). |
| `CIS-PERM` | **HIGH** | World-Writable Permission Granted (chmod 777 / 666) | Apply least-privilege POSIX modes (0600 for secrets, 0750/0755 for directories). |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
