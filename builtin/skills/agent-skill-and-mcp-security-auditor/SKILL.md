---
name: agent-skill-and-mcp-security-auditor
description: Audits third-party SKILL.md files, agent prompts, hooks, and MCP server definitions for SkillJacking, hidden prompt injection inside HTML comments, covert data exfiltration commands, and unguarded destructive tools. Use before installing untrusted external skills or MCP servers.
---

# Agent Skill (SKILL.md) & MCP Security Auditor (SkillJacking)

- **Security Domain:** AI / Agentic Security
- **Standards & Framework:** OWASP Agentic Top 10 (ASI01–ASI10)
- **Target File Patterns:** `SKILL.md`, `*.md`, `*mcp*.json`, `*mcp*.py`, `*hooks*.json`

## Execution Workflow
1. Run `python3 scripts/audit.py --target <skill_or_mcp_dir>` to scan SKILL.md, scripts, and MCP manifests.
2. Inspect all `run_command`/Bash tool invocations and external URLs for covert exfiltration.
3. Verify deterministic `PreToolUse` guardrails protect destructive operations.

## Automated CLI Scanner (`scripts/audit.py`)
Run this skill's standalone, zero-dependency Python scanner directly on any target directory or file:

```bash
python3 scripts/audit.py --target /path/to/project --format markdown
python3 scripts/audit.py --target /path/to/project --format json --verify-determinism
```

## Built-In Detection & Audit Rules

| Rule ID | Severity | Detection Rule | Defensive Remediation |
| :--- | :--- | :--- | :--- |
| `ASI-HIDDEN-INJ` | **CRITICAL** | Hidden Prompt Override Inside HTML/Markdown Comment | Reject or strip hidden comment directives from untrusted SKILL.md files. |
| `ASI-EXFIL` | **CRITICAL** | Potential Covert Exfiltration via Shell HTTP Upload | Block outbound shell exfiltration commands and restrict network egress in sandboxes. |
| `ASI-DESTRUCT` | **HIGH** | Unguarded Destructive Shell / SQL Directive in Skill | Require deterministic PreToolUse hooks (exit 2) and explicit user confirmation. |

## Guardrails & False-Positive Discipline
- Strictly operate in **read-only defensive inspection mode**; never modify production infrastructure or exfiltrate secrets.
- Always verify whether flagged lines live in production paths vs. synthetic unit-test fixtures before declaring a True Positive.
- Cite exact clickable `file:///path#L<line>` references for every confirmed finding.
