/**
 * AiLabs — Prompting Page Controller (/)
 * Supports live SSE token streaming + Stop, auto-titling, search/rename/export/delete chats,
 * Local RAG Docs toggle, Live Web toggle, Personas, Drag-and-Drop file/image attachments,
 * and Edit & Resend / Regenerate message turns.
 */

let activeConversationId = "";
let conversationsCache = [];
let activeTranscriptCache = [];
let modelHouse = null;
let webAccess = localStorage.getItem("ailabs_internet_access") === "1";
let kbAccess = localStorage.getItem("ailabs_kb_access") === "1";
let pendingAttachments = [];
let activeAbortController = null;

function syncToggleButtons() {
  const wBtn = document.getElementById("btn-web-toggle");
  if (wBtn) {
    wBtn.classList.toggle("active", webAccess);
    wBtn.textContent = webAccess ? "🌐 Web: On" : "🌐 Web: Off";
  }
  const kBtn = document.getElementById("btn-kb-toggle");
  if (kBtn) {
    kBtn.classList.toggle("active", kbAccess);
    kBtn.textContent = kbAccess ? "📚 Docs: On" : "📚 Docs: Off";
  }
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

// ============================================================================
// CONVERSATION SIDEBAR (SEARCH, RENAME, DELETE, EXPORT, FRESH CHAT)
// ============================================================================
function renderSessionsList() {
  const list = document.getElementById("sessions-list");
  const q = (document.getElementById("history-search")?.value || "").trim().toLowerCase();
  const filtered = conversationsCache.filter((c) => {
    if (!q) return true;
    return `${c.title || ""} ${c.provider || ""} ${c.model || ""}`.toLowerCase().includes(q);
  });

  list.innerHTML =
    filtered
      .slice(0, 50)
      .map(
        (c) => `
      <div class="history-item ${c.conversation_id === activeConversationId ? "active" : ""}" data-cid="${esc(c.conversation_id)}">
        <span class="history-title" title="${esc(c.title || c.conversation_id)}">${esc(c.title || c.conversation_id.slice(0, 8))}</span>
        <span class="history-item-right">
          <button type="button" class="history-del-btn js-ren-btn" data-cid="${esc(c.conversation_id)}" data-title="${esc(c.title || "")}" title="Rename chat">✎</button>
          <button type="button" class="history-del-btn js-del-btn" data-cid="${esc(c.conversation_id)}" data-title="${esc(c.title || "this chat")}" title="Delete chat">✕</button>
        </span>
      </div>`
      )
      .join("") || `<div class="muted-sm" style="padding:8px;">No matching sessions.</div>`;

  list.querySelectorAll(".history-item").forEach((el) => {
    el.addEventListener("click", () => {
      activeConversationId = el.dataset.cid;
      renderSessionsList();
      loadSessionDetail(activeConversationId);
    });
  });

  list.querySelectorAll(".js-ren-btn").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      const next = window.prompt("Rename conversation:", btn.dataset.title || "");
      if (!next || !next.trim()) return;
      await fetch(`/api/conversations/${encodeURIComponent(btn.dataset.cid)}/rename`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: next.trim() })
      });
      await loadSessions(activeConversationId);
    });
  });

  list.querySelectorAll(".js-del-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      deleteChat(btn.dataset.cid, btn.dataset.title);
    });
  });
}

async function loadSessions(selectId = "") {
  const resp = await fetch("/api/conversations");
  if (!resp.ok) return;
  const data = await resp.json();
  conversationsCache = data.conversations || [];

  if (selectId) {
    activeConversationId = selectId;
  } else if (!activeConversationId && conversationsCache.length > 0) {
    activeConversationId = conversationsCache[0].conversation_id;
  }

  renderSessionsList();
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
  pendingAttachments = [];
  renderAttachmentChips();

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
  activeTranscriptCache = data.transcript || [];
  updateContextBadge(activeTranscriptCache);
  renderTranscript(activeTranscriptCache, data.metadata || {});
}

// ============================================================================
// FILE & IMAGE ATTACHMENTS (DRAG-AND-DROP + FILE PICKER)
// ============================================================================
function renderAttachmentChips() {
  const bar = document.getElementById("attach-chips");
  if (!bar) return;
  if (pendingAttachments.length === 0) {
    bar.style.display = "none";
    bar.innerHTML = "";
    return;
  }
  bar.style.display = "flex";
  bar.innerHTML = pendingAttachments
    .map(
      (a, idx) => `
      <span class="attach-chip">
        ${a.preview_url ? `<img src="${a.preview_url}" class="attach-thumb" alt="" />` : "📄"}
        <span>${esc(a.name)}</span>
        <button type="button" class="attach-rm" data-aidx="${idx}" title="Remove">✕</button>
      </span>`
    )
    .join("");
  bar.querySelectorAll(".attach-rm").forEach((b) => {
    b.addEventListener("click", () => {
      pendingAttachments.splice(parseInt(b.dataset.aidx, 10), 1);
      renderAttachmentChips();
    });
  });
}

const BINARY_DOC_RE = /\.(pdf|docx|xlsx|zip)$/i;

async function readFileAsDataUrl(file) {
  return new Promise((resolve) => {
    const fr = new FileReader();
    fr.onload = () => resolve(String(fr.result || ""));
    fr.readAsDataURL(file);
  });
}

async function ingestFiles(fileList) {
  for (const file of Array.from(fileList || []).slice(0, 6)) {
    const mime = file.type || "text/plain";
    if (mime.startsWith("image/")) {
      const dataUrl = await readFileAsDataUrl(file);
      pendingAttachments.push({
        name: file.name,
        mime_type: mime,
        data_base64: dataUrl,
        preview_url: dataUrl
      });
    } else if (BINARY_DOC_RE.test(file.name)) {
      const dataUrl = await readFileAsDataUrl(file);
      const resp = await fetch("/api/files/extract", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename: file.name, base64: dataUrl })
      });
      const data = await resp.json();
      if (resp.ok && data.text) {
        pendingAttachments.push({
          name: `${file.name} (${data.format} · ${data.chars} chars)`,
          mime_type: "text/plain",
          content_text: data.text.slice(0, 24000)
        });
      } else {
        window.alert(`Could not extract "${file.name}": ${data.error || "parse error"}`);
      }
    } else {
      const text = await file.text();
      pendingAttachments.push({
        name: file.name,
        mime_type: mime,
        content_text: text.slice(0, 18000)
      });
    }
  }
  renderAttachmentChips();
}

// ============================================================================
// TRANSCRIPT RENDERING + EDIT & RESEND / REGENERATE / COPY
// ============================================================================
function extractCleanUser(raw) {
  const m = /<USER_REQUEST>\n([\s\S]*?)\n<\/USER_REQUEST>/.exec(raw || "");
  return (m ? m[1] : raw || "").trim();
}

function renderTranscript(steps, meta) {
  const inner = document.getElementById("chat-feed-inner");
  const feed = document.getElementById("chat-feed");

  if (!steps || steps.length === 0) {
    inner.innerHTML = `
      <div class="empty-hero">
        <h2>What would you like to build or inspect?</h2>
        <p>Stream answers live from local Ollama or cloud providers with 22 native tools, live web search, local RAG docs, and file/image attachments.</p>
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
          syncToggleButtons();
        }
        const inp = document.getElementById("prompt-input");
        inp.value = b.dataset.prompt;
        inp.focus();
      });
    });
    renderModal(meta);
    return;
  }

  let lastUserText = "";
  let lastUserStepIdx = 0;

  inner.innerHTML = steps
    .map((st, arrIdx) => {
      const sidx = typeof st.step_index === "number" ? st.step_index : arrIdx;
      if (st.type === "USER_INPUT") {
        const cleanTxt = extractCleanUser(st.content);
        lastUserText = cleanTxt;
        lastUserStepIdx = sidx;
        return `
          <div class="msg-row">
            <div class="msg-bubble-user">${esc(cleanTxt)}</div>
            <div class="msg-actions msg-actions-user">
              <button type="button" class="msg-act-btn js-edit-turn" data-sidx="${sidx}" data-txt="${esc(cleanTxt)}">Edit &amp; Resend</button>
            </div>
          </div>`;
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
          const diffHtml = tr.diff
            ? `<div style="margin-top:8px;"><div class="muted-sm" style="margin-bottom:4px;">File Diff: <a href="/workspace?file=${encodeURIComponent(tr.file_path || "")}" style="color:var(--cyan);text-decoration:underline;">${esc(tr.file_path || "")}</a></div>${renderRichMarkdown("```diff\n" + tr.diff + "\n```")}</div>`
            : "";
          return `
          <details class="tool-panel" ${tr.diff ? "open" : ""}>
            <summary style="cursor:pointer;color:#93c5fd;"><strong>${esc(tr.name)}</strong> <span style="opacity:0.7;">${esc(shortArgs)}</span>${tr.diff ? ` <span class="tag tag-emerald" style="margin-left:6px;">Edited File</span>` : ""}</summary>
            ${diffHtml}
            <pre style="white-space:pre-wrap;margin-top:8px;color:#cbd5e1;max-height:220px;overflow:auto;">${esc(tr.output)}</pre>
          </details>`;
        })
        .join("");

      const hasReply = Boolean((st.content || "").trim());
      return `
        <div class="msg-row">
          <div class="msg-bubble-agent">
            <div class="msg-role-label">AiLabs</div>
            ${think}${tools}${hasReply ? renderRichMarkdown(st.content) : ""}
            ${
              hasReply
                ? `<div class="msg-actions">
                    <button type="button" class="msg-act-btn js-copy-msg" data-raw="${esc(st.content)}">Copy</button>
                    <button type="button" class="msg-act-btn js-regen-turn" data-user-sidx="${lastUserStepIdx}" data-user-txt="${esc(lastUserText)}">Regenerate</button>
                  </div>`
                : ""
            }
          </div>
        </div>`;
    })
    .join("");

  inner.querySelectorAll(".js-copy-msg").forEach((b) => {
    b.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(b.dataset.raw || "");
        b.textContent = "Copied";
        setTimeout(() => { b.textContent = "Copy"; }, 1500);
      } catch (_) {}
    });
  });

  inner.querySelectorAll(".js-edit-turn").forEach((b) => {
    b.addEventListener("click", async () => {
      const sidx = parseInt(b.dataset.sidx, 10);
      await fetch(`/api/conversations/${encodeURIComponent(activeConversationId)}/rewind`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ step_index: sidx })
      });
      await loadSessionDetail(activeConversationId);
      const inp = document.getElementById("prompt-input");
      inp.value = b.dataset.txt || "";
      inp.focus();
    });
  });

  inner.querySelectorAll(".js-regen-turn").forEach((b) => {
    b.addEventListener("click", async () => {
      const userIdx = parseInt(b.dataset.userSidx, 10);
      const userTxt = b.dataset.userTxt || "";
      if (!userTxt) return;
      await fetch(`/api/conversations/${encodeURIComponent(activeConversationId)}/rewind`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ step_index: userIdx })
      });
      document.getElementById("prompt-input").value = userTxt;
      await sendTurn();
    });
  });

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

// ============================================================================
// LIVE SSE TOKEN STREAMING + STOP BUTTON
// ============================================================================
async function sendTurn() {
  const input = document.getElementById("prompt-input");
  const text = input.value.trim();
  if (!text && pendingAttachments.length === 0) return;

  const sendBtn = document.getElementById("btn-send");
  const stopBtn = document.getElementById("btn-stop-stream");
  const provider = document.getElementById("provider-select").value;
  const model = document.getElementById("model-select").value || "pro";
  const persona = document.getElementById("persona-select").value || "default";
  const attsToSend = pendingAttachments.slice();

  input.value = "";
  pendingAttachments = [];
  renderAttachmentChips();

  sendBtn.style.display = "none";
  stopBtn.style.display = "inline-flex";

  const inner = document.getElementById("chat-feed-inner");
  const feed = document.getElementById("chat-feed");
  if (inner.querySelector(".empty-hero")) inner.innerHTML = "";

  const attSummary = attsToSend.length ? `\n[Attached: ${attsToSend.map((a) => a.name).join(", ")}]` : "";
  inner.innerHTML += `<div class="msg-row"><div class="msg-bubble-user">${esc(text + attSummary)}</div></div>`;

  const liveRow = document.createElement("div");
  liveRow.className = "msg-row";
  liveRow.innerHTML = `
    <div class="msg-bubble-agent">
      <div class="msg-role-label">AiLabs</div>
      <div class="muted-sm js-stream-status" style="margin-bottom:6px;">Connecting to ${esc(provider)} / ${esc(model)}...</div>
      <div class="js-stream-tools"></div>
      <div class="js-stream-body"></div>
    </div>`;
  inner.appendChild(liveRow);
  const statusEl = liveRow.querySelector(".js-stream-status");
  const toolsEl = liveRow.querySelector(".js-stream-tools");
  const bodyEl = liveRow.querySelector(".js-stream-body");
  feed.scrollTop = feed.scrollHeight;

  activeAbortController = new AbortController();
  let accumulated = "";
  let wasAborted = false;

  try {
    const resp = await fetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: activeAbortController.signal,
      body: JSON.stringify({
        conversation_id: activeConversationId,
        message: text || "Analyze the attached files/images.",
        provider,
        model,
        persona,
        internet_access: webAccess,
        knowledge_base: kbAccess,
        attachments: attsToSend.map(({ preview_url, ...rest }) => rest)
      })
    });

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const parts = buf.split("\n\n");
      buf = parts.pop() || "";
      for (const chunk of parts) {
        const line = chunk.trim();
        if (!line.startsWith("data:")) continue;
        let ev;
        try {
          ev = JSON.parse(line.slice(5).trim());
        } catch (_) {
          continue;
        }
        if (ev.type === "meta" && ev.conversation_id) {
          activeConversationId = ev.conversation_id;
        } else if (ev.type === "status") {
          statusEl.textContent = ev.text || "";
        } else if (ev.type === "tool_start") {
          const card = document.createElement("details");
          card.className = "tool-panel";
          card.dataset.tid = ev.id || ev.name;
          const rawA = JSON.stringify(ev.arguments || {});
          const shortA = rawA.length > 72 ? `${rawA.slice(0, 69)}...` : rawA;
          card.innerHTML = `<summary style="cursor:pointer;color:#7dd3fc;">⚙ <strong>${esc(ev.name)}</strong> <span style="opacity:0.7;">${esc(shortA)}</span> <span class="tag tag-cyan" style="margin-left:6px;">Running...</span></summary>`;
          toolsEl.appendChild(card);
          feed.scrollTop = feed.scrollHeight;
        } else if (ev.type === "tool_result") {
          const cards = toolsEl.querySelectorAll(".tool-panel");
          const card = Array.from(cards).reverse().find((c) => c.dataset.tid === (ev.id || ev.name)) || document.createElement("details");
          if (!card.parentElement) {
            card.className = "tool-panel";
            toolsEl.appendChild(card);
          }
          if (ev.diff) card.open = true;
          const badge = ev.blocked
            ? `<span class="tag tag-red" style="margin-left:6px;">Blocked</span>`
            : ev.diff
              ? `<span class="tag tag-emerald" style="margin-left:6px;">Edited File</span>`
              : `<span class="tag tag-emerald" style="margin-left:6px;">Done</span>`;
          const diffBlock = ev.diff
            ? `<div style="margin-top:8px;">${renderRichMarkdown("```diff\n" + ev.diff + "\n```")}</div>`
            : "";
          card.innerHTML = `
            <summary style="cursor:pointer;color:#93c5fd;">✓ <strong>${esc(ev.name)}</strong>${badge}</summary>
            ${diffBlock}
            <pre style="white-space:pre-wrap;margin-top:8px;color:#cbd5e1;max-height:200px;overflow:auto;">${esc(ev.output_preview || "")}</pre>`;
          feed.scrollTop = feed.scrollHeight;
        } else if (ev.type === "token" && ev.text) {
          statusEl.textContent = "";
          accumulated += ev.text;
          bodyEl.innerHTML = renderRichMarkdown(accumulated);
          feed.scrollTop = feed.scrollHeight;
        } else if (ev.type === "error") {
          statusEl.textContent = `Error: ${ev.error}`;
          statusEl.style.color = "#fca5a5";
        } else if (ev.type === "done" && ev.result) {
          activeConversationId = ev.result.conversation_id || activeConversationId;
        }
      }
    }
  } catch (err) {
    if (err && err.name === "AbortError") {
      wasAborted = true;
      statusEl.textContent = "Generation stopped.";
    } else {
      statusEl.textContent = `Stream notice: ${err}`;
      statusEl.style.color = "#fca5a5";
    }
  } finally {
    activeAbortController = null;
    stopBtn.style.display = "none";
    sendBtn.style.display = "inline-flex";
    if (!wasAborted && activeConversationId) {
      await loadSessions(activeConversationId);
    }
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("prompt");
  syncToggleButtons();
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
  document.getElementById("history-search").addEventListener("input", renderSessionsList);

  document.getElementById("btn-web-toggle").addEventListener("click", () => {
    webAccess = !webAccess;
    localStorage.setItem("ailabs_internet_access", webAccess ? "1" : "0");
    syncToggleButtons();
  });

  document.getElementById("btn-kb-toggle").addEventListener("click", () => {
    kbAccess = !kbAccess;
    localStorage.setItem("ailabs_kb_access", kbAccess ? "1" : "0");
    syncToggleButtons();
  });

  // File & Image Attachments (button + drag-and-drop)
  const fileInp = document.getElementById("file-attach-input");
  document.getElementById("btn-attach-file").addEventListener("click", () => fileInp.click());
  fileInp.addEventListener("change", async (e) => {
    await ingestFiles(e.target.files);
    fileInp.value = "";
  });

  const dropzone = document.getElementById("composer-dropzone");
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("drop-active");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("drop-active"));
  dropzone.addEventListener("drop", async (e) => {
    e.preventDefault();
    dropzone.classList.remove("drop-active");
    if (e.dataTransfer?.files?.length) {
      await ingestFiles(e.dataTransfer.files);
    }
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
    preloadPromptModel(prov, document.getElementById("model-select").value || "pro");
  });

  document.getElementById("model-select").addEventListener("change", (e) => {
    preloadPromptModel(document.getElementById("provider-select").value, e.target.value || "pro");
  });

  document.getElementById("btn-new-chat").addEventListener("click", startFreshChat);
  document.getElementById("btn-new-chat-top").addEventListener("click", startFreshChat);
  document.getElementById("btn-export-chat").addEventListener("click", () => {
    if (!activeConversationId) return;
    window.location.href = `/api/conversations/${encodeURIComponent(activeConversationId)}/export`;
  });
  document.getElementById("btn-delete-chat-top").addEventListener("click", () => {
    const title = document.getElementById("session-title-label")?.textContent || "this chat";
    deleteChat(activeConversationId, title);
  });

  document.getElementById("btn-stop-stream").addEventListener("click", () => {
    if (activeAbortController) activeAbortController.abort();
  });

  document.getElementById("btn-send").addEventListener("click", sendTurn);
  document.getElementById("prompt-input").addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") sendTurn();
  });

  await Promise.all([loadProviders(), loadSessions()]);

  const params = new URLSearchParams(window.location.search);
  const prefillSkill = params.get("skill");
  if (prefillSkill) {
    const inp = document.getElementById("prompt-input");
    inp.value = `Use the ${prefillSkill} skill to help me with: `;
    inp.focus();
  }
});
