/**
 * AiLabs — 3-Pane Multi-Provider Agentic Coding IDE Frontend
 * Providers: Local Ollama, Google Gemini API, Anthropic Claude API, OpenAI API
 */

let activeConversationId = "";
let activeWorkspace = "";
let browseParentPath = "";
let activeOpenFile = "";
let activeCursorLine = 1;
let modelHouse = null;
let internetAccessEnabled = localStorage.getItem("ailabs_internet_access") === "1";

function updateInternetToggleUI() {
  const btn = document.getElementById("btn-toggle-internet");
  if (!btn) return;
  btn.classList.toggle("active", internetAccessEnabled);
  btn.textContent = internetAccessEnabled ? "🌐 Internet Access: ON" : "🌐 Internet Access: OFF";
}

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function switchRightTab(tabId) {
  document.querySelectorAll(".rtab").forEach((b) => b.classList.toggle("active", b.dataset.rtab === tabId));
  document.querySelectorAll(".rpane").forEach((p) => p.classList.toggle("active", p.id === `rpane-${tabId}`));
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
    : `Ollama offline at ${esc(ol.endpoint || ":11434")} — start <code>ollama serve</code> or use Gemini / Claude / OpenAI below.`;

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
    modelHouse = await resp.json();
    populateTopModelDropdown(activeProv);
    document.getElementById("mh-google-key").value = "";
    document.getElementById("mh-claude-key").value = "";
    document.getElementById("mh-openai-key").value = "";
    await loadModelHouse();
  }
}

// ============================================================================
// 2. WORKSPACE FILE TREE, CODE EDITOR & 6-PART CUSTOMIZATIONS
// ============================================================================
async function loadWorkspaceTree(path = "") {
  const q = path ? `?path=${encodeURIComponent(path)}` : "";
  const resp = await fetch(`/api/workspace/tree${q}`);
  if (!resp.ok) return;
  const data = await resp.json();
  activeWorkspace = data.current_path;
  browseParentPath = data.parent_path;
  document.getElementById("ws-path-input").value = activeWorkspace;

  const treeEl = document.getElementById("ws-file-tree");
  treeEl.innerHTML = (data.entries || [])
    .map((e) => {
      if (e.type === "directory") {
        return `<div class="list-row ws-dir" data-path="${esc(e.path)}"><span>📁 ${esc(e.name)}</span></div>`;
      }
      return `<div class="list-row ws-file" data-path="${esc(e.path)}"><span>📄 ${esc(e.name)}</span><span class="muted-xs">${e.size_bytes}B</span></div>`;
    })
    .join("");

  treeEl.querySelectorAll(".ws-dir").forEach((el) => {
    el.addEventListener("click", () => loadWorkspaceTree(el.dataset.path));
  });
  treeEl.querySelectorAll(".ws-file").forEach((el) => {
    el.addEventListener("click", () => openFileInEditor(el.dataset.path));
  });

  await loadCustomizations();
}

async function openFileInEditor(filePath) {
  const resp = await fetch(`/api/workspace/file?path=${encodeURIComponent(filePath)}`);
  if (!resp.ok) return;
  const data = await resp.json();
  activeOpenFile = data.path;
  activeCursorLine = 1;
  document.getElementById("editor-filepath").textContent = data.path;
  document.getElementById("code-editor").value = data.content;
  updateContextMetadataBar();
  switchRightTab("editor");
  await loadCustomizations();
}

function updateContextMetadataBar() {
  const bar = document.getElementById("active-context-bar");
  if (!activeOpenFile) {
    bar.textContent = "Context Metadata: No file open in editor.";
  } else {
    bar.innerHTML = `Context Metadata attached to turn: <code>${esc(activeOpenFile)}</code> (cursor line <strong>${activeCursorLine}</strong>)`;
  }
}

async function loadCustomizations() {
  const q = `?workspace=${encodeURIComponent(activeWorkspace)}&active_file=${encodeURIComponent(activeOpenFile || "")}`;
  const resp = await fetch(`/api/customizations${q}`);
  if (!resp.ok) return;
  const c = await resp.json();
  const box = document.getElementById("customizations-summary");

  const skillItems = (c.skills || [])
    .map(
      (s) => `
      <div class="list-row cust-open-file" data-path="${esc(s.path)}" data-search="${esc((s.name + " " + s.scope + " " + (s.description || "")).toLowerCase())}" title="${esc(s.description)}">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">⚡ ${esc(s.name)}</span>
        <span class="badge">${esc(s.scope)}</span>
      </div>`
    )
    .join("");

  const ruleItems = (c.rules || [])
    .map(
      (r) => `
      <div class="list-row cust-open-file" data-path="${esc(r.path)}" data-search="${esc((r.name + " " + r.scope).toLowerCase())}">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">📏 ${esc(r.name)}</span>
        <span class="badge">${esc(r.scope)}</span>
      </div>`
    )
    .join("");

  const agentItems = (c.agents || [])
    .map(
      (a) => `
      <div class="list-row cust-open-file" data-path="${esc(a.path || "")}" data-search="${esc((a.name + " " + a.scope).toLowerCase())}">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">🕵️ ${esc(a.name)}</span>
        <span class="badge">${esc(a.scope)}</span>
      </div>`
    )
    .join("");

  box.innerHTML = `
    <div class="muted-xs" style="margin:4px 0;">
      Active: <strong>${(c.skills || []).length}</strong> Skills &bull;
      <strong>${(c.rules || []).length}</strong> Rules &bull;
      <strong>${(c.agents || []).length}</strong> Agents &bull;
      <strong>${(c.hooks || []).length}</strong> Hooks &bull;
      <strong>${Object.keys(c.mcp_servers || {}).length}</strong> MCP
    </div>
    ${skillItems}
    ${ruleItems}
    ${agentItems}
  `;

  box.querySelectorAll(".cust-open-file").forEach((el) => {
    if (el.dataset.path) {
      el.addEventListener("click", () => openFileInEditor(el.dataset.path));
    }
  });

  const filterInput = document.getElementById("cust-filter");
  if (filterInput && !filterInput.dataset.bound) {
    filterInput.dataset.bound = "1";
    filterInput.addEventListener("input", () => {
      const needle = filterInput.value.trim().toLowerCase();
      document.querySelectorAll("#customizations-summary .cust-open-file").forEach((row) => {
        const hay = row.dataset.search || "";
        row.style.display = !needle || hay.includes(needle) ? "" : "none";
      });
    });
  }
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
  listEl.innerHTML = convs
    .slice(0, 20)
    .map(
      (c) => `
      <div class="list-row ${c.conversation_id === activeConversationId ? "active" : ""}" data-cid="${esc(c.conversation_id)}">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(c.title || c.conversation_id.slice(0, 8))}</span>
        <span class="muted-xs">${esc(c.provider)}</span>
      </div>`
    )
    .join("");

  listEl.querySelectorAll(".list-row").forEach((row) => {
    row.addEventListener("click", () => {
      activeConversationId = row.dataset.cid;
      loadConversations(activeConversationId);
      loadConversationDetail(activeConversationId);
    });
  });

  if (activeConversationId) {
    await loadConversationDetail(activeConversationId);
  }
}

function renderRichMarkdown(md) {
  if (!md) return "";
  let html = esc(md);

  // Carousels: ````carousel ... <!-- slide --> ... ````
  html = html.replace(/````carousel\n([\s\S]*?)````/g, (_, inner) => {
    const slides = inner.split(/&lt;!--\s*slide\s*--&gt;/i);
    return `<div class="tool-box"><strong>🎠 Carousel (${slides.length} slides)</strong>` +
      slides.map((s, idx) => `<div style="border-top:1px solid #1e293b;padding-top:6px;margin-top:6px;"><span class="badge">Slide ${idx + 1}</span><div style="white-space:pre-wrap;margin-top:4px;">${s.trim()}</div></div>`).join("") +
      `</div>`;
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

  // Clickable file:// links with optional #L10-L20 line jump!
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
      await openFileInEditor(a.dataset.path);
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
        <strong>Welcome to AiLabs Agentic IDE</strong>
        <p class="muted-xs" style="margin-top:6px;">
          Select <strong>Ollama</strong>, <strong>Google Gemini</strong>, <strong>Anthropic Claude</strong>, or <strong>OpenAI</strong> in the top bar.
          Toggle <strong>🌐 Internet Access</strong> below to search the live web for any prompt (even with local Ollama models!), or ask AiLabs to inspect files, edit code, run tests, and invoke skills or subagents.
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
            <pre style="white-space:pre-wrap;margin:4px 0 8px;color:#93c5fd;max-height:120px;overflow:auto;">${esc(prettyArgs)}</pre>
            <div style="font-size:0.74rem;color:#94a3b8;">Output:</div>
            <pre style="white-space:pre-wrap;margin-top:4px;color:#cbd5e1;max-height:220px;overflow:auto;">${esc(tr.output)}</pre>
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
        <div class="drawer-box" style="margin:0 16px 8px;border-color:#6366f1;">
          <strong style="font-size:0.82rem;">❓ ${esc(q.question)}</strong>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;">${opts}</div>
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
      <div class="drawer-box" style="margin:0 16px 8px;border-color:#f59e0b;">
        <strong style="font-size:0.82rem;">🔐 Permission Requested: <code>${esc(p.action)}</code> on <code>${esc(p.target)}</code></strong>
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
  const taskRows = tasks.map((t) => `<div class="list-row"><span>⚙️ ${esc(t.command.slice(0, 32))}</span><span class="badge">${esc(t.status)}</span></div>`);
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
    if (activeOpenFile) {
      await openFileInEditor(activeOpenFile);
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "▶ Send";
  }
}

function initAiLabs() {
  document.querySelectorAll(".rtab").forEach((b) => {
    b.addEventListener("click", () => switchRightTab(b.dataset.rtab));
  });
  document.getElementById("btn-open-model-house").addEventListener("click", () => switchRightTab("models"));

  const internetBtn = document.getElementById("btn-toggle-internet");
  if (internetBtn) {
    updateInternetToggleUI();
    internetBtn.addEventListener("click", () => {
      internetAccessEnabled = !internetAccessEnabled;
      localStorage.setItem("ailabs_internet_access", internetAccessEnabled ? "1" : "0");
      updateInternetToggleUI();
    });
  }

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

  document.getElementById("btn-refresh-providers").addEventListener("click", loadModelHouse);
  document.getElementById("btn-save-model-house").addEventListener("click", saveModelHouse);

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
    await fetch("/api/workspace/file", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: activeOpenFile, content: editor.value })
    });
  });

  document.getElementById("btn-toggle-new-cust").addEventListener("click", () => {
    const d = document.getElementById("new-cust-drawer");
    d.style.display = d.style.display === "none" ? "block" : "none";
  });

  document.getElementById("btn-save-cust").addEventListener("click", async () => {
    const scope = document.getElementById("cust-scope").value;
    const item_type = document.getElementById("cust-type").value;
    const name = document.getElementById("cust-name").value.trim();
    const description = document.getElementById("cust-desc").value.trim();
    const content = document.getElementById("cust-body").value;
    await fetch("/api/customizations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ workspace: activeWorkspace, scope, item_type, name, description, content })
    });
    document.getElementById("new-cust-drawer").style.display = "none";
    await loadCustomizations();
  });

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
    }
  });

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

  loadModelHouse();
  loadWorkspaceTree();
  loadConversations();
}

document.addEventListener("DOMContentLoaded", initAiLabs);
