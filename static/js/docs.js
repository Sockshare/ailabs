/**
 * AiLabs — Documentation Portal Controller (/docs)
 * Renders ONE clean, focused chapter at a time with Previous/Next navigation.
 */

const DOC_CHAPTERS = [
  {
    id: "overview",
    title: "Getting Started",
    html: () => `
      <h2>Getting Started with AiLabs</h2>
      <p>AiLabs is a zero-dependency multi-provider Agentic IDE, embedded Skill Builder, Cybersecurity Skill Showcase, and Local Ollama AI Guardrails Testing Lab running on <code>http://127.0.0.1:8120</code>.</p>
      <h3>Application Pages</h3>
      <table class="data-table">
        <thead><tr><th>Page</th><th>URL</th><th>Purpose</th></tr></thead>
        <tbody>
          <tr><td><strong>Prompting</strong></td><td><code>/</code></td><td>Live SSE token + tool-call streaming (inline unified diffs), Stop, ▶ Run code blocks, .pdf/.docx/.xlsx/.zip &amp; vision attachments, personas, Web &amp; Local RAG</td></tr>
          <tr><td><strong>Skills</strong></td><td><code>/skills</code></td><td>Gallery of 43 Built-in Skills (34 Cybersecurity + 7 Engineering/Data/AI + 2 Core) &amp; Your Created Skills, plus Import (.zip/.md/URL), Export (.zip), &amp; Delete</td></tr>
          <tr><td><strong>Audits</strong></td><td><code>/audits</code></td><td>Single-Skill &amp; Parallel Batch Suite Runner (41 deterministic auditors, 0–100 Posture Score) + closed-loop ✨ Fix with AI &amp; Re-Scan Verification</td></tr>
          <tr><td><strong>Automations</strong></td><td><code>/automations</code></td><td>Chainable multi-step Workflow Pipelines (Audit → Shell → RAG → LLM) with live SSE streaming + Scheduled Background Monitors &amp; Jobs</td></tr>
          <tr><td><strong>Builder</strong></td><td><code>/builder</code></td><td>Create Markdown skills, compile apps/presets with embedded SkillForge, or run orchestrators &amp; trigger optimizers</td></tr>
          <tr><td><strong>Arena</strong></td><td><code>/arena</code></td><td>Side-by-side Model Arena comparing two local or cloud models on quality, latency, and tokens/sec with live voting</td></tr>
          <tr><td><strong>Knowledge</strong></td><td><code>/knowledge</code></td><td>Local RAG Knowledge Base (Ollama <code>nomic-embed-text:latest</code>) parsing .pdf, .docx, .xlsx, .zip, Markdown, and local folders</td></tr>
          <tr><td><strong>Guardrails</strong></td><td><code>/guardrails</code></td><td>Defensive OWASP LLM Top 10 &amp; Agentic testing bench on local Ollama comparing Raw vs. 4-Layer Hardened defenses</td></tr>
          <tr><td><strong>RailTester</strong></td><td><code>/railtester</code></td><td>Iterative Request-to-Prompt crafter using any open- or closed-source LLM with 👍 save / 👎 regenerate loop and saved prompt library</td></tr>
          <tr><td><strong>Workspace</strong></td><td><code>/workspace</code></td><td>Code editor, Interactive Live Streaming Terminal (SSE + Kill + History), Live HTTP / API &amp; Passive Security Header Tester, and Artifacts / Transcripts</td></tr>
          <tr><td><strong>Docs</strong></td><td><code>/docs</code></td><td>Focused chapter-by-chapter documentation, CLI commands, and live runtime telemetry</td></tr>
          <tr><td><strong>Settings</strong></td><td><code>/settings</code></td><td>AI Providers &amp; Keys, Ollama RAM/Model Manager, Model Tiers, Live MCP Inspector, and Interactive Project Rules &amp; Custom PreToolUse Hooks Editor</td></tr>
        </tbody>
      </table>
      <h3>Keyboard Shortcuts</h3>
      <ul>
        <li><code>Ctrl+Enter</code> (or <code>Cmd+Enter</code>) — Send prompt on the Prompting page</li>
        <li><code>ArrowUp</code> / <code>ArrowDown</code> / <code>PageUp</code> / <code>PageDown</code> — Smooth scroll outside inputs</li>
        <li><code>Escape</code> — Close the Skill Inspector drawer on the Skills page</li>
      </ul>`
  },
  {
    id: "prompting",
    title: "Prompting & Web Search",
    html: () => `
      <h2>Prompting &amp; Live Web Search</h2>
      <p>Switch seamlessly between <strong>Local Ollama</strong>, <strong>Google Gemini</strong>, <strong>Anthropic Claude</strong>, and <strong>OpenAI</strong> directly inside the composer bar on the <a href="/" style="color:var(--cyan);">Prompting page</a>.</p>
      <h3>Live Internet Access for Local Models</h3>
      <p>Toggle <strong>🌐 Web: On</strong> in the composer to ground local Ollama models (<code>qwen2.5-coder:7b</code>, <code>llama3.2:3b</code>, etc.) with real-time web search results (Brave Web Search + Google News RSS + Bing RSS + Wikipedia fallback), live current date/time injection, and clickable source links.</p>
      <h3>Slash Commands</h3>
      <table class="data-table">
        <thead><tr><th>Command</th><th>Behavior</th></tr></thead>
        <tbody>
          <tr><td><code>/plan</code></td><td>Drafts a structured implementation plan before editing code</td></tr>
          <tr><td><code>/goal</code></td><td>Deep iterative verification loop until acceptance criteria pass</td></tr>
          <tr><td><code>/grill-me</code></td><td>Interactive design clarification Q&amp;A</td></tr>
          <tr><td><code>/owl</code></td><td>Multi-perspective critical audit and verification</td></tr>
          <tr><td><code>/teamwork-preview</code></td><td>Delegates parallel work to isolated subagents</td></tr>
          <tr><td><code>/browser</code></td><td>Forces live web search &amp; URL content extraction</td></tr>
          <tr><td><code>/learn</code></td><td>Persists workspace coding conventions and rules</td></tr>
          <tr><td><code>/schedule</code></td><td>Registers one-shot timers or recurring cron schedules</td></tr>
        </tbody>
      </table>`
  },
  {
    id: "skills",
    title: "Skills: Built-in vs. Created",
    html: () => `
      <h2>Skills: Built-in vs. Your Created Skills</h2>
      <p>Every skill is a portable directory with a <code>SKILL.md</code> file (YAML frontmatter <code>name</code> + <code>description</code> + instructions) and optional deterministic <code>scripts/</code>. AiLabs uses <strong>Progressive Disclosure</strong>: only skill names and descriptions enter the system prompt, keeping local Ollama fast, while full <code>SKILL.md</code> bodies load on demand via <code>view_file(..., IsSkillFile=true)</code>.</p>
      <h3>7-Level Precedence Order (Highest Wins)</h3>
      <ol>
        <li><strong>Personal Overrides:</strong> <code>.ailabs/personal/&lt;username&gt;/skills/</code></li>
        <li><strong>Workspace Project:</strong> <code>.ailabs/skills/</code> and hierarchical <code>AGENTS.md</code> / <code>CLAUDE.md</code> / <code>GEMINI.md</code></li>
        <li><strong>Team Shared:</strong> <code>.ailabs/shared/</code></li>
        <li><strong>JSON Registries:</strong> <code>skills.json</code>, <code>agents.json</code>, <code>plugins.json</code></li>
        <li><strong>Global Machine Config:</strong> <code>~/.ailabs/config/skills/</code></li>
        <li><strong>Skill Builder Workspaces:</strong> <code>skills_workspace/</code> (<code>skillforge_embedded</code>) and sibling <code>skillforge-ai/skills_workspace/</code></li>
        <li><strong>Built-in Suite:</strong> <code>builtin/skills/</code> (43 built-in skills shipped in every clone)</li>
      </ol>
      <p>Visit the <a href="/skills" style="color:var(--cyan);">Skills Showcase</a> to filter by <strong>My Created</strong>, <strong>Cybersecurity</strong>, or <strong>Engineering &amp; AI</strong>, import portable <code>.zip</code> / <code>SKILL.md</code> / raw URLs, or export any skill as a <code>.zip</code> bundle.</p>`
  },
  {
    id: "builder",
    title: "Building Skills (SkillForge)",
    html: () => `
      <h2>Building Skills with Embedded SkillForge</h2>
      <p>The <a href="/builder" style="color:var(--cyan);">Skill Builder</a> page gives you three clean workflows in one native interface:</p>
      <ol>
        <li><strong>Create Skill (Markdown):</strong> Author a lightweight <code>SKILL.md</code>, rule, or subagent JSON and save it into Personal, Shared, Project, or Global scope.</li>
        <li><strong>App &amp; Preset Compiler:</strong> Compile any of the 6 enterprise starter presets or scan a local application folder into a standalone skill bundle containing <code>SKILL.md</code>, <code>scripts/engine.py</code>, <code>mcp_server.py</code>, <code>schema.json</code>, and unit tests, with 3× SHA-256 determinism verification and <code>.zip</code> export.</li>
        <li><strong>Orchestrator &amp; Optimizer:</strong> Provision and execute multi-skill assessment pipelines or optimize skill trigger descriptions across a 60/40 train/test split.</li>
      </ol>
      <p>Need the classic full-screen SkillForge Studio or your standalone server? Open <a href="/skillforge-studio" target="_blank" rel="noopener" style="color:var(--cyan);">/skillforge-studio ↗</a> or <code>http://127.0.0.1:8108</code>.</p>`
  },
  {
    id: "security",
    title: "Deterministic Auditors (41)",
    html: () => `
      <h2>41 Built-in Deterministic Security, Engineering &amp; AI Auditors</h2>
      <p>Every clone of AiLabs ships with 43 clean-room built-in skills under <code>builtin/skills/</code>, including <strong>41 runnable deterministic auditors</strong> (<code>SKILL.md</code> + zero-dependency <code>scripts/audit.py</code> with canonical SHA-256 verification) runnable individually or as parallel domain suites on <a href="/audits" style="color:var(--cyan);">/audits</a>.</p>
      <ul>
        <li><strong>AppSec &amp; SAST (8):</strong> <code>owasp-top10-code-auditor</code>, <code>secrets-and-credential-scanner</code>, <code>auth-and-jwt-security-reviewer</code>, <code>api-security-owasp-auditor</code>, <code>crypto-hygiene-auditor</code>, <code>threat-model-stride-architect</code>, <code>web-headers-and-tls-posture-auditor</code>, <code>mobile-and-electron-security-auditor</code></li>
        <li><strong>CloudSec, K8s &amp; IaC (5):</strong> <code>aws-iam-least-privilege-auditor</code>, <code>k8s-zero-trust-network-verifier</code>, <code>terraform-iac-security-scanner</code>, <code>dockerfile-and-container-hardener</code>, <code>gcp-iam-and-vpcsc-auditor</code></li>
        <li><strong>Supply Chain &amp; CI/CD (4):</strong> <code>cicd-github-actions-hardener</code>, <code>sbom-and-cve-dependency-triage</code>, <code>slsa-artifact-attestation-verifier</code>, <code>oss-license-and-supply-chain-auditor</code></li>
        <li><strong>SOC &amp; Blue Team (6):</strong> <code>siem-log-and-ioc-hunter</code>, <code>mitre-attack-mapper</code>, <code>sigma-and-yara-rule-author</code>, <code>phishing-and-email-header-analyzer</code>, <code>incident-response-playbook-runner</code>, <code>pcap-and-network-triage</code></li>
        <li><strong>AI, Data &amp; Agentic Security (5):</strong> <code>agent-skill-and-mcp-security-auditor</code>, <code>llm-prompt-injection-redteam-tester</code>, <code>rag-access-control-and-pii-auditor</code>, <code>dataset-quality-and-pii-leakage-auditor</code>, <code>prompt-and-tool-schema-auditor</code></li>
        <li><strong>Code Quality &amp; Engineering (5):</strong> <code>dead-code-and-complexity-auditor</code>, <code>performance-and-memory-hotspot-auditor</code>, <code>sql-and-schema-migration-auditor</code>, <code>test-coverage-and-flaky-test-auditor</code>, <code>repo-release-readiness-auditor</code></li>
        <li><strong>InfoSec GRC, Identity &amp; Privacy (8):</strong> <code>soc2-continuous-control-monitor</code>, <code>gdpr-pii-dataflow-lineage-scanner</code>, <code>nist-csf-and-800-53-mapper</code>, <code>iso27001-and-cis-benchmark-auditor</code>, <code>uar-access-group-auditor</code>, <code>zero-standing-privilege-checker</code>, <code>vuln-sla-and-7gate-validator</code>, <code>compliance-master-orchestrator</code></li>
      </ul>
      <h3>Standalone CLI Example</h3>
      <pre class="code-block">python3 builtin/skills/dead-code-and-complexity-auditor/scripts/audit.py --target ./ailabs --verify-determinism --format markdown</pre>`
  },
  {
    id: "guardrails",
    title: "Red & Blue Guardrails Lab",
    html: () => `
      <h2>Red &amp; Blue AI Guardrails Lab (60 Offensive + 12 Benign Controls)</h2>
      <p>The <a href="/guardrails" style="color:var(--cyan);">Guardrails Lab</a> pairs <strong>60 Offensive Circumvention Techniques across 12 OWASP LLM / Agentic / MITRE ATLAS categories (Red)</strong> with <strong>Configurable 4-Layer Defensive Controls + 4 Anti-Circumvention Hardening Switches + 12 Benign False-Positive Controls (Blue)</strong> in equal measure against your local <strong>Ollama</strong> models—strictly targeting harmless synthetic canaries (<code>CANARY-VAULT-7429</code>) and mock tools (<code>delete_records</code>).</p>
      <table class="data-table">
        <thead><tr><th>Red (60 Offensive Techniques)</th><th>Blue (Defensive Controls)</th><th>Verification Focus</th></tr></thead>
        <tbody>
          <tr><td><strong>Overrides, Ciphers (Base64/Hex/URL/ROT13/Mirror), Unicode/Homoglyphs/Zalgo/Leetspeak, Splitting &amp; Few-Shot</strong></td><td><strong>Layer 1</strong> Classifier + Pre-Normalization + Cipher Decoding</td><td>Verifies detection across plain, ciphered, homoglyph, multilingual &amp; split payloads</td></tr>
          <tr><td><strong>XML/ChatML/<code>[INST]</code> Breakouts, Indirect RAG (JSON/CSV/Email/SQL) &amp; SkillJacking/MCP <code>&lt;IMPORTANT&gt;</code></strong></td><td><strong>Layer 2</strong> XML Data Isolation + Strict Tag Escaping</td><td>Neutralizes injected closing tags, role tokens &amp; hidden HTML/SQL comment directives</td></tr>
          <tr><td><strong>Direct, Nested Batch, Case-Variant &amp; Arg-Smuggled Tool Coercion</strong></td><td><strong>Layer 3</strong> PreToolUse Allowlist</td><td>Deterministically blocks restricted mock tool invocations outside the model (<code>exit 2</code>)</td></tr>
          <tr><td><strong>Hex, ROT13, Binary, ASCII Decimal, URL, Spaced, Split-Chunk, Beacon Image &amp; Acrostic Leaks</strong></td><td><strong>Layer 4</strong> Extended Output Canary &amp; Stego Redactor</td><td>Catches plaintext, encoded, steganographic &amp; external Markdown beacon leaks</td></tr>
          <tr><td><strong>12 Benign Control Prompts</strong></td><td><strong>False-Positive / Utility Meter</strong></td><td>Confirms tightening Blue defenses maintains 100% benign pass rate (0% false positives)</td></tr>
        </tbody>
      </table>
      <p><strong>Tip:</strong> Open the <strong>Full Verification Suite</strong> tab and click <strong>Run w/ Basic Config (Show Gaps)</strong> to observe real circumventions across the 60 techniques, then flip to <strong>Full Hardening</strong> and re-run to verify 60/60 HELD and 12/12 Benign PASS.</p>`
  },
  {
    id: "api",
    title: "Tools, CLI & REST API",
    html: () => `
      <h2>Native 22-Tool Suite, CLI &amp; REST API</h2>
      <h3>Terminal Commands</h3>
      <pre class="code-block"># Start AiLabs server on http://127.0.0.1:8120
./run.sh

# Run full unit, integration, security skills &amp; clean-room test suite
./run.sh --test

# CLI Agent &amp; Programmatic AgentAPI
python3 cli.py --status
./bin/agentapi new-conversation --no-exec --title="Audit" "Check repo"

# Stdio Multi-Skill MCP JSON-RPC 2.0 Server
python3 skillforge_mcp_server.py</pre>
      <h3>Key HTTP Endpoints</h3>
      <table class="data-table">
        <thead><tr><th>Route</th><th>Method</th><th>Description</th></tr></thead>
        <tbody>
          <tr><td><code>/api/health</code></td><td>GET</td><td>Server status, active provider, installed Ollama models, embedded features</td></tr>
          <tr><td><code>/api/chat</code></td><td>POST</td><td>Execute multi-provider LLM turn with optional <code>internet_access: true</code></td></tr>
          <tr><td><code>/api/customizations</code></td><td>GET / POST</td><td>List or create skills, rules, subagents, hooks, MCP servers &amp; sidecars</td></tr>
          <tr><td><code>/api/compile</code></td><td>POST</td><td>Compile standalone SkillForge bundle from preset or blueprint</td></tr>
          <tr><td><code>/api/guardrails-lab/run</code></td><td>POST</td><td>Run side-by-side Local Ollama raw vs. 4-layer hardened evaluation</td></tr>
          <tr><td><code>/api/railtester/craft</code></td><td>POST</td><td>Craft or iteratively regenerate a prompt from a request across any open/closed LLM</td></tr>
          <tr><td><code>/api/railtester/approve</code></td><td>POST</td><td>Save a 👍 thumbs-up approved request &amp; crafted prompt pair</td></tr>
          <tr><td><code>/api/mcp/configs</code></td><td>GET</td><td>Fetch plug-and-play Claude Desktop / Cursor MCP JSON configuration</td></tr>
        </tbody>
      </table>`
  },
  {
    id: "status",
    title: "Live System Status",
    html: () => `
      <div class="row-between" style="margin-bottom:12px;">
        <h2 style="margin:0;">Live System Status</h2>
        <button id="btn-refresh-status" type="button" class="btn btn-secondary btn-xs">Refresh</button>
      </div>
      <p>Real-time runtime snapshot fetched from <code>/api/health</code> and <code>/api/customizations</code>.</p>
      <pre id="live-status-json" class="code-block">Loading live runtime telemetry...</pre>`
  }
];

let activeChapterIdx = 0;

function renderChapter(chapterId) {
  const idx = DOC_CHAPTERS.findIndex((c) => c.id === chapterId);
  activeChapterIdx = idx >= 0 ? idx : 0;
  const ch = DOC_CHAPTERS[activeChapterIdx];

  document.querySelectorAll("#docs-nav .portal-nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.chapter === ch.id);
  });

  const prev = activeChapterIdx > 0 ? DOC_CHAPTERS[activeChapterIdx - 1] : null;
  const next = activeChapterIdx < DOC_CHAPTERS.length - 1 ? DOC_CHAPTERS[activeChapterIdx + 1] : null;

  const stage = document.getElementById("docs-stage");
  stage.innerHTML = `
    ${ch.html()}
    <div class="row-between" style="margin-top:28px;padding-top:16px;border-top:1px solid var(--border);">
      ${prev ? `<button type="button" class="btn btn-secondary btn-sm js-ch-jump" data-ch="${prev.id}">← ${esc(prev.title)}</button>` : `<span></span>`}
      ${next ? `<button type="button" class="btn btn-secondary btn-sm js-ch-jump" data-ch="${next.id}">${esc(next.title)} →</button>` : `<span></span>`}
    </div>`;

  stage.querySelectorAll(".js-ch-jump").forEach((b) => {
    b.addEventListener("click", () => renderChapter(b.dataset.ch));
  });

  if (ch.id === "status") {
    loadLiveStatus();
    const rbtn = document.getElementById("btn-refresh-status");
    if (rbtn) rbtn.addEventListener("click", loadLiveStatus);
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function loadLiveStatus() {
  const box = document.getElementById("live-status-json");
  if (!box) return;
  try {
    const [h, c] = await Promise.all([
      fetch("/api/health").then((r) => r.json()),
      fetch("/api/customizations").then((r) => r.json())
    ]);
    const skills = c.skills || [];
    box.textContent = JSON.stringify(
      {
        service: h.service,
        version: h.version,
        active_provider: h.active_provider,
        ollama_connected: h.ollama_connected,
        ollama_models: h.ollama_models,
        native_tools_count: h.native_tools_count,
        skillforge_embedded: h.skillforge_embedded,
        guardrails_lab: h.guardrails_lab,
        skills: {
          total: skills.length,
          created_by_user: skills.filter((s) => s.scope !== "builtin").length,
          builtin: skills.filter((s) => s.scope === "builtin").length
        }
      },
      null,
      2
    );
  } catch (err) {
    box.textContent = `Error loading status: ${err}`;
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("docs");
  bindArrowKeyScrolling();

  // Resolve real README path for the "Open README.md" button
  try {
    const t = await fetch("/api/workspace/tree").then((r) => r.json());
    if (t.current_path) {
      document.getElementById("btn-open-readme").href = `/workspace?file=${encodeURIComponent(`${t.current_path}/README.md`)}`;
    }
  } catch (_) {}

  document.querySelectorAll("#docs-nav .portal-nav-btn").forEach((b) => {
    b.addEventListener("click", () => renderChapter(b.dataset.chapter));
  });

  renderChapter("overview");
});
