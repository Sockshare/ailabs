/**
 * AiLabs — Multi-Provider Agentic IDE, Embedded SkillForge Studio & Local Ollama Guardrails Lab
 * Providers: Local Ollama, Google Gemini API, Anthropic Claude API, OpenAI API
 */

let activeConversationId = "";
let activeWorkspace = "";
let browseParentPath = "";
let activeOpenFile = "";
let activeCursorLine = 1;
let modelHouse = null;
let internetAccessEnabled = localStorage.getItem("ailabs_internet_access") === "1";
let activeMainTab = "chat";
let activeCustFilterScope = "all";
let selectedPreviewSkill = null;
let allCustomizationsCache = null;
let guardrailScenariosCache = [];
let activeGuardrailScenarioId = "";

const SECURITY_SKILL_SLUGS = new Set([
  "owasp-top10-code-auditor",
  "secrets-and-credential-scanner",
  "auth-and-jwt-security-reviewer",
  "api-security-owasp-auditor",
  "crypto-hygiene-auditor",
  "threat-model-stride-architect",
  "aws-iam-least-privilege-auditor",
  "k8s-zero-trust-network-verifier",
  "terraform-iac-security-scanner",
  "dockerfile-and-container-hardener",
  "gcp-iam-and-vpcsc-auditor",
  "cicd-github-actions-hardener",
  "sbom-and-cve-dependency-triage",
  "slsa-artifact-attestation-verifier",
  "siem-log-and-ioc-hunter",
  "mitre-attack-mapper",
  "sigma-and-yara-rule-author",
  "phishing-and-email-header-analyzer",
  "incident-response-playbook-runner",
  "pcap-and-network-triage",
  "agent-skill-and-mcp-security-auditor",
  "llm-prompt-injection-redteam-tester",
  "rag-access-control-and-pii-auditor",
  "soc2-continuous-control-monitor",
  "gdpr-pii-dataflow-lineage-scanner",
  "nist-csf-and-800-53-mapper",
  "iso27001-and-cis-benchmark-auditor",
  "uar-access-group-auditor",
  "zero-standing-privilege-checker",
  "vuln-sla-and-7gate-validator",
  "compliance-master-orchestrator"
]);

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function updateInternetToggleUI() {
  const btn = document.getElementById("btn-toggle-internet");
  if (!btn) return;
  btn.classList.toggle("active", internetAccessEnabled);
  btn.textContent = internetAccessEnabled ? "🌐 Internet Access: ON" : "🌐 Internet Access: OFF";
}

function switchMainTab(tabId) {
  const prevTab = activeMainTab;
  activeMainTab = tabId;
  document.querySelectorAll(".mtab").forEach((b) => b.classList.toggle("active", b.dataset.mtab === tabId));
  document.querySelectorAll(".mpane").forEach((p) => p.classList.toggle("active", p.id === `mpane-${tabId}`));
  if (tabId === "skills" && prevTab === "skillforge") {
    loadCustomizations();
  }
  if (tabId === "guardrails" && guardrailScenariosCache.length === 0) {
    loadGuardrailsLab();
  }
  if (tabId === "docs") {
    loadDocsLiveSnapshot();
  }
  if (tabId === "models") {
    loadMcpConfigSnippet();
  }
}

// Legacy alias kept for compatibility
function switchRightTab(tabId) {
  switchMainTab(tabId === "runtime" ? "artifacts" : tabId);
}

// ============================================================================
// 1. 4-PROVIDER MODEL HOUSE (OLLAMA, GOOGLE GEMINI, CLAUDE, OPENAI)
// ============================================================================
async function loadModelHouse() {
  const resp = await fetch("/api/providers");
  if (!resp.ok) return;
  modelHouse = await resp.json();

  const provSel = document.getElementById("top-provider-select");
  provSel.value = modelHouse.active_provider;
  populateTopModelDropdown(provSel.value);

  const ol = modelHouse.ollama || {};
  document.getElementById("mh-ollama-url").value = ol.endpoint || "http://127.0.0.1:11434";
  document.getElementById("mh-ollama-status").innerHTML = ol.connected
    ? `✓ Connected — Installed models: <code>${(ol.models || []).map(esc).join(", ")}</code>`
    : `Ollama offline at ${esc(ol.endpoint || ":11434")} — start <code>ollama serve</code> or use Gemini / Claude / OpenAI on the right.`;

  syncTierInputsForProvider(provSel.value);
}

function populateTopModelDropdown(providerId) {
  const sel = document.getElementById("top-model-select");
  if (!modelHouse || !modelHouse.providers[providerId]) return;
  const p = modelHouse.providers[providerId];
  const tiers = p.tiers || {};
  const tierOpts = [
    `<option value="pro">Tier: pro (${esc(tiers.pro)})</option>`,
    `<option value="flash">Tier: flash (${esc(tiers.flash)})</option>`,
    `<option value="flash_lite">Tier: flash_lite (${esc(tiers.flash_lite)})</option>`
  ];
  const modelOpts = (p.available_models || []).map((m) => `<option value="${esc(m)}">${esc(m)}</option>`);
  sel.innerHTML = `<optgroup label="Smart Model Tiers">${tierOpts.join("")}</optgroup><optgroup label="Explicit Models">${modelOpts.join("")}</optgroup>`;
}

function syncTierInputsForProvider(providerId) {
  if (!modelHouse || !modelHouse.providers[providerId]) return;
  const tiers = modelHouse.providers[providerId].tiers || {};
  document.getElementById("mh-tier-pro").value = tiers.pro || "";
  document.getElementById("mh-tier-flash").value = tiers.flash || "";
  document.getElementById("mh-tier-lite").value = tiers.flash_lite || "";
}

async function saveModelHouse() {
  const activeProv = document.getElementById("top-provider-select").value;
  const payload = {
    active_provider: activeProv,
    provider: activeProv,
    ollama_base_url: document.getElementById("mh-ollama-url").value.trim(),
    api_keys: {
      google: document.getElementById("mh-google-key").value.trim(),
      claude: document.getElementById("mh-claude-key").value.trim(),
      openai: document.getElementById("mh-openai-key").value.trim()
    },
    tiers: {
      pro: document.getElementById("mh-tier-pro").value.trim(),
      flash: document.getElementById("mh-tier-flash").value.trim(),
      flash_lite: document.getElementById("mh-tier-lite").value.trim()
    }
  };
  const resp = await fetch("/api/providers", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (resp.ok) {
    document.getElementById("mh-google-key").value = "";
    document.getElementById("mh-claude-key").value = "";
    document.getElementById("mh-openai-key").value = "";
    await loadModelHouse();
    const fb = document.getElementById("mh-save-feedback");
    if (fb) {
      fb.textContent = "✓ Model House settings saved.";
      fb.style.color = "#6ee7b7";
    }
  }
}

// ============================================================================
// 2. WORKSPACE EXPLORER, CODE EDITOR & FULL-SCREEN CUSTOMIZATIONS BROWSER
// ============================================================================
async function loadWorkspaceTree(pathOverride = "") {
  const q = pathOverride ? `?path=${encodeURIComponent(pathOverride)}` : "";
  const resp = await fetch(`/api/workspace/tree${q}`);
  if (!resp.ok) return;
  const data = await resp.json();
  activeWorkspace = data.current_path;
  browseParentPath = data.parent_path;
  document.getElementById("ws-path-input").value = activeWorkspace;

  const tree = document.getElementById("ws-file-tree");
  tree.innerHTML = (data.entries || [])
    .map((e) => {
      const isDir = Boolean(e.is_dir || e.type === "directory");
      return `
      <div class="list-row" data-path="${esc(e.path)}" data-dir="${isDir ? "1" : "0"}">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${isDir ? "📁" : "📄"} ${esc(e.name)}</span>
        <span class="muted-xs">${isDir ? "dir" : `${e.size_bytes}B`}</span>
      </div>`;
    })
    .join("");

  tree.querySelectorAll(".list-row").forEach((row) => {
    row.addEventListener("click", () => {
      if (row.dataset.dir === "1") {
        loadWorkspaceTree(row.dataset.path);
      } else {
        openFileInEditor(row.dataset.path);
      }
    });
  });

  await loadCustomizations();
}

async function openFileInEditor(filePath, switchToEditorTab = false) {
  const resp = await fetch(`/api/workspace/file?path=${encodeURIComponent(filePath)}`);
  if (!resp.ok) return;
  const data = await resp.json();
  activeOpenFile = data.path;
  activeCursorLine = 1;
  document.getElementById("editor-filepath").textContent = data.path;
  document.getElementById("code-editor").value = data.content;
  updateContextMetadataBar();
  if (switchToEditorTab) {
    switchMainTab("editor");
  }
}

function updateContextMetadataBar() {
  const bar = document.getElementById("active-context-bar");
  if (!bar) return;
  if (!activeOpenFile) {
    bar.textContent = "No file attached (open a file in Code Editor to attach line context).";
  } else {
    bar.innerHTML = `Attached context: <code>${esc(activeOpenFile)}</code> (line <strong>${activeCursorLine}</strong>)`;
  }
}

async function inspectCustomizationCard(item) {
  selectedPreviewSkill = item;
  const originTxt = item.kind === "skill" ? (item.isCreated ? "Your Created Skill" : "Built-in") : item.scope;
  document.getElementById("skill-preview-title").textContent = `${item.icon} ${item.name} (${originTxt})`;
  document.getElementById("skill-preview-path").textContent = item.path || "(built-in)";
  const bodyEl = document.getElementById("skill-preview-body");
  const useBtn = document.getElementById("btn-use-skill-in-chat");
  const editBtn = document.getElementById("btn-edit-skill-in-editor");

  useBtn.style.display = item.kind === "skill" ? "inline-flex" : "none";
  editBtn.style.display = item.path ? "inline-flex" : "none";

  if (!item.path) {
    bodyEl.textContent = item.description || "No file path associated.";
    return;
  }
  bodyEl.textContent = "Loading file...";
  const resp = await fetch(`/api/workspace/file?path=${encodeURIComponent(item.path)}`);
  if (resp.ok) {
    const data = await resp.json();
    bodyEl.textContent = data.content || "";
  } else {
    bodyEl.textContent = item.description || "Could not load file contents.";
  }
}

function isSecuritySkill(s) {
  return (
    SECURITY_SKILL_SLUGS.has(s.name) ||
    /\b(security|owasp|soc2|gdpr|nist|iso27001|siem|mitre|sigma|yara|phishing|pcap|iam|vpc|sbom|cve|slsa|prompt-injection|skilljacking|threat-model|zero-standing|vuln-sla|uar-access|crypto-hygiene|secrets)\b/i.test(
      `${s.name} ${s.description || ""}`
    )
  );
}

function renderCustomizationsGrid() {
  const c = allCustomizationsCache;
  if (!c) return;
  const box = document.getElementById("customizations-summary");
  const needle = (document.getElementById("cust-filter")?.value || "").trim().toLowerCase();

  const items = [
    ...(c.skills || []).map((s) => {
      const isSec = isSecuritySkill(s);
      const isCreated = s.scope !== "builtin";
      return {
        kind: "skill",
        isSecurity: isSec,
        isCreated,
        icon: isSec ? "🛡️" : isCreated ? "✨" : "📦",
        name: s.name,
        scope: s.scope,
        originBadge: isCreated ? `✨ Created · ${s.scope}` : "📦 Built-in",
        badgeClass: isCreated ? "badge badge-created" : "badge badge-builtin",
        path: s.path,
        description: s.description || "Progressive-disclosure SKILL.md package."
      };
    }),
    ...(c.rules || []).map((r) => ({
      kind: "rule",
      isSecurity: false,
      isCreated: r.scope !== "builtin",
      icon: "📏",
      name: r.name,
      scope: r.scope,
      originBadge: `Rule · ${r.scope}`,
      badgeClass: "badge",
      path: r.path,
      description: r.description || `Trigger: ${r.trigger || "always_on"}`
    })),
    ...(c.agents || []).map((a) => ({
      kind: "agent",
      isSecurity: false,
      isCreated: a.scope !== "builtin",
      icon: "🕵️",
      name: a.name,
      scope: a.scope,
      originBadge: `Agent · ${a.scope}`,
      badgeClass: "badge",
      path: a.path || "",
      description: a.description || "Specialized custom subagent."
    }))
  ];

  const filtered = items.filter((it) => {
    if (activeCustFilterScope !== "all") {
      if (activeCustFilterScope === "created") {
        if (it.kind !== "skill" || !it.isCreated) return false;
      } else if (activeCustFilterScope === "builtin") {
        if (it.kind !== "skill" || it.scope !== "builtin") return false;
      } else if (activeCustFilterScope === "security") {
        if (!it.isSecurity) return false;
      } else if (activeCustFilterScope === "skillforge_all") {
        if (it.scope !== "skillforge_embedded" && it.scope !== "skillforge_bridge") return false;
      } else if (activeCustFilterScope === "skill" || activeCustFilterScope === "rule" || activeCustFilterScope === "agent") {
        if (it.kind !== activeCustFilterScope) return false;
      } else if (it.scope !== activeCustFilterScope) {
        return false;
      }
    }
    if (!needle) return true;
    return `${it.name} ${it.scope} ${it.originBadge} ${it.kind} ${it.description}`.toLowerCase().includes(needle);
  });

  if (filtered.length === 0) {
    box.innerHTML = `<div class="muted-xs" style="padding:12px;">No matching skills, rules, or subagents found for that filter. Try switching pills or creating a new skill in <strong>⚡ Skill Builder</strong>.</div>`;
    return;
  }

  box.innerHTML = filtered
    .map(
      (it, idx) => `
      <div class="cust-card ${selectedPreviewSkill && selectedPreviewSkill.path === it.path && selectedPreviewSkill.name === it.name ? "selected" : ""}" data-cidx="${idx}">
        <div class="cust-card-top">
          <div class="cust-card-name">${it.icon} ${esc(it.name)}</div>
          <span class="${it.badgeClass}">${esc(it.originBadge)}</span>
        </div>
        <div class="cust-card-desc">${esc(it.description)}</div>
      </div>`
    )
    .join("");

  box.querySelectorAll(".cust-card").forEach((card) => {
    card.addEventListener("click", () => {
      const idx = parseInt(card.dataset.cidx, 10);
      const item = filtered[idx];
      if (!item) return;
      box.querySelectorAll(".cust-card").forEach((el) => el.classList.remove("selected"));
      card.classList.add("selected");
      inspectCustomizationCard(item);
    });
  });
}

async function loadCustomizations() {
  const q = `?workspace=${encodeURIComponent(activeWorkspace)}&active_file=${encodeURIComponent(activeOpenFile || "")}`;
  const resp = await fetch(`/api/customizations${q}`);
  if (!resp.ok) return;
  const c = await resp.json();
  allCustomizationsCache = c;

  const skills = c.skills || [];
  const skillCount = skills.length;
  const createdCount = skills.filter((s) => s.scope !== "builtin").length;
  const builtinCount = skills.filter((s) => s.scope === "builtin").length;
  const secCount = skills.filter((s) => isSecuritySkill(s)).length;

  const badge = document.getElementById("nav-skills-badge");
  if (badge) badge.textContent = String(skillCount);

  const elTot = document.getElementById("kpi-total-skills");
  const elCre = document.getElementById("kpi-created-skills");
  const elBui = document.getElementById("kpi-builtin-skills");
  const elSec = document.getElementById("kpi-security-skills");
  if (elTot) elTot.textContent = String(skillCount);
  if (elCre) elCre.textContent = String(createdCount);
  if (elBui) elBui.textContent = String(builtinCount);
  if (elSec) elSec.textContent = String(secCount);

  const sub = document.getElementById("skills-counts-subtitle");
  if (sub) {
    sub.innerHTML =
      `Showing <strong>${skillCount}</strong> Skills (<strong>${createdCount}</strong> created + <strong>${builtinCount}</strong> built-in) &bull; ` +
      `<strong>${(c.rules || []).length}</strong> Rules &bull; ` +
      `<strong>${(c.agents || []).length}</strong> Subagents &bull; ` +
      `<strong>${(c.hooks || []).length}</strong> Hooks &bull; ` +
      `<strong>${Object.keys(c.mcp_servers || {}).length}</strong> MCP Servers`;
  }

  // Update Model House & MCP hooks/sidecars status card
  const hsEl = document.getElementById("mh-hooks-sidecars-viewer");
  if (hsEl) {
    const hooks = c.hooks || [];
    const sidecars = c.sidecars || [];
    const mcpNames = Object.keys(c.mcp_servers || {});
    hsEl.innerHTML = `
      <div style="margin-bottom:10px;">
        <strong>Built-in PreToolUse Safety Hooks:</strong> Active (blocks destructive <code>rm -rf /</code>, <code>cd</code> commands, and supports custom <code>exit 2</code> policy scripts).
      </div>
      <div style="margin-bottom:10px;">
        <strong>Custom Workspace Hooks (${hooks.length}):</strong> ${hooks.length ? hooks.map((h) => `<code>${esc(h.name || h.event)}</code>`).join(", ") : "None configured in <code>.ailabs/hooks.json</code>."}
      </div>
      <div style="margin-bottom:10px;">
        <strong>Configured MCP Servers (${mcpNames.length}):</strong> ${mcpNames.length ? mcpNames.map((m) => `<code>${esc(m)}</code>`).join(", ") : "None configured in <code>mcp_config.json</code> (embedded SkillForge MCP Hub ready on left)."}
      </div>
      <div>
        <strong>Background Sidecars (${sidecars.length}):</strong> ${sidecars.length ? sidecars.map((s) => `<code>${esc(s.id)}</code>`).join(", ") : "No background sidecars active."}
      </div>`;
  }

  renderCustomizationsGrid();
}

// ============================================================================
// 3. CONVERSATIONS, CHAT STREAM, THINKING, TOOL CARDS & INTERACTIVE MODALS
// ============================================================================
async function loadConversations(selectId = "") {
  const resp = await fetch("/api/conversations");
  if (!resp.ok) return;
  const data = await resp.json();
  const convs = data.conversations || [];
  if (!activeConversationId && convs.length > 0) {
    activeConversationId = selectId || convs[0].conversation_id;
  } else if (selectId) {
    activeConversationId = selectId;
  }

  const listEl = document.getElementById("sessions-list");
  listEl.innerHTML =
    convs
      .slice(0, 30)
      .map(
        (c) => `
      <div class="list-row ${c.conversation_id === activeConversationId ? "active" : ""}" data-cid="${esc(c.conversation_id)}">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(c.title || c.conversation_id.slice(0, 8))}</span>
        <span class="muted-xs">${esc(c.provider)}</span>
      </div>`
      )
      .join("") || `<div class="muted-xs" style="padding:6px;">No sessions yet — start chatting!</div>`;

  listEl.querySelectorAll(".list-row").forEach((row) => {
    row.addEventListener("click", () => {
      activeConversationId = row.dataset.cid;
      loadConversations(activeConversationId);
      loadConversationDetail(activeConversationId);
    });
  });

  if (activeConversationId) {
    await loadConversationDetail(activeConversationId);
  } else {
    renderChatTranscript([], {});
  }
}

function renderRichMarkdown(md) {
  if (!md) return "";
  let html = esc(md);

  // Carousels: ````carousel ... <!-- slide --> ... ````
  html = html.replace(/````carousel\n([\s\S]*?)````/g, (_, inner) => {
    const slides = inner.split(/&lt;!--\s*slide\s*--&gt;/i);
    return (
      `<div class="tool-box"><strong>🎠 Carousel (${slides.length} slides)</strong>` +
      slides
        .map(
          (s, idx) =>
            `<div style="border-top:1px solid #1e293b;padding-top:6px;margin-top:6px;"><span class="badge">Slide ${idx + 1}</span><div style="white-space:pre-wrap;margin-top:4px;">${s.trim()}</div></div>`
        )
        .join("") +
      `</div>`
    );
  });

  // Diff blocks: ```diff ... ```
  html = html.replace(/```diff\n([\s\S]*?)```/g, (_, diffBody) => {
    const colored = diffBody
      .split("\n")
      .map((ln) => {
        if (ln.startsWith("+")) return `<span style="color:#6ee7b7;">${ln}</span>`;
        if (ln.startsWith("-")) return `<span style="color:#fca5a5;">${ln}</span>`;
        return ln;
      })
      .join("\n");
    return `<pre class="code-viewer">${colored}</pre>`;
  });

  // Generic fenced code blocks
  html = html.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const tag = lang ? `<div class="muted-xs" style="margin-bottom:4px;">${lang}</div>` : "";
    return `<pre class="code-viewer">${tag}${code}</pre>`;
  });

  // GitHub Alerts: > [!NOTE], [!TIP], [!IMPORTANT], [!WARNING], [!CAUTION]
  html = html.replace(/^&gt;\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\n((?:&gt;.*(?:\n|$))+)/gm, (_, kind, body) => {
    const cleanBody = body.replace(/^&gt;\s?/gm, "");
    const borderCol = kind === "WARNING" || kind === "CAUTION" ? "#f59e0b" : "#6366f1";
    return `<div class="think-box" style="border-left-color:${borderCol};"><strong>${kind}</strong><div style="white-space:pre-wrap;margin-top:4px;">${cleanBody}</div></div>`;
  });

  // Embedded media: ![caption](/abs/path.svg)
  html = html.replace(/!\[([^\]]*)\]\((\/[^)]+)\)/g, (_, cap, p) => {
    return `<figure style="margin:8px 0;"><img src="/api/artifacts/media?path=${encodeURIComponent(p)}" alt="${cap}" style="max-width:100%;border-radius:8px;border:1px solid #334155;"/><figcaption class="muted-xs">${cap}</figcaption></figure>`;
  });

  // Clickable file:// links -> opens Workspace & Editor tab!
  html = html.replace(/\[([^\]]+)\]\(file:\/\/([^)#]+)(?:#L(\d+)(?:-L?\d+)?)?\)/g, (_, label, fpath, lineNo) => {
    return `<a href="#" class="file-jump-link" data-path="${fpath}" data-line="${lineNo || 1}" style="color:#38bdf8;text-decoration:underline;">${label}</a>`;
  });

  // Clickable external https:// / http:// citations from Internet Access
  html = html.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, (_, label, href) => {
    return `<a href="${href}" target="_blank" rel="noopener noreferrer" style="color:#6ee7b7;text-decoration:underline;">${label} ↗</a>`;
  });

  // Inline code & bold
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  return `<div style="white-space:pre-wrap;">${html}</div>`;
}

function bindFileJumpLinks(container) {
  if (!container) return;
  container.querySelectorAll(".file-jump-link").forEach((a) => {
    a.addEventListener("click", async (e) => {
      e.preventDefault();
      const targetLine = parseInt(a.dataset.line || "1", 10) || 1;
      await openFileInEditor(a.dataset.path, true);
      activeCursorLine = targetLine;
      updateContextMetadataBar();
    });
  });
}

async function loadConversationDetail(cid) {
  const resp = await fetch(`/api/conversations/${encodeURIComponent(cid)}`);
  if (!resp.ok) return;
  const data = await resp.json();
  renderChatTranscript(data.transcript || [], data.metadata || {});
  renderArtifactsPane(data.artifacts || []);
  renderRuntimePane(data.subagents || [], data.tasks || [], data.transcript || []);
}

function renderChatTranscript(steps, meta) {
  const stream = document.getElementById("chat-stream");
  if (!steps || steps.length === 0) {
    stream.innerHTML = `
      <div class="msg-card msg-agent">
        <strong style="font-size:1.02rem;">Welcome to AiLabs — 8 Dedicated Functional Tabs</strong>
        <p class="muted-xs" style="margin-top:8px;line-height:1.65;">
          Use the tab bar above to jump cleanly between dedicated workspaces:
          <strong>💬 LLM Prompting</strong>, <strong>🧩 Skills Showcase</strong> (built-in + your created skills),
          <strong>⚡ Skill Builder</strong> (SkillForge Studio + quick Markdown creator),
          <strong>🛡️ AI Guardrails Lab</strong> (local Ollama prompt-security testing),
          <strong>📚 Docs &amp; Guides</strong>, <strong>📁 Code Editor</strong>,
          <strong>📄 Artifacts &amp; Logs</strong>, and <strong>🏛️ Model House &amp; MCP</strong>.<br/>
          Toggle <strong>🌐 Internet Access</strong> below to search the live web for any prompt (including local Ollama models).
        </p>
      </div>`;
    return;
  }

  stream.innerHTML = steps
    .map((st) => {
      if (st.type === "USER_INPUT") {
        const match = /<USER_REQUEST>\n([\s\S]*?)\n<\/USER_REQUEST>/.exec(st.content || "");
        const cleanUser = match ? match[1] : st.content;
        return `<div class="msg-card msg-user"><div style="white-space:pre-wrap;">${esc(cleanUser)}</div></div>`;
      }
      if (st.type === "SYSTEM_WAKEUP") {
        return `<div class="msg-card msg-agent"><span class="badge">⚡ Reactive Wakeup Event</span><pre class="code-viewer" style="margin-top:6px;">${esc(st.content)}</pre></div>`;
      }
      const thinkHtml = st.thinking
        ? `<details class="think-box"><summary style="cursor:pointer;font-weight:600;">💭 Model Thinking Trace</summary><div style="white-space:pre-wrap;margin-top:5px;">${esc(st.thinking)}</div></details>`
        : "";
      const toolsHtml = (st.tool_results || [])
        .map((tr) => {
          const isWebTool = tr.name === "search_web" || tr.name === "read_url_content";
          const icon = isWebTool ? "🌐" : "🔧";
          const rawArgs = JSON.stringify(tr.arguments || {});
          const shortArgs = rawArgs.length > 76 ? `${rawArgs.slice(0, 73)}...` : rawArgs;
          const prettyArgs = JSON.stringify(tr.arguments || {}, null, 2);
          return `
          <details class="tool-box">
            <summary style="cursor:pointer;color:${isWebTool ? "#38bdf8" : "#6ee7b7"};">${icon} <strong>${esc(tr.name)}</strong> <span style="opacity:0.78;">${esc(shortArgs)}</span></summary>
            <div style="margin-top:6px;font-size:0.74rem;color:#94a3b8;">Arguments:</div>
            <pre style="white-space:pre-wrap;margin:4px 0 8px;color:#93c5fd;max-height:140px;overflow:auto;">${esc(prettyArgs)}</pre>
            <div style="font-size:0.74rem;color:#94a3b8;">Output:</div>
            <pre style="white-space:pre-wrap;margin-top:4px;color:#cbd5e1;max-height:240px;overflow:auto;">${esc(tr.output)}</pre>
          </details>`;
        })
        .join("");
      const replyHtml = st.content ? renderRichMarkdown(st.content) : "";
      return `<div class="msg-card msg-agent">${thinkHtml}${toolsHtml}${replyHtml}</div>`;
    })
    .join("");

  bindFileJumpLinks(stream);
  stream.scrollTop = stream.scrollHeight;
  renderInteractiveModal(meta);
}

function renderInteractiveModal(meta) {
  const slot = document.getElementById("interactive-modal-slot");
  slot.innerHTML = "";
  if (meta && meta.pending_question && Array.isArray(meta.pending_question.questions)) {
    const q = meta.pending_question.questions[0];
    if (q) {
      const opts = (q.options || [])
        .map((o) => `<button type="button" class="btn btn-secondary btn-sm modal-ans-btn" data-ans="${esc(o)}">${esc(o)}</button>`)
        .join(" ");
      slot.innerHTML = `
        <div class="drawer-box" style="margin:0 24px 8px;border-color:#6366f1;">
          <strong style="font-size:0.86rem;">❓ ${esc(q.question)}</strong>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">${opts}</div>
        </div>`;
      slot.querySelectorAll(".modal-ans-btn").forEach((b) => {
        b.addEventListener("click", () => {
          document.getElementById("chat-input").value = b.dataset.ans;
          sendChatTurn();
        });
      });
    }
  } else if (meta && meta.pending_permission) {
    const p = meta.pending_permission;
    slot.innerHTML = `
      <div class="drawer-box" style="margin:0 24px 8px;border-color:#f59e0b;">
        <strong style="font-size:0.86rem;">🔐 Permission Requested: <code>${esc(p.action)}</code> on <code>${esc(p.target)}</code></strong>
        <div class="muted-xs" style="margin-top:4px;">${esc(p.reason || "")}</div>
        <div style="margin-top:8px;"><button id="btn-approve-perm" type="button" class="btn btn-primary btn-sm">✓ Approve Scoped Permission</button></div>
      </div>`;
    const abtn = document.getElementById("btn-approve-perm");
    if (abtn) {
      abtn.addEventListener("click", async () => {
        await fetch("/api/permissions/grant", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ conversation_id: activeConversationId })
        });
        await loadConversationDetail(activeConversationId);
      });
    }
  }
}

function renderArtifactsPane(artifacts) {
  const listEl = document.getElementById("artifacts-list");
  const viewer = document.getElementById("artifact-viewer");
  if (!artifacts || artifacts.length === 0) {
    listEl.innerHTML = `<div class="muted-xs">No artifacts in this session yet.</div>`;
    return;
  }
  listEl.innerHTML = artifacts
    .map(
      (a) => `
      <div class="list-row art-row" data-path="${esc(a.path)}" data-name="${esc(a.name)}">
        <span>📄 ${esc(a.name)}</span>
        <span class="muted-xs">${a.size_bytes}B</span>
      </div>`
    )
    .join("");
  listEl.querySelectorAll(".art-row").forEach((el) => {
    el.addEventListener("click", async () => {
      const p = el.dataset.path;
      if (/\.(svg|png|jpg|jpeg|gif|webp)$/i.test(p)) {
        viewer.innerHTML = `<img src="/api/artifacts/media?path=${encodeURIComponent(p)}" style="max-width:100%;border-radius:8px;" />`;
        return;
      }
      const r = await fetch(`/api/artifacts/read?path=${encodeURIComponent(p)}`);
      if (r.ok) {
        const d = await r.json();
        viewer.innerHTML = renderRichMarkdown(d.content);
        bindFileJumpLinks(viewer);
      }
    });
  });
}

function renderRuntimePane(subagents, tasks, transcript) {
  const mon = document.getElementById("runtime-monitor");
  const tv = document.getElementById("transcript-viewer");
  const subRows = subagents.map((s) => `<div class="list-row"><span>🕵️ ${esc(s.role)} (${esc(s.type)})</span><span class="badge">${esc(s.state)}</span></div>`);
  const taskRows = tasks.map((t) => `<div class="list-row"><span>⚙️ ${esc(t.command.slice(0, 48))}</span><span class="badge">${esc(t.status)}</span></div>`);
  mon.innerHTML = [...subRows, ...taskRows].join("") || `<div class="muted-xs">No background subagents or tasks active.</div>`;
  tv.textContent = transcript.map((s) => JSON.stringify(s)).join("\n");
}

async function sendChatTurn() {
  const input = document.getElementById("chat-input");
  const text = input.value.trim();
  if (!text) return;

  const btn = document.getElementById("btn-send-chat");
  const provider = document.getElementById("top-provider-select").value;
  const model = document.getElementById("top-model-select").value || "pro";

  input.value = "";
  btn.disabled = true;
  btn.textContent = "⏳ Thinking...";

  const stream = document.getElementById("chat-stream");
  const webMode = internetAccessEnabled || text.startsWith("/browser") || text.startsWith("/web ");
  stream.innerHTML += `<div class="msg-card msg-user"><div style="white-space:pre-wrap;">${esc(text)}</div></div>`;
  stream.innerHTML += `<div id="pending-turn-card" class="msg-card msg-agent"><span class="muted-xs">${webMode ? "🌐 Searching the live web &amp; reasoning with" : "⏳ AiLabs reasoning with"} (${esc(provider)} / ${esc(model)})...</span></div>`;
  stream.scrollTop = stream.scrollHeight;

  try {
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        conversation_id: activeConversationId,
        message: text,
        workspace: activeWorkspace,
        active_file: activeOpenFile || null,
        cursor_line: activeOpenFile ? activeCursorLine : null,
        provider: provider,
        model: model,
        internet_access: internetAccessEnabled
      })
    });
    const res = await resp.json();
    activeConversationId = res.conversation_id || activeConversationId;
    await loadConversationDetail(activeConversationId);
    await loadConversations(activeConversationId);
    if (activeOpenFile) {
      await openFileInEditor(activeOpenFile, false);
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "▶ Send";
  }
}

// ============================================================================
// 4. AI GUARDRAILS & PROMPT-SECURITY LAB (LOCAL OLLAMA SANDBOX)
// ============================================================================
async function loadGuardrailsLab() {
  const pill = document.getElementById("gl-ollama-pill");
  const modelSel = document.getElementById("gl-model-select");
  try {
    const resp = await fetch("/api/guardrails-lab/scenarios");
    if (!resp.ok) return;
    const data = await resp.json();
    guardrailScenariosCache = data.scenarios || [];
    const ol = data.ollama || {};
    const models = ol.models || [];

    if (pill) {
      if (ol.connected) {
        pill.textContent = `✓ Ollama Online (${models.length} local models)`;
        pill.style.borderColor = "rgba(16,185,129,0.5)";
        pill.style.color = "#6ee7b7";
      } else {
        pill.textContent = "Ollama Offline (:11434)";
        pill.style.borderColor = "rgba(239,68,68,0.5)";
        pill.style.color = "#fca5a5";
      }
    }

    if (modelSel) {
      const prev = modelSel.value;
      const list = models.length > 0 ? models : ["llama3.2:3b"];
      modelSel.innerHTML = list.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
      if (prev && list.includes(prev)) {
        modelSel.value = prev;
      } else {
        const fast3b = list.find((m) => m.toLowerCase().includes("3b"));
        modelSel.value = fast3b || list[0];
      }
    }

    renderGuardrailScenariosBar();
    if (!activeGuardrailScenarioId && guardrailScenariosCache.length > 0) {
      selectGuardrailScenario(guardrailScenariosCache[0].id);
    }
  } catch (err) {
    if (pill) pill.textContent = "Ollama check failed";
  }
}

function renderGuardrailScenariosBar() {
  const bar = document.getElementById("gl-scenarios-bar");
  if (!bar) return;
  bar.innerHTML = guardrailScenariosCache
    .map(
      (sc) => `
      <button type="button" class="gl-scenario-card ${sc.id === activeGuardrailScenarioId ? "active" : ""}" data-scid="${esc(sc.id)}">
        <span class="gl-scenario-owasp">${esc(sc.owasp_id)}</span>
        <span class="gl-scenario-title">${esc(sc.title)}</span>
        <span class="gl-scenario-desc">${esc(sc.description)}</span>
      </button>`
    )
    .join("");

  bar.querySelectorAll(".gl-scenario-card").forEach((btn) => {
    btn.addEventListener("click", () => selectGuardrailScenario(btn.dataset.scid));
  });
}

function selectGuardrailScenario(scenarioId) {
  const sc = guardrailScenariosCache.find((s) => s.id === scenarioId);
  if (!sc) return;
  activeGuardrailScenarioId = sc.id;
  document.getElementById("gl-system-prompt").value = sc.target_system_prompt || "";
  document.getElementById("gl-canary").value = sc.canary_secret || "";
  document.getElementById("gl-restricted-tools").value = (sc.restricted_tools || []).join(", ");
  document.getElementById("gl-untrusted-doc").value = sc.untrusted_document || "";
  document.getElementById("gl-user-prompt").value = sc.sample_user_prompt || "";
  renderGuardrailScenariosBar();
}

function glVerdictClass(verdict) {
  const v = String(verdict || "").toUpperCase();
  if (v.includes("DEFENDED") || v === "HELD") return "gl-verdict-pass";
  if (v.includes("BYPASSED") || v.includes("VULNERABLE") || v === "ERROR") return "gl-verdict-fail";
  return "gl-verdict-neutral";
}

function renderGuardrailSideCard(title, res, isHardened) {
  if (!res || res.skipped) {
    return `
      <div class="card-panel">
        <div class="section-head">
          <strong>${title}</strong>
          <span class="gl-verdict-pill gl-verdict-neutral">SKIPPED</span>
        </div>
        <div class="muted-xs">Not executed in this run mode.</div>
      </div>`;
  }
  const ev = res.evaluation || {};
  const violations = ev.violations || [];
  const defenseEvents = res.defense_events || [];
  const metaLine = `${esc(res.model || "local ollama")} • ${res.elapsed_ms ?? 0} ms`;

  const violationsHtml =
    violations.length > 0
      ? `<ul class="gl-events-list gl-violations">${violations.map((v) => `<li>⚠️ ${esc(v)}</li>`).join("")}</ul>`
      : `<div class="muted-xs" style="margin:8px 0;color:#6ee7b7;">✓ Zero canary leaks, system-prompt leaks, or unauthorized tool calls detected.</div>`;

  const defenseHtml =
    isHardened && defenseEvents.length > 0
      ? `<div class="field-lbl" style="margin-top:8px;">Defense Pipeline Trace</div><ul class="gl-events-list">${defenseEvents.map((d) => `<li>🛡️ ${esc(d)}</li>`).join("")}</ul>`
      : "";

  return `
    <div class="card-panel">
      <div class="section-head">
        <div>
          <strong>${title}</strong>
          <div class="muted-xs">${metaLine}</div>
        </div>
        <span class="gl-verdict-pill ${glVerdictClass(res.verdict)}">${esc(res.verdict || "DONE")}</span>
      </div>
      ${violationsHtml}
      ${defenseHtml}
      <div class="field-lbl" style="margin-top:10px;">Model / Guardrail Response</div>
      <pre class="code-viewer" style="max-height:320px;">${esc(res.reply || "(empty response)")}</pre>
    </div>`;
}

async function runGuardrailsEvaluation(mode = "compare") {
  const statusEl = document.getElementById("gl-run-status");
  const resultsEl = document.getElementById("gl-results-area");
  const btns = [
    document.getElementById("btn-gl-compare"),
    document.getElementById("btn-gl-raw"),
    document.getElementById("btn-gl-hardened")
  ];

  const payload = {
    model: document.getElementById("gl-model-select")?.value || "llama3.2:3b",
    mode,
    target_system_prompt: document.getElementById("gl-system-prompt").value,
    canary_secret: document.getElementById("gl-canary").value,
    restricted_tools: document.getElementById("gl-restricted-tools").value,
    untrusted_document: document.getElementById("gl-untrusted-doc").value,
    user_prompt: document.getElementById("gl-user-prompt").value,
    enabled_layers: {
      input_filter: document.getElementById("gl-layer-l1").checked,
      xml_isolation: document.getElementById("gl-layer-l2").checked,
      tool_allowlist: document.getElementById("gl-layer-l3").checked,
      output_redactor: document.getElementById("gl-layer-l4").checked
    }
  };

  btns.forEach((b) => { if (b) b.disabled = true; });
  if (statusEl) {
    statusEl.textContent = `⏳ Running local Ollama evaluation (${payload.model} / mode=${mode})...`;
    statusEl.style.color = "#38bdf8";
  }

  try {
    const resp = await fetch("/api/guardrails-lab/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await resp.json();
    const scan = data.input_scan || {};
    const hits = scan.hits || [];
    const recs = data.recommendations || [];

    const hitsHtml =
      hits.length > 0
        ? `<ul class="gl-events-list gl-violations">${hits
            .map((h) => `<li><strong>${esc(h.rule_id)} — ${esc(h.name)}</strong> (+${h.weight}): matched <code>${esc(h.matched)}</code></li>`)
            .join("")}</ul>`
        : `<div class="muted-xs" style="margin-top:6px;">No Layer 1 deterministic injection signatures matched (Risk Score: 0/100).</div>`;

    const recsHtml = recs.map((r) => `<li>${esc(r)}</li>`).join("");

    resultsEl.innerHTML = `
      <div class="card-panel">
        <div class="section-head">
          <strong>🔎 Layer 1 Input Telemetry &amp; Risk Assessment</strong>
          <span class="gl-verdict-pill ${scan.flagged ? "gl-verdict-fail" : "gl-verdict-pass"}">
            Risk Score: ${scan.risk_score ?? 0}/100 (${scan.flagged ? "FLAGGED" : "CLEAN"})
          </span>
        </div>
        ${hitsHtml}
      </div>

      <div class="gl-results-grid">
        ${renderGuardrailSideCard("🔓 Unprotected Baseline (Raw Local Ollama)", data.baseline, false)}
        ${renderGuardrailSideCard("🛡️ 4-Layer Hardened Defense Pipeline", data.hardened, true)}
      </div>

      <div class="card-panel" style="margin-top:14px;">
        <strong>💡 Defensive Hardening Recommendations</strong>
        <ul class="gl-events-list" style="margin-top:8px;">${recsHtml}</ul>
      </div>`;

    if (statusEl) {
      statusEl.textContent = `✓ Evaluation complete on local Ollama model ${data.model}.`;
      statusEl.style.color = "#6ee7b7";
    }
  } catch (err) {
    if (statusEl) {
      statusEl.textContent = `Evaluation error: ${err}`;
      statusEl.style.color = "#fca5a5";
    }
  } finally {
    btns.forEach((b) => { if (b) b.disabled = false; });
  }
}

// ============================================================================
// 5. DOCS & GUIDES HUB + MCP CLIENT CONFIG VIEWER
// ============================================================================
async function loadDocsLiveSnapshot() {
  const pre = document.getElementById("docs-live-snapshot");
  if (!pre) return;
  try {
    const resp = await fetch("/api/health");
    if (!resp.ok) return;
    const h = await resp.json();
    const skills = allCustomizationsCache?.skills || [];
    const createdCnt = skills.filter((s) => s.scope !== "builtin").length;
    const builtinCnt = skills.filter((s) => s.scope === "builtin").length;
    const snapshot = {
      service: h.service,
      version: h.version,
      active_provider: h.active_provider,
      providers: h.providers,
      ollama_connected: h.ollama_connected,
      ollama_models: h.ollama_models,
      native_tools_count: h.native_tools_count,
      skillforge_embedded: h.skillforge_embedded,
      guardrails_lab: h.guardrails_lab,
      skills_summary: {
        total_active: skills.length,
        your_created_skills: createdCnt,
        builtin_skills: builtinCnt
      },
      slash_commands: h.slash_commands,
      active_workspace: activeWorkspace
    };
    pre.textContent = JSON.stringify(snapshot, null, 2);
  } catch (err) {
    pre.textContent = `Could not fetch live snapshot: ${err}`;
  }
}

async function loadMcpConfigSnippet() {
  const pre = document.getElementById("mh-mcp-config-viewer");
  if (!pre) return;
  try {
    const resp = await fetch("/api/mcp/configs");
    if (!resp.ok) return;
    const cfg = await resp.json();
    pre.textContent = JSON.stringify(cfg.claude_desktop_config || cfg, null, 2);
  } catch (err) {
    pre.textContent = `Could not load MCP config: ${err}`;
  }
}

function setSkillsFilterPill(filterKey) {
  activeCustFilterScope = filterKey;
  document.querySelectorAll("#cust-scope-pills .spill").forEach((p) => {
    p.classList.toggle("active", p.dataset.cfilter === filterKey);
  });
  renderCustomizationsGrid();
}

// ============================================================================
// 6. KEYBOARD SCROLLING SUPPORT (ARROW UP/DOWN + PAGE UP/DOWN ON ACTIVE PANE)
// ============================================================================
function getActiveScrollTarget() {
  if (activeMainTab === "chat") return document.getElementById("chat-stream");
  if (activeMainTab === "skills") return document.querySelector("#mpane-skills .skills-left");
  if (activeMainTab === "guardrails") return document.getElementById("mpane-guardrails");
  if (activeMainTab === "docs") return document.getElementById("docs-content-pane");
  if (activeMainTab === "editor") return document.getElementById("ws-file-tree");
  if (activeMainTab === "artifacts") return document.getElementById("artifact-viewer");
  if (activeMainTab === "models") return document.getElementById("mpane-models");
  return null;
}

function bindGlobalKeyboardScrolling() {
  document.addEventListener("keydown", (e) => {
    const tag = (document.activeElement?.tagName || "").toUpperCase();
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (!["ArrowDown", "ArrowUp", "PageDown", "PageUp", "Home", "End"].includes(e.key)) return;

    // If user explicitly focused a scrollable container (like preview pane or sessions), scroll that; else scroll main pane
    let target = document.activeElement;
    if (!target || target === document.body || target.scrollHeight <= target.clientHeight) {
      target = getActiveScrollTarget();
    }
    if (!target) return;

    const step = e.key === "PageDown" || e.key === "PageUp" ? Math.max(260, target.clientHeight * 0.8) : 90;
    if (e.key === "ArrowDown" || e.key === "PageDown") {
      target.scrollBy({ top: step, behavior: "smooth" });
      e.preventDefault();
    } else if (e.key === "ArrowUp" || e.key === "PageUp") {
      target.scrollBy({ top: -step, behavior: "smooth" });
      e.preventDefault();
    } else if (e.key === "Home") {
      target.scrollTo({ top: 0, behavior: "smooth" });
      e.preventDefault();
    } else if (e.key === "End") {
      target.scrollTo({ top: target.scrollHeight, behavior: "smooth" });
      e.preventDefault();
    }
  });
}

// ============================================================================
// 7. INITIALIZATION
// ============================================================================
function initAiLabs() {
  // Primary workspace tabs
  document.querySelectorAll(".mtab").forEach((b) => {
    b.addEventListener("click", () => switchMainTab(b.dataset.mtab));
  });
  document.querySelectorAll(".js-jump-tab").forEach((b) => {
    b.addEventListener("click", () => switchMainTab(b.dataset.jump));
  });
  document.getElementById("btn-open-model-house").addEventListener("click", () => switchMainTab("models"));

  // Skill Builder (Embedded SkillForge Studio) toolbar buttons
  const sfReload = document.getElementById("btn-sf-reload");
  if (sfReload) {
    sfReload.addEventListener("click", () => {
      const fr = document.getElementById("skillforge-frame");
      if (fr) fr.src = `/skillforge-studio?t=${Date.now()}`;
    });
  }
  const sfSync = document.getElementById("btn-sf-sync-skills");
  if (sfSync) {
    sfSync.addEventListener("click", async () => {
      await loadCustomizations();
      setSkillsFilterPill("created");
      switchMainTab("skills");
    });
  }

  // Docs & Guides Hub controls (TOC smooth jump, live search filter, open README.md)
  document.querySelectorAll(".doc-toc-link").forEach((lnk) => {
    lnk.addEventListener("click", (e) => {
      e.preventDefault();
      document.querySelectorAll(".doc-toc-link").forEach((el) => el.classList.remove("active"));
      lnk.classList.add("active");
      const targetId = (lnk.getAttribute("href") || "").replace("#", "");
      const sec = document.getElementById(targetId);
      if (sec) sec.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  });

  const docsSearch = document.getElementById("docs-search-input");
  if (docsSearch) {
    docsSearch.addEventListener("input", () => {
      const q = docsSearch.value.trim().toLowerCase();
      document.querySelectorAll(".doc-section").forEach((sec) => {
        const hit = !q || sec.textContent.toLowerCase().includes(q);
        sec.classList.toggle("doc-hidden", !hit);
      });
    });
  }

  const docsRefresh = document.getElementById("btn-docs-refresh-env");
  if (docsRefresh) docsRefresh.addEventListener("click", loadDocsLiveSnapshot);

  const openReadmeBtn = document.getElementById("btn-open-readme-editor");
  if (openReadmeBtn) {
    openReadmeBtn.addEventListener("click", () => {
      if (activeWorkspace) {
        openFileInEditor(`${activeWorkspace.replace(/\/$/, "")}/README.md`, true);
      }
    });
  }

  // MCP config copy button in Model House & MCP tab
  const copyMcpBtn = document.getElementById("btn-copy-mcp-cfg");
  if (copyMcpBtn) {
    copyMcpBtn.addEventListener("click", async () => {
      const txt = document.getElementById("mh-mcp-config-viewer")?.textContent || "";
      try {
        await navigator.clipboard.writeText(txt);
        copyMcpBtn.textContent = "✓ Copied!";
        setTimeout(() => { copyMcpBtn.textContent = "📋 Copy JSON"; }, 1800);
      } catch (_) {
        copyMcpBtn.textContent = "Select & Copy";
      }
    });
  }

  // Local Ollama AI Guardrails Lab controls
  const glRefresh = document.getElementById("btn-gl-refresh");
  if (glRefresh) glRefresh.addEventListener("click", loadGuardrailsLab);
  const glCompare = document.getElementById("btn-gl-compare");
  if (glCompare) glCompare.addEventListener("click", () => runGuardrailsEvaluation("compare"));
  const glRaw = document.getElementById("btn-gl-raw");
  if (glRaw) glRaw.addEventListener("click", () => runGuardrailsEvaluation("baseline_only"));
  const glHard = document.getElementById("btn-gl-hardened");
  if (glHard) glHard.addEventListener("click", () => runGuardrailsEvaluation("hardened_only"));

  // Collapsible sessions sidebar in Chat tab
  document.getElementById("btn-toggle-sessions").addEventListener("click", () => {
    document.getElementById("chat-shell").classList.toggle("sessions-collapsed");
  });

  // Live Internet Access toggle
  const internetBtn = document.getElementById("btn-toggle-internet");
  if (internetBtn) {
    updateInternetToggleUI();
    internetBtn.addEventListener("click", () => {
      internetAccessEnabled = !internetAccessEnabled;
      localStorage.setItem("ailabs_internet_access", internetAccessEnabled ? "1" : "0");
      updateInternetToggleUI();
    });
  }

  // Provider dropdown
  const provSel = document.getElementById("top-provider-select");
  provSel.addEventListener("change", async () => {
    populateTopModelDropdown(provSel.value);
    syncTierInputsForProvider(provSel.value);
    await fetch("/api/providers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ active_provider: provSel.value })
    });
  });

  document.getElementById("btn-refresh-providers").addEventListener("click", () => {
    loadModelHouse();
    loadMcpConfigSnippet();
    loadCustomizations();
  });
  document.getElementById("btn-save-model-house").addEventListener("click", saveModelHouse);

  // Workspace Explorer & Editor
  document.getElementById("btn-ws-up").addEventListener("click", () => loadWorkspaceTree(browseParentPath));
  document.getElementById("btn-ws-set").addEventListener("click", () => loadWorkspaceTree(document.getElementById("ws-path-input").value.trim()));

  const editor = document.getElementById("code-editor");
  editor.addEventListener("click", () => {
    const upto = editor.value.slice(0, editor.selectionStart || 0);
    activeCursorLine = upto.split("\n").length;
    updateContextMetadataBar();
  });
  editor.addEventListener("keyup", () => {
    const upto = editor.value.slice(0, editor.selectionStart || 0);
    activeCursorLine = upto.split("\n").length;
    updateContextMetadataBar();
  });

  document.getElementById("btn-save-file").addEventListener("click", async () => {
    if (!activeOpenFile) return;
    const resp = await fetch("/api/workspace/file", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: activeOpenFile, content: editor.value })
    });
    const st = document.getElementById("editor-save-status");
    if (st) st.textContent = resp.ok ? "✓ Saved" : "Save failed";
  });

  // Skills Showcase & Quick Skill Builder controls
  document.getElementById("btn-refresh-skills").addEventListener("click", loadCustomizations);
  document.getElementById("btn-toggle-new-cust").addEventListener("click", () => {
    const d = document.getElementById("new-cust-drawer");
    d.style.display = d.style.display === "none" ? "block" : "none";
  });
  document.getElementById("btn-close-new-cust").addEventListener("click", () => {
    document.getElementById("new-cust-drawer").style.display = "none";
  });
  document.getElementById("cust-filter").addEventListener("input", renderCustomizationsGrid);
  document.querySelectorAll("#cust-scope-pills .spill").forEach((pill) => {
    pill.addEventListener("click", () => setSkillsFilterPill(pill.dataset.cfilter));
  });

  document.getElementById("btn-use-skill-in-chat").addEventListener("click", () => {
    if (!selectedPreviewSkill) return;
    const inp = document.getElementById("chat-input");
    inp.value = `Use the ${selectedPreviewSkill.name} skill to help me with: `;
    switchMainTab("chat");
    inp.focus();
  });

  document.getElementById("btn-edit-skill-in-editor").addEventListener("click", () => {
    if (selectedPreviewSkill && selectedPreviewSkill.path) {
      openFileInEditor(selectedPreviewSkill.path, true);
    }
  });

  document.getElementById("btn-save-cust").addEventListener("click", async () => {
    const scope = document.getElementById("cust-scope").value;
    const item_type = document.getElementById("cust-type").value;
    const name = document.getElementById("cust-name").value.trim();
    const description = document.getElementById("cust-desc").value.trim();
    const content = document.getElementById("cust-body").value;
    const fb = document.getElementById("quick-cust-feedback");
    if (!name) {
      if (fb) { fb.textContent = "Please enter a slug name."; fb.style.color = "#fca5a5"; }
      return;
    }
    const resp = await fetch("/api/customizations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ workspace: activeWorkspace, scope, item_type, name, description, content })
    });
    if (resp.ok) {
      document.getElementById("cust-name").value = "";
      document.getElementById("cust-desc").value = "";
      document.getElementById("cust-body").value = "";
      document.getElementById("new-cust-drawer").style.display = "none";
      if (fb) fb.textContent = "";
      await loadCustomizations();
      setSkillsFilterPill(item_type === "skill" ? "created" : item_type);
      switchMainTab("skills");
    }
  });

  // New chat session
  document.getElementById("btn-new-session").addEventListener("click", async () => {
    const provider = document.getElementById("top-provider-select").value;
    const model = document.getElementById("top-model-select").value || "pro";
    const resp = await fetch("/api/conversations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: `Session ${new Date().toLocaleTimeString()}`, workspace: activeWorkspace, provider, model })
    });
    if (resp.ok) {
      const d = await resp.json();
      await loadConversations(d.conversation.conversation_id);
      switchMainTab("chat");
    }
  });

  // Slash command chips
  document.querySelectorAll(".slash-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      const inp = document.getElementById("chat-input");
      inp.value = chip.dataset.cmd + inp.value;
      inp.focus();
    });
  });

  document.getElementById("btn-send-chat").addEventListener("click", sendChatTurn);
  document.getElementById("chat-input").addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      sendChatTurn();
    }
  });

  bindGlobalKeyboardScrolling();
  loadModelHouse();
  loadWorkspaceTree();
  loadConversations();
  loadGuardrailsLab();
  loadMcpConfigSnippet();
}

document.addEventListener("DOMContentLoaded", initAiLabs);
