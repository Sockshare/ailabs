# AiLabs — Multi-Provider Agentic Coding IDE, Customization Runtime & Multi-Agent Platform

[![License: MIT](https://img.shields.io/badge/License-MIT-indigo.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B%20Zero--Dependency-10b981.svg)](server.py)
[![Providers: Ollama | Gemini | Claude | OpenAI](https://img.shields.io/badge/Providers-Ollama%20%7C%20Google%20Gemini%20%7C%20Claude%20%7C%20OpenAI-38bdf8.svg)](#1-four-provider-model-house--smart-tier-routing)

**AiLabs** is a clean-room, zero-dependency, full-stack Agentic Coding IDE (`http://127.0.0.1:8120`) and CLI runtime (`cli.py` + `./bin/agentapi`) designed for both individual developers and multi-team engineering organizations.

---

## 1. Four-Provider Model House & Smart Tier Routing

Switch live in the top bar or via `POST /api/providers` between all four model houses with unified native tool-calling, thinking-trace capture, and `pro` / `flash` / `flash_lite` model tiering:

| Provider ID | Model House | Environment Variable / Setup | Default Tier Mapping (`pro` / `flash` / `flash_lite`) |
| :--- | :--- | :--- | :--- |
| **`ollama`** | **Local Ollama** (`http://127.0.0.1:11434`) | Auto-discovers every installed model via `/api/tags` | Auto-mapped to top installed coder & fast local models |
| **`google`** | **Google API Models (Gemini)** | `GEMINI_API_KEY` or `GOOGLE_API_KEY` | `gemini-2.5-pro` / `gemini-2.5-flash` / `gemini-2.5-flash-lite` |
| **`claude`** | **Anthropic Claude API** | `ANTHROPIC_API_KEY` | `claude-sonnet-4-20250514` / `claude-3-7-sonnet-latest` / `claude-3-5-haiku-latest` |
| **`openai`** | **OpenAI API** | `OPENAI_API_KEY` | `gpt-4.1` / `gpt-4o-mini` / `gpt-4o-mini` |

---

## 2. Complete Enterprise & Team Customization System

Teams and organizations share workflows by committing customizations into `.ailabs/shared/`, while individual developers can layer personal overrides without conflicts. Precedence order (highest to lowest):

1. **Workspace Personal:** `.ailabs/personal/<username>/`
2. **Workspace Project (Hierarchical):** `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.ailabs/rules/*.md`, `.ailabs/skills/`
3. **Repository / Organization Shared:** `.ailabs/shared/{rules,skills,agents,plugins,hooks.json,mcp_config.json}`
4. **Declared JSON Registries:** `skills.json`, `agents.json`, `plugins.json`
5. **Global Machine Config:** `~/.ailabs/config/` *(plus automatic bridge to sibling `skillforge-ai/skills_workspace`)*
6. **Built-in Customizations:** `builtin/skills/` (`skill-builder`, `ailabs-customizations`) & `builtin/agents/` (`research`, `reviewer`)

### Progressive Disclosure & Guardrail Hooks
- **Skills (`SKILL.md`):** Only `name`, `description`, and path are injected into `<skills>`. Full instructions are loaded via `view_file(..., IsSkillFile=true)` on demand.
- **Lazy + Eager MCP Hub (`mcp_config.json`):** Lazy MCP tool schemas are written to `.ailabs_data/mcp/<server>/<tool>.json` and called via `call_mcp_tool` so large tool estates never exhaust context windows.
- **Deterministic Hooks (`hooks.json`):** `PreToolUse` / `PostToolUse` regex rules and shell scripts (`exit 2` = hard block) enforce runtime guardrails.

---

## 3. Native Agent Tool Suite (22 Tools) & Live Internet Access

- **🌐 One-Click Live Internet Access (`🌐 Internet Access: ON/OFF`):** Toggle live web search directly in the chat composer (or prefix `/browser`) so even 100% local **Ollama** models (`qwen2.5-coder:7b`, `llama3.2:3b`, etc.) automatically search the live web (Brave Web Search + Google News RSS + Bing RSS + Wikipedia fallback), read any pasted `https://` URLs, inspect exact current date/time, and cite clickable sources.
- **Code & Filesystem:** `view_file` (1-indexed slices + binary media), `write_to_file` (`Overwrite` + `ArtifactMetadata`), `replace_file_content` (exact + fuzzy fallback + Python AST check), `multi_replace_file_content`, `list_dir`, `find_by_name`, `grep_search`
- **Async Terminal & Tasks:** `run_command` (`WaitMsBeforeAsync`, `RunPersistent` shared environment variables, automatic backgrounding + reactive inbox wakeup), `manage_task` (`list`, `status`, `send_input`, `kill`)
- **Multi-Agent Subagents:** `define_subagent`, `invoke_subagent` (`self`, `research`, custom; `Workspace` = `inherit` / `branch` / `share` via `git worktree`), `manage_subagents`, `send_message`
- **Scheduling, Modals & Web:** `schedule` (one-shot `DurationSeconds` + `TimerCondition` & recurring `CronExpression`), `ask_question`, `ask_permission`, `read_url_content`, `search_web`
- **MCP Protocol:** `call_mcp_tool`, `list_resources`, `read_resource`

---

## 4. Quickstart

```bash
# 1. Start the 3-Pane AiLabs Agentic IDE on http://127.0.0.1:8120
chmod +x run.sh bin/agentapi
./run.sh

# 2. Or use the terminal CLI / REPL
python3 cli.py --status
python3 cli.py --list-customizations
python3 cli.py "Inspect README.md and summarize the customization scopes" --provider ollama --model flash

# 3. Programmatic AgentAPI CLI
./bin/agentapi new-conversation --no-exec --title="Nightly Audit" "Run workspace verification"
```

---

## 5. Verification Suite

```bash
python3 -m unittest discover -s tests -v
node --check static/js/app.js
```
