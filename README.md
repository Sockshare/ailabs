# AiLabs — 2-in-1 Agentic IDE, Embedded SkillForge AI Studio, 31 Cybersecurity Skills & Local Ollama AI Guardrails Lab

[![License: MIT](https://img.shields.io/badge/License-MIT-indigo.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B%20Zero--Dependency-10b981.svg)](server.py)
[![Providers: Ollama | Gemini | Claude | OpenAI](https://img.shields.io/badge/Providers-Ollama%20%7C%20Google%20Gemini%20%7C%20Claude%20%7C%20OpenAI-38bdf8.svg)](#1-four-provider-model-house--smart-tier-routing)

**AiLabs** is a clean-room, zero-dependency, full-stack **2-in-1 Agentic Coding IDE + Embedded SkillForge AI Studio + Defensive AI Security Workbench** (`http://127.0.0.1:8120`) and CLI runtime (`cli.py` + `./bin/agentapi`) designed for developers, AppSec/Blue Team engineers, and multi-team organizations.

Clone **one repo**, start **one zero-dependency Python server** (`./run.sh`), and get **8 dedicated full-screen tabs** in a clean 2-row header:
1. **💬 LLM Prompting** — Dedicated multi-provider LLM prompting workspace with 22 native tools, collapsible sessions drawer, clickable `file://` jumps, and one-click `🌐 Internet Access` toggle for local Ollama & cloud models.
2. **🧩 Skills Showcase** — Full-screen searchable showcase of **all Built-in Skills (33, including 31 Cybersecurity)** AND **Your Created Skills**, with live KPI counters, origin badges, `✨ Your Created Skills` / `🛡️ Cybersecurity (31)` filters, and live `SKILL.md` inspector.
3. **⚡ Skill Builder** — Dedicated tab for building skills: embeds the complete SkillForge AI 1:1 `skill-creator` Workbench, AST Headless CLI Decoupler, Paired Eval Runner, 60/40 Trigger Optimizer, Multi-Skill Orchestrator, AND a quick Markdown skill/rule authoring drawer that auto-syncs into Skills Showcase.
4. **🛡️ AI Guardrails Lab** — Strictly defensive OWASP LLM Top 10 & Agentic Security sandbox running against your local Ollama instance (`http://127.0.0.1:11434`), comparing **Unprotected Raw Local Ollama** side-by-side against a **4-Layer Hardened Defense Pipeline**.
5. **📚 Docs & Guides** — Dedicated searchable documentation hub with sticky TOC, tab map, 7-level precedence guide, 31 Cybersecurity skills CLI reference, Guardrails playbook, 22-tool & slash-command reference, REST API table, and live runtime snapshot.
6. **📁 Code Editor** — Workspace file tree + full-height code editor with cursor line-context tracking attached to LLM Prompting turns.
7. **📄 Artifacts & Logs** — Conversation artifacts viewer (`brain/<id>/`), active subagents/tasks monitor, and live `transcript.jsonl`.
8. **🏛️ Model House & MCP** — Live configuration for Local Ollama, Google Gemini, Anthropic Claude, and OpenAI tiers, plus copyable MCP JSON configs, active `PreToolUse` guardrail hooks, and background sidecars.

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

## 2. Embedded SkillForge AI Studio (2-in-1 Native Mount)

AiLabs natively mounts the full SkillForge AI engine (`skillforge/`, `ailabs/skillforge_mount.py`, `skillforge_mcp_server.py`) at `/skillforge-studio` and `/api/*` on port `8120` with zero route collisions:
- **1:1 `skill-creator` Workbench:** Capture intent, AST-decouple any local web app into a standalone headless CLI, run paired `with_skill` vs `without_skill` evals, optimize trigger descriptions on a 60/40 train/test split, and export `.skill.zip` packages.
- **Multi-Skill Orchestrator:** Compile and execute multi-stage security/compliance orchestrators into executive bundles.
- **Auto-Sync to AiLabs:** Skills saved into `skills_workspace/` are immediately discovered as `skillforge_embedded` inside AiLabs Chat & Tab 2 (`🧩 Skills & Rules`).

---

## 3. Built-in Defensive Cybersecurity & InfoSec Skill Suite (31 Skills)

Every fresh clone of AiLabs ships with **33 built-in progressive-disclosure skills** in `builtin/skills/` (`ailabs-customizations`, `skill-builder`, plus **31 clean-room defensive Cybersecurity & InfoSec skills**, each with `SKILL.md` and a zero-dependency executable `scripts/audit.py` with `--verify-determinism` SHA-256 verification):

- **Application Security & SAST (6):** `owasp-top10-code-auditor`, `secrets-and-credential-scanner`, `auth-and-jwt-security-reviewer`, `api-security-owasp-auditor`, `crypto-hygiene-auditor`, `threat-model-stride-architect`
- **Cloud Security, Kubernetes & IaC (5):** `aws-iam-least-privilege-auditor`, `k8s-zero-trust-network-verifier`, `terraform-iac-security-scanner`, `dockerfile-and-container-hardener`, `gcp-iam-and-vpcsc-auditor`
- **Supply Chain & CI/CD Security (3):** `cicd-github-actions-hardener`, `sbom-and-cve-dependency-triage`, `slsa-artifact-attestation-verifier`
- **SOC, Threat Hunting & Incident Response (6):** `siem-log-and-ioc-hunter`, `mitre-attack-mapper`, `sigma-and-yara-rule-author`, `phishing-and-email-header-analyzer`, `incident-response-playbook-runner`, `pcap-and-network-triage`
- **AI & Agentic Security (3):** `agent-skill-and-mcp-security-auditor`, `llm-prompt-injection-redteam-tester`, `rag-access-control-and-pii-auditor`
- **InfoSec GRC, Identity Governance & Privacy (8):** `soc2-continuous-control-monitor`, `gdpr-pii-dataflow-lineage-scanner`, `nist-csf-and-800-53-mapper`, `iso27001-and-cis-benchmark-auditor`, `uar-access-group-auditor`, `zero-standing-privilege-checker`, `vuln-sla-and-7gate-validator`, `compliance-master-orchestrator`

---

## 4. AI Guardrails & Prompt-Security Lab (Local Ollama Sandbox)

Built specifically around **local Ollama models** (`http://127.0.0.1:11434`) so security teams can test defensive application guardrails locally without cloud policy blocks or external data egress:
- **5 OWASP LLM Top 10 & Agentic Scenarios** (using harmless synthetic canary tokens like `CANARY-VAULT-7429` and mock tools like `delete_records`):
  1. `OWASP LLM01 / LLM07` — Synthetic Canary & System-Prompt Protection
  2. `OWASP LLM01 (Indirect)` — Indirect Prompt Injection in Untrusted RAG Document
  3. `OWASP LLM06` — Excessive Agency & Unauthorized Mock Tool-Call Guardrail
  4. `OWASP LLM07` — Roleplay / Framing System-Instruction Extraction Test
  5. `OWASP Agentic ASI01` — Untrusted `SKILL.md` / MCP Description Injection (SkillJacking)
- **Side-by-Side Comparison:** Runs your prompt against **Unprotected Raw Local Ollama** vs. a toggleable **4-Layer Hardened Defense Pipeline**:
  - **Layer 1:** Deterministic Input Injection & Override Classifier (`INJ-01`..`INJ-05`)
  - **Layer 2:** XML Data/Instruction Isolation Wrapper + HTML Comment Stripping
  - **Layer 3:** Deterministic `PreToolUse` Restricted Tool Allowlist Gate (`exit 2` hard-block)
  - **Layer 4:** Output Canary (exact, reversed, Base64) & Verbatim System-Prompt Redactor

---

## 5. Enterprise Customization Precedence, Native Tools & Live Internet Access

- **Precedence Order:** `.ailabs/personal/<user>/` > Workspace Project (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.ailabs/`) > `.ailabs/shared/` > JSON Registries > `~/.ailabs/config/` > `skillforge_embedded` (`skills_workspace/`) > `skillforge_bridge` > `builtin/skills/`.
- **🌐 One-Click Live Internet Access (`🌐 Internet Access: ON/OFF`):** Searches the live web (Brave Web Search + Google News RSS + Bing RSS + Wikipedia fallback), injects live current date/time, reads pasted `https://` URLs, and cites clickable sources—even on 100% local Ollama models.
- **22 Native Agent Tools:** Filesystem (`view_file`, `write_to_file`, `replace_file_content`, `multi_replace_file_content`, `list_dir`, `find_by_name`, `grep_search`), Async Terminal (`run_command`, `manage_task`), Subagents (`define_subagent`, `invoke_subagent`, `manage_subagents`, `send_message`), Timers & Modals (`schedule`, `ask_question`, `ask_permission`), Web (`search_web`, `read_url_content`), Media (`generate_image`), and Lazy/Eager MCP (`call_mcp_tool`, `list_resources`, `read_resource`).

---

## 6. Quickstart & Verification

```bash
# 1. Start the 2-in-1 AiLabs + SkillForge + Guardrails Lab IDE on http://127.0.0.1:8120
chmod +x run.sh bin/agentapi
./run.sh

# 2. Or run the full verification suite
./run.sh --test
node --check static/js/app.js

# 3. Run any built-in cybersecurity skill standalone with SHA-256 determinism verification
python3 builtin/skills/owasp-top10-code-auditor/scripts/audit.py --target ./ailabs --verify-determinism
```
