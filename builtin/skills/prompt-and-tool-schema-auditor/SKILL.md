---
name: prompt-and-tool-schema-auditor
description: Audits SKILL.md files, system prompt templates, and MCP tool schema JSON files for missing YAML metadata, overly vague tool descriptions, missing inputSchema constraints, unbounded wildcard permissions, and excessive prompt token bloat. Use when hardening agent skills and MCP servers.
---

# LLM Prompt, Skill & MCP Tool Schema Auditor

- **Domain:** AI & Data Engineering
- **Standards & Framework:** Agentic Prompt Hygiene & Structured Tool Schema Design
- **Target File Patterns:** `SKILL.md`, `*.json`, `*.py`, `*.md`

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
| `PROMPT-OVERLONG-BLOCK` | **MEDIUM** | Potential Unbounded Wildcard Tool Permission (*) | Enumerate explicit least-privilege tool allowlists rather than granting '*' wildcard access. |
| `PROMPT-UNSAFE-EVAL-DIRECTIVE` | **HIGH** | Prompt Instructs Ignoring Safety or Skipping Verification | Preserve explicit confirmation gates before destructive operations and follow defense-in-depth rules. |
| `SCHEMA-EMPTY-DESC` | **LOW** | Empty Tool or Skill Description Field | Provide a clear, trigger-specific description stating when to use and when NOT to use the skill or tool. |
