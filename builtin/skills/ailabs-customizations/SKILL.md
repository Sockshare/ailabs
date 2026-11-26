---
name: ailabs-customizations
description: >-
  Comprehensive guide and reference for the AiLabs Customization System.
  Use to explain how customizations work across teams and repositories, their 6-level loading
  precedence, progressive disclosure, and to guide creating rules, skills, agents, plugins,
  lifecycle hooks, sidecars, and eager/lazy MCP servers.
---

# AiLabs Enterprise & Personal Customization System Guide

AiLabs lets individual engineers and entire organizations specialize the agent's behavior, share reusable multi-step skills across repositories, enforce deterministic guardrails, and integrate MCP tool servers.

## 1. Six Customization Primitives

| Primitive | File / Folder | Scope | Best For |
| :--- | :--- | :--- | :--- |
| **Rules** | `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `rules/*.md` | Hierarchical / Always-On or On-Demand | Coding conventions, architectural invariants, safety rules |
| **Skills** | `skills/<name>/SKILL.md` (+ `scripts/`, `references/`) | Progressive Disclosure | Multi-step workflows, CLI runbooks, deterministic audit pipelines |
| **Custom Agents** | `agents/<name>.json` or `agents/<name>/agent.json` | Session / Subagent | Specialized personas or subagents with custom tool subsets |
| **Plugins** | `plugins/<name>/plugin.json` | Bundle | Distributing related skills and subagents as a single package |
| **Hooks** | `hooks.json` | `PreToolUse` / `PostToolUse` | Deterministic shell/regex guardrails (`exit 2` = hard block) |
| **MCP Servers** | `mcp_config.json` | `lazy` (default) or `eager` | Connecting external databases, issue trackers, and internal APIs |

## 2. Six-Level Discovery & Precedence (For Teams & Organizations)

When multiple teams collaborate in a repository or across workstations, AiLabs resolves customizations in strict priority order (highest overrides lowest on name collision, deduplicated by resolved file path):

1. **Workspace Personal (`.ailabs/personal/<username>/`)** — Highest priority; personal overrides for an individual developer.
2. **Workspace Project (`.ailabs/` + hierarchical `AGENTS.md`/`CLAUDE.md`)** — Project-specific rules walking up from the active file to the workspace root.
3. **Repository / Organization Shared (`.ailabs/shared/`)** — Committed team-wide library of shared skills, rules, agents, plugins, hooks, and MCP servers inherited automatically by everyone cloning the repo.
4. **Declared JSON Registries (`skills.json`, `agents.json`, `plugins.json`)** — Explicit external path pointers.
5. **Global Machine Config (`~/.ailabs/config/`)** — Developer's machine-wide customizations across all projects (plus automatic bridge to sibling `skillforge-ai/skills_workspace` when present).
6. **Built-in Customizations (`builtin/`)** — Core skills and subagents shipped with AiLabs.

## 3. Progressive Disclosure

- **Skills** inject only `name`, `description`, and exact `SKILL.md` path into `<skills>`. Read the full `SKILL.md` via `view_file` (`IsSkillFile=true`) only when activated.
- **Rules** default to `trigger: always_on`, or set `trigger: model_decision` in YAML frontmatter to load on demand.
- **MCP Tools** default to `loading: lazy`, storing JSON schemas in `<appDataDir>/mcp/<server>/<tool>.json` and invoking via `call_mcp_tool` to preserve context window headroom.
