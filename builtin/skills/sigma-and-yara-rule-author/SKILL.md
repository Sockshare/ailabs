---
name: sigma-and-yara-rule-author
description: Authors, lints, and validates Sigma YAML detection rules and YARA file-matching rules, checking required metadata (title, id, status, logsource, detection, level, falsepositives) and performance anti-patterns. Use when writing or reviewing Sigma or YARA detection rules.
---

# Sigma & YARA Detection Rule Author & Linter

- **Security Domain:** SOC / Detection Engineering
- **Standards & Framework:** Sigma Specification & YARA Rule Standard
- **Target File Patterns:** `*.yml`, `*.yaml`, `*.yar`, `*.yara`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <rules_dir>` to validate existing Sigma/YARA rules for syntax and hygiene.
2. For new detections, define logsource, positive trigger conditions, false-positive exclusions, and ATT&CK tags.
3. Include benign + malicious unit-test log samples to verify detection precision.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `DET-SIGMA-FIELDS` | **MEDIUM** | Sigma Rule Missing Recommended False-Positive Documentation | Add a `falsepositives:` list and `level:` severity to reduce SOC alert fatigue. |
| `DET-YARA-PERF` | **MEDIUM** | Potentially Slow Unbounded Regex in YARA Rule | Anchor YARA strings with literal hex/text prefixes before applying regex conditions. |
| `DET-SIGMA-WILD` | **HIGH** | Overly Broad Wildcard-Only Match in Detection Rule | Replace bare wildcard selectors with specific process, path, or command-line tokens. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
