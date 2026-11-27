---
name: llm-prompt-injection-redteam-tester
description: Evaluates local LLM applications and system prompts against OWASP LLM Top 10 prompt injection, indirect RAG injection, synthetic canary leakage, and unauthorized tool coercion—producing defense-in-depth hardening patches (XML data isolation, PreToolUse allowlists, output redactors). Use for defensive QA of your own AI apps.
---

# Defensive LLM Prompt-Injection & Guardrail Evaluator

- **Security Domain:** AI / LLM Security
- **Standards & Framework:** OWASP LLM Top 10 (LLM01, LLM02, LLM06, LLM07)
- **Target File Patterns:** `*.py`, `*.js`, `*.ts`, `*.md`, `*.json`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <llm_app_dir>` to locate prompt-injection and agency weaknesses.
2. Run the built-in AiLabs **AI Guardrails Lab** tab against local Ollama with synthetic canaries (`CANARY-...`) to compare Raw vs. 4-Layer Hardened defenses.
3. Verify XML data isolation, PreToolUse tool allowlists, and output secret redaction.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `LLM01-CONCAT` | **HIGH** | Direct Unescaped User Input Concatenated Into System Prompt | Separate system instructions from user/document data using strict role boundaries and XML delimiters. |
| `LLM02-SECRET-SYS` | **HIGH** | Secret / API Key Interpolated Into LLM System Prompt | Never place real credentials in prompts; keep secrets strictly inside backend tool handlers. |
| `LLM06-NO-HOOK` | **MEDIUM** | Tool Execution Loop Without Explicit Pre-Execution Allowlist Check | Add a deterministic PreToolUse allowlist/policy check before executing mutating tools. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
