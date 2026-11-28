/**
 * AiLabs — Prompting Page Controller (/)
 */

let activeConversationId = "";
let modelHouse = null;
let webAccess = localStorage.getItem("ailabs_internet_access") === "1";

function syncWebButton() {
  const btn = document.getElementById("btn-web-toggle");
  if (!btn) return;
  btn.classList.toggle("active", webAccess);
  btn.textContent = webAccess ? "🌐 Web: On" : "🌐 Web: Off";
}

function populateModels(providerId) {
  const sel = document.getElementById("model-select");
  if (!sel || !modelHouse || !modelHouse.providers[providerId]) return;
  const p = modelHouse.providers[providerId];
  const tiers = p.tiers || {};
  const tierOpts = [
    `<option value="pro">pro (${esc(tiers.pro)})</option>`,
    `<option value="flash">flash (${esc(tiers.flash)})</option>`,
    `<option value="flash_lite">flash_lite (${esc(tiers.flash_lite)})</option>`
  ];
  const explicitOpts = (p.available_models || []).map((m) => `<option value="${esc(m)}">${esc(m)}</option>`);
  sel.innerHTML = `<optgroup label="Tiers">${tierOpts.join("")}</optgroup><optgroup label="Models">${explicitOpts.join("")}</optgroup>`;
}

async function loadProviders() {
  const resp = await fetch("/api/providers");
  if (!resp.ok) return;
  modelHouse = await resp.json();
  const ps = document.getElementById("provider-select");
  ps.value = modelHouse.active_provider;
  populateModels(ps.value);
}

async function loadSessions(selectId = "") {
  const resp = await fetch("/api/conversations");
  if (!resp.ok) return;
  const data = await resp.json();
  const convs = data.conversations || [];

  if (selectId) {
    activeConversationId = selectId;
  } else if (!activeConversationId && convs.length > 0) {
    activeConversationId = convs[0].conversation_id;
  }

  const list = document.getElementById("sessions-list");
  list.innerHTML =
    convs
      .slice(0, 35)
      .map(
        (c) => `
      <div class="history-item ${c.conversation_id === activeConversationId ? "active" : ""}" data-cid="${esc(c.conversation_id)}">
        <span class="history-title" title="${esc(c.title || c.conversation_id)}">${esc(c.title || c.conversation_id.slice(0, 8))}</span>
        <span class="history-item-right">
          <span class="muted-sm">${esc(c.provider)}</span>
          <button type="button" class="history-del-btn" data-del-cid="${esc(c.conversation_id)}" data-del-title="${esc(c.title || "this chat")}" title="Delete chat" aria-label="Delete chat">✕</button>
        </span>
      </div>`
      )
      .join("") || `<div class="muted-sm" style="padding:8px;">No sessions yet.</div>`;

  list.querySelectorAll(".history-item").forEach((el) => {
    el.addEventListener("click", () => {
      activeConversationId = el.dataset.cid;
      loadSessions(activeConversationId);
      loadSessionDetail(activeConversationId);
    });
  });

  list.querySelectorAll(".history-del-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      deleteChat(btn.dataset.delCid, btn.dataset.delTitle);
    });
  });

  if (activeConversationId) {
    await loadSessionDetail(activeConversationId);
  } else {
    renderTranscript([], {});
  }
}

async function deleteChat(cid, title = "this chat") {
  if (!cid) return;
  if (!window.confirm(`Delete "${title}" permanently?`)) return;

  const resp = await fetch(`/api/conversations/${encodeURIComponent(cid)}`, { method: "DELETE" });
  if (!resp.ok) return;
  const data = await resp.json();
  const remaining = data.conversations || [];

  if (activeConversationId === cid) {
    activeConversationId = remaining.length > 0 ? remaining[0].conversation_id : "";
  }

  if (!activeConversationId) {
    await startFreshChat();
  } else {
    await loadSessions(activeConversationId);
  }
}

function updateContextBadge(steps) {
  const badge = document.getElementById("context-status-badge");
  if (!badge) return;
  const userTurns = (steps || []).filter((s) => s.type === "USER_INPUT").length;
  if (userTurns === 0) {
    badge.className = "context-badge fresh";
    badge.textContent = "Fresh context";
  } else {
    badge.className = "context-badge";
    badge.textContent = `${userTurns} ${userTurns === 1 ? "turn" : "turns"} in context`;
  }
}

async function startFreshChat() {
  const provider = document.getElementById("provider-select").value;
  const model = document.getElementById("model-select").value || "pro";
  const resp = await fetch("/api/conversations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: `New Chat · ${new Date().toLocaleTimeString()}`, provider, model })
  });
  if (!resp.ok) return;
  const d = await resp.json();
  activeConversationId = d.conversation.conversation_id;

  // Clear URL ?skill= param if present so reload stays clean
  if (window.location.search) {
    window.history.replaceState({}, "", "/");
  }
  const inp = document.getElementById("prompt-input");
  if (inp) {
    inp.value = "";
    inp.focus();
  }
  await loadSessions(activeConversationId);

  const badge = document.getElementById("context-status-badge");
  if (badge) {
    badge.className = "context-badge fresh";
    badge.textContent = "✓ Fresh context started";
  }
}

async function loadSessionDetail(cid) {
  const resp = await fetch(`/api/conversations/${encodeURIComponent(cid)}`);
  if (!resp.ok) return;
  const data = await resp.json();
  const lbl = document.getElementById("session-title-label");
  if (lbl) lbl.textContent = data.metadata?.title || "Active Session";
  const steps = data.transcript || [];
  updateContextBadge(steps);
  renderTranscript(steps, data.metadata || {});
}

function renderTranscript(steps, meta) {
  const inner = document.getElementById("chat-feed-inner");
  const feed = document.getElementById("chat-feed");

  if (!steps || steps.length === 0) {
    inner.innerHTML = `
      <div class="empty-hero">
        <h2>What would you like to build or inspect?</h2>
        <p>Prompt local Ollama models or cloud providers with 22 native tools, live web search, and all built-in or created skills.</p>
        <div class="starter-prompts">
          <button type="button" class="starter-btn" data-prompt="Use the owasp-top10-code-auditor skill to audit the current workspace for security issues.">
            <strong>Run a Security Code Audit</strong>
            Invoke the built-in OWASP Top 10 auditor skill
          </button>
          <button type="button" class="starter-btn" data-prompt="Summarize the architecture of this repository and list the main entrypoints.">
            <strong>Explore Repository Architecture</strong>
            Read workspace files and explain the structure
          </button>
          <button type="button" class="starter-btn" data-prompt="What is today's date and what are the latest developments in AI agent security?" data-web="1">
            <strong>Search the Live Web</strong>
            Ground local Ollama with live internet results
          </button>
          <button type="button" class="starter-btn" data-prompt="/plan Design a new custom skill for automating API contract testing.">
            <strong>Plan a New Skill</strong>
            Start with structured /plan mode before coding
          </button>
        </div>
      </div>`;

    inner.querySelectorAll(".starter-btn").forEach((b) => {
      b.addEventListener("click", () => {
        if (b.dataset.web === "1") {
          webAccess = true;
          localStorage.setItem("ailabs_internet_access", "1");
          syncWebButton();
        }
        const inp = document.getElementById("prompt-input");
        inp.value = b.dataset.prompt;
        inp.focus();
      });
    });
    renderModal(meta);
    return;
  }

  inner.innerHTML = steps
    .map((st) => {
      if (st.type === "USER_INPUT") {
        const m = /<USER_REQUEST>\n([\s\S]*?)\n<\/USER_REQUEST>/.exec(st.content || "");
        const txt = m ? m[1] : st.content;
        return `<div class="msg-row"><div class="msg-bubble-user">${esc(txt)}</div></div>`;
      }
      if (st.type === "SYSTEM_WAKEUP") {
        return `<div class="msg-row"><div class="msg-bubble-agent"><span class="tag tag-indigo">Background Update</span><pre class="code-block" style="margin-top:8px;">${esc(st.content)}</pre></div></div>`;
      }
      const think = st.thinking
        ? `<details class="think-panel"><summary style="cursor:pointer;font-weight:600;">Thinking trace</summary><div style="white-space:pre-wrap;margin-top:6px;">${esc(st.thinking)}</div></details>`
        : "";
      const tools = (st.tool_results || [])
        .map((tr) => {
          const rawArgs = JSON.stringify(tr.arguments || {});
          const shortArgs = rawArgs.length > 72 ? `${rawArgs.slice(0, 69)}...` : rawArgs;
          return `
          <details class="tool-panel">
            <summary style="cursor:pointer;color:#93c5fd;"><strong>${esc(tr.name)}</strong> <span style="opacity:0.7;">${esc(shortArgs)}</span></summary>
            <pre style="white-space:pre-wrap;margin-top:8px;color:#cbd5e1;max-height:220px;overflow:auto;">${esc(tr.output)}</pre>
          </details>`;
        })
        .join("");
      return `
        <div class="msg-row">
          <div class="msg-bubble-agent">
            <div class="msg-role-label">AiLabs</div>
            ${think}${tools}${st.content ? renderRichMarkdown(st.content) : ""}
          </div>
        </div>`;
    })
    .join("");

  feed.scrollTop = feed.scrollHeight;
  renderModal(meta);
}

function renderModal(meta) {
  const slot = document.getElementById("modal-slot");
  slot.innerHTML = "";
  if (meta && meta.pending_question && Array.isArray(meta.pending_question.questions)) {
    const q = meta.pending_question.questions[0];
    if (q) {
      const opts = (q.options || [])
        .map((o) => `<button type="button" class="btn btn-secondary btn-sm js-ans" data-ans="${esc(o)}">${esc(o)}</button>`)
        .join(" ");
      slot.innerHTML = `
        <div class="card" style="margin-bottom:10px;border-color:var(--accent);">
          <div class="card-title">${esc(q.question)}</div>
          <div class="row row-wrap" style="margin-top:10px;">${opts}</div>
        </div>`;
      slot.querySelectorAll(".js-ans").forEach((b) => {
        b.addEventListener("click", () => {
          document.getElementById("prompt-input").value = b.dataset.ans;
          sendTurn();
        });
      });
    }
  } else if (meta && meta.pending_permission) {
    const p = meta.pending_permission;
    slot.innerHTML = `
      <div class="card" style="margin-bottom:10px;border-color:var(--amber);">
        <div class="card-title">Permission requested: <code>${esc(p.action)}</code> on <code>${esc(p.target)}</code></div>
        <div class="muted-sm" style="margin-bottom:10px;">${esc(p.reason || "")}</div>
        <button id="btn-approve-perm" type="button" class="btn btn-primary btn-sm">Approve Permission</button>
      </div>`;
    const btn = document.getElementById("btn-approve-perm");
    if (btn) {
      btn.addEventListener("click", async () => {
        await fetch("/api/permissions/grant", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ conversation_id: activeConversationId })
        });
        await loadSessionDetail(activeConversationId);
      });
    }
  }
}

async function sendTurn() {
  const input = document.getElementById("prompt-input");
  const text = input.value.trim();
  if (!text) return;

  const btn = document.getElementById("btn-send");
  const provider = document.getElementById("provider-select").value;
  const model = document.getElementById("model-select").value || "pro";

  input.value = "";
  btn.disabled = true;
  btn.textContent = "Thinking...";

  const inner = document.getElementById("chat-feed-inner");
  const feed = document.getElementById("chat-feed");
  if (inner.querySelector(".empty-hero")) inner.innerHTML = "";
  inner.innerHTML += `<div class="msg-row"><div class="msg-bubble-user">${esc(text)}</div></div>`;
  inner.innerHTML += `<div class="msg-row"><div class="msg-bubble-agent"><span class="muted">${webAccess ? "Searching live web & reasoning with" : "Reasoning with"} ${esc(provider)} / ${esc(model)}...</span></div></div>`;
  feed.scrollTop = feed.scrollHeight;

  try {
    const resp = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        conversation_id: activeConversationId,
        message: text,
        provider,
        model,
        internet_access: webAccess
      })
    });
    const res = await resp.json();
    activeConversationId = res.conversation_id || activeConversationId;
    await loadSessionDetail(activeConversationId);
    await loadSessions(activeConversationId);
  } finally {
    btn.disabled = false;
    btn.textContent = "Send";
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("prompt");
  syncWebButton();
  bindArrowKeyScrolling(() => document.getElementById("chat-feed"));

  const preloadPromptModel = createModelPreloader({
    bannerId: "prompt-model-loader",
    labelId: "prompt-loader-label",
    timerId: "prompt-loader-timer",
    fillId: "prompt-loader-fill",
    actionBtnIds: ["btn-send"]
  });

  document.getElementById("btn-toggle-history").addEventListener("click", () => {
    document.getElementById("prompt-layout").classList.toggle("sidebar-hidden");
  });

  document.getElementById("btn-web-toggle").addEventListener("click", () => {
    webAccess = !webAccess;
    localStorage.setItem("ailabs_internet_access", webAccess ? "1" : "0");
    syncWebButton();
  });

  document.getElementById("slash-insert").addEventListener("change", (e) => {
    const val = e.target.value;
    if (!val) return;
    const inp = document.getElementById("prompt-input");
    inp.value = val + inp.value;
    inp.focus();
    e.target.value = "";
  });

  document.getElementById("provider-select").addEventListener("change", async (e) => {
    const prov = e.target.value;
    populateModels(prov);
    await fetch("/api/providers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ active_provider: prov })
    });
    const selectedModel = document.getElementById("model-select").value || "pro";
    preloadPromptModel(prov, selectedModel);
  });

  document.getElementById("model-select").addEventListener("change", (e) => {
    const prov = document.getElementById("provider-select").value;
    preloadPromptModel(prov, e.target.value || "pro");
  });

  document.getElementById("btn-new-chat").addEventListener("click", startFreshChat);
  document.getElementById("btn-new-chat-top").addEventListener("click", startFreshChat);
  document.getElementById("btn-delete-chat-top").addEventListener("click", () => {
    const title = document.getElementById("session-title-label")?.textContent || "this chat";
    deleteChat(activeConversationId, title);
  });

  document.getElementById("btn-send").addEventListener("click", sendTurn);
  document.getElementById("prompt-input").addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") sendTurn();
  });

  await Promise.all([loadProviders(), loadSessions()]);

  // Handle deep link from Skills Showcase: /?skill=<name>
  const params = new URLSearchParams(window.location.search);
  const prefillSkill = params.get("skill");
  if (prefillSkill) {
    const inp = document.getElementById("prompt-input");
    inp.value = `Use the ${prefillSkill} skill to help me with: `;
    inp.focus();
  }
});
