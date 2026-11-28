/**
 * AiLabs — Workspace Page Controller (/workspace)
 * Includes Code Editor, Live Streaming Terminal (SSE + Kill + History), and Artifacts & Transcripts.
 */

let currentDir = "";
let parentDir = "";
let activeFile = "";
let activeTermRunId = "";
let termAbort = null;
const termHistory = [];
let termHistIdx = -1;

function switchWsMode(mode) {
  document.querySelectorAll("#ws-mode-tabs .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });
  document.getElementById("ws-view-editor").style.display = mode === "editor" ? "grid" : "none";
  document.getElementById("ws-view-terminal").style.display = mode === "terminal" ? "flex" : "none";
  document.getElementById("ws-view-api").style.display = mode === "api" ? "block" : "none";
  document.getElementById("ws-view-artifacts").style.display = mode === "artifacts" ? "block" : "none";
  if (mode === "artifacts") loadArtifactsSessions();
  if (mode === "terminal") {
    const cwdInput = document.getElementById("term-cwd");
    if (cwdInput && !cwdInput.value && currentDir) cwdInput.value = currentDir;
    document.getElementById("term-cmd-input")?.focus();
  }
}

async function loadTree(pathOverride = "") {
  const q = pathOverride ? `?path=${encodeURIComponent(pathOverride)}` : "";
  const resp = await fetch(`/api/workspace/tree${q}`);
  if (!resp.ok) return;
  const data = await resp.json();
  currentDir = data.current_path;
  parentDir = data.parent_path;
  document.getElementById("ws-path-input").value = currentDir;
  const termCwd = document.getElementById("term-cwd");
  if (termCwd && !termCwd.value) termCwd.value = currentDir;

  const tree = document.getElementById("ws-tree");
  tree.innerHTML = (data.entries || [])
    .map((e) => {
      const isDir = Boolean(e.is_dir || e.type === "directory");
      return `
      <div class="tree-row" data-path="${esc(e.path)}" data-dir="${isDir ? "1" : "0"}">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${isDir ? "📁" : "📄"} ${esc(e.name)}</span>
        <span class="muted-sm">${isDir ? "dir" : `${e.size_bytes}B`}</span>
      </div>`;
    })
    .join("");

  tree.querySelectorAll(".tree-row").forEach((row) => {
    row.addEventListener("click", () => {
      if (row.dataset.dir === "1") {
        loadTree(row.dataset.path);
      } else {
        openFile(row.dataset.path);
      }
    });
  });
}

async function openFile(filePath) {
  const resp = await fetch(`/api/workspace/file?path=${encodeURIComponent(filePath)}`);
  if (!resp.ok) return;
  const data = await resp.json();
  activeFile = data.path;
  document.getElementById("editor-filepath").textContent = data.path;
  document.getElementById("code-editor").value = data.content || "";
  document.getElementById("editor-save-msg").textContent = `${data.lines || 0} lines`;
}

// ============================================================================
// LIVE STREAMING TERMINAL (SSE + KILL + COMMAND HISTORY)
// ============================================================================
function appendTerminalNode(html, className = "") {
  const screen = document.getElementById("term-screen");
  const div = document.createElement("div");
  if (className) div.className = className;
  div.innerHTML = html;
  screen.appendChild(div);
  screen.scrollTop = screen.scrollHeight;
  return div;
}

async function runTerminalCommand(cmdOverride = "") {
  const inp = document.getElementById("term-cmd-input");
  const cmd = (cmdOverride || inp.value || "").trim();
  if (!cmd) return;
  if (!cmdOverride) inp.value = "";
  termHistory.unshift(cmd);
  termHistIdx = -1;

  const cwd = document.getElementById("term-cwd").value.trim() || currentDir;
  const runBtn = document.getElementById("btn-term-run");
  const killBtn = document.getElementById("btn-term-kill");
  const screen = document.getElementById("term-screen");

  appendTerminalNode(`${esc(cwd)} $ ${esc(cmd)}`, "terminal-prompt-line");
  const outSpan = document.createElement("span");
  screen.appendChild(outSpan);

  runBtn.disabled = true;
  killBtn.style.display = "inline-flex";
  activeTermRunId = "";
  termAbort = new AbortController();

  try {
    const resp = await fetch("/api/terminal/run-stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command: cmd, cwd, timeout_sec: 90 }),
      signal: termAbort.signal
    });
    const reader = resp.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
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
        if (ev.type === "start") {
          activeTermRunId = ev.run_id || "";
        } else if (ev.type === "output") {
          outSpan.textContent += ev.text || "";
          screen.scrollTop = screen.scrollHeight;
        } else if (ev.type === "done") {
          const ok = ev.exit_code === 0;
          appendTerminalNode(
            `${ok ? "✓" : "✕"} exit ${ev.exit_code} (${ev.elapsed_ms || 0} ms)`,
            ok ? "terminal-exit-ok" : "terminal-exit-err"
          );
        } else if (ev.type === "error") {
          appendTerminalNode(`Error: ${esc(ev.error)}`, "terminal-exit-err");
        }
      }
    }
  } catch (err) {
    if (err.name !== "AbortError") {
      appendTerminalNode(`Stream error: ${esc(String(err))}`, "terminal-exit-err");
    }
  } finally {
    activeTermRunId = "";
    termAbort = null;
    runBtn.disabled = false;
    killBtn.style.display = "none";
    inp.focus();
  }
}

async function killActiveTerminal() {
  if (activeTermRunId) {
    await fetch("/api/terminal/kill", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ run_id: activeTermRunId })
    });
    appendTerminalNode("■ Process terminated by user.", "terminal-exit-err");
  }
  if (termAbort) termAbort.abort();
}

// ============================================================================
// LIVE HTTP / API ENDPOINT & PASSIVE SECURITY HEADER TESTER (B4)
// ============================================================================
async function runApiTest() {
  const method = document.getElementById("api-method").value || "GET";
  const url = document.getElementById("api-url").value.trim();
  const headersRaw = document.getElementById("api-headers").value.trim() || "{}";
  const bodyRaw = document.getElementById("api-body").value;
  const btn = document.getElementById("btn-api-send");
  const area = document.getElementById("api-result-area");
  const statusBadge = document.getElementById("api-status-badge");
  const respMeta = document.getElementById("api-resp-meta");
  const respBody = document.getElementById("api-resp-body");
  const gradeBadge = document.getElementById("api-grade-badge");
  const secChecks = document.getElementById("api-sec-checks");

  if (!url) return;

  let parsedHeaders = {};
  try {
    parsedHeaders = JSON.parse(headersRaw);
    if (!parsedHeaders || typeof parsedHeaders !== "object" || Array.isArray(parsedHeaders)) {
      throw new Error("Headers must be a JSON object");
    }
  } catch (err) {
    area.style.display = "block";
    statusBadge.className = "tag tag-red";
    statusBadge.textContent = "INVALID HEADERS";
    respMeta.textContent = `JSON error: ${err.message}`;
    respBody.textContent = "";
    gradeBadge.className = "tag tag-slate";
    gradeBadge.textContent = "Grade —";
    secChecks.innerHTML = "";
    return;
  }

  btn.disabled = true;
  btn.textContent = "Sending...";
  area.style.display = "block";
  statusBadge.className = "tag tag-cyan";
  statusBadge.textContent = "SENDING...";
  respMeta.textContent = `${method} ${url}`;
  respBody.textContent = "Awaiting response...";

  try {
    const resp = await fetch("/api/http/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        method,
        url,
        headers: parsedHeaders,
        body: bodyRaw
      })
    });
    const data = await resp.json();

    if (!resp.ok || !data.ok) {
      statusBadge.className = "tag tag-red";
      statusBadge.textContent = "ERROR";
      respMeta.textContent = `${method} ${url} · ${data.elapsed_ms || 0} ms`;
      respBody.textContent = data.error || "Request failed.";
      gradeBadge.className = "tag tag-slate";
      gradeBadge.textContent = "Grade —";
      secChecks.innerHTML = `<div class="muted-sm">No response headers received to grade.</div>`;
      return;
    }

    const code = Number(data.status_code || 0);
    statusBadge.className =
      code >= 200 && code < 300
        ? "tag tag-emerald"
        : code >= 300 && code < 400
          ? "tag tag-cyan"
          : code >= 400 && code < 500
            ? "tag tag-amber"
            : "tag tag-red";
    statusBadge.textContent = `${code} ${data.reason || ""}`.trim();

    const hdrEntries = Object.entries(data.headers || {});
    respMeta.textContent = `${data.method} ${data.url} · ${data.elapsed_ms} ms · ${data.size_bytes} bytes · ${hdrEntries.length} response headers`;

    const hdrBlock = hdrEntries.map(([k, v]) => `${k}: ${v}`).join("\n");
    respBody.textContent = `${data.body || "(empty body)"}${hdrBlock ? `\n\n--- Response Headers ---\n${hdrBlock}` : ""}`;

    const sec = data.security || { grade: "—", score: 0, checks: [] };
    const grade = sec.grade || "—";
    gradeBadge.className =
      grade === "A" || grade === "B"
        ? "tag tag-emerald"
        : grade === "C"
          ? "tag tag-amber"
          : "tag tag-red";
    gradeBadge.textContent = `Grade ${grade} (${sec.score ?? 0}/100)`;

    const statusTag = (st) => {
      if (st === "PASS") return "tag-emerald";
      if (st === "WARN") return "tag-amber";
      if (st === "INFO") return "tag-cyan";
      return "tag-red";
    };

    secChecks.innerHTML =
      (sec.checks || [])
        .map(
          (ch) => `
        <div class="tree-row" style="flex-direction:column;align-items:stretch;gap:4px;padding:9px 11px;border:1px solid var(--border);margin-bottom:6px;cursor:default;">
          <div class="row-between" style="gap:8px;">
            <strong style="font-size:0.83rem;color:var(--text);">${esc(ch.header)}</strong>
            <span class="tag ${statusTag(ch.status)}">${esc(ch.status)}</span>
          </div>
          <div class="muted-sm" style="font-family:var(--font-mono);font-size:0.76rem;word-break:break-word;">${esc(ch.detail || "")}</div>
          ${ch.remediation && ch.status !== "PASS" ? `<div class="muted-sm" style="color:#93c5fd;font-size:0.76rem;">Fix: ${esc(ch.remediation)}</div>` : ""}
        </div>`
        )
        .join("") || `<div class="muted-sm">No security checks returned.</div>`;
  } catch (err) {
    statusBadge.className = "tag tag-red";
    statusBadge.textContent = "FAILED";
    respBody.textContent = String(err);
  } finally {
    btn.disabled = false;
    btn.textContent = "▶ Send Request";
  }
}

// ============================================================================
// ARTIFACTS & TRANSCRIPTS
// ============================================================================
async function loadArtifactsSessions() {
  const sel = document.getElementById("art-session-select");
  const resp = await fetch("/api/conversations");
  if (!resp.ok) return;
  const data = await resp.json();
  const convs = data.conversations || [];
  sel.innerHTML = convs
    .map((c) => `<option value="${esc(c.conversation_id)}">${esc(c.title || c.conversation_id.slice(0, 8))} (${esc(c.provider)})</option>`)
    .join("");
  if (convs.length > 0) {
    await loadSessionArtifacts(convs[0].conversation_id);
  }
}

async function loadSessionArtifacts(cid) {
  const resp = await fetch(`/api/conversations/${encodeURIComponent(cid)}`);
  if (!resp.ok) return;
  const data = await resp.json();

  const list = document.getElementById("artifacts-list");
  const preview = document.getElementById("artifact-preview");
  const arts = data.artifacts || [];
  list.innerHTML =
    arts
      .map((a) => `<div class="tree-row js-art" data-path="${esc(a.path)}"><span>📄 ${esc(a.name)}</span><span class="muted-sm">${a.size_bytes}B</span></div>`)
      .join("") || `<div class="muted-sm">No artifacts saved in this session yet.</div>`;

  list.querySelectorAll(".js-art").forEach((row) => {
    row.addEventListener("click", async () => {
      const p = row.dataset.path;
      if (/\.(svg|png|jpg|jpeg|gif|webp)$/i.test(p)) {
        preview.innerHTML = `<img src="/api/artifacts/media?path=${encodeURIComponent(p)}" style="max-width:100%;border-radius:8px;" />`;
        return;
      }
      const r = await fetch(`/api/artifacts/read?path=${encodeURIComponent(p)}`);
      if (r.ok) {
        const d = await r.json();
        preview.innerHTML = renderRichMarkdown(d.content);
      }
    });
  });

  const subs = (data.subagents || []).map((s) => `<div class="tree-row"><span>Subagent: ${esc(s.role)}</span><span class="tag tag-slate">${esc(s.state)}</span></div>`);
  const tasks = (data.tasks || []).map((t) => `<div class="tree-row"><span>Task: ${esc((t.command || "").slice(0, 44))}</span><span class="tag tag-slate">${esc(t.status)}</span></div>`);
  document.getElementById("runtime-list").innerHTML = [...subs, ...tasks].join("") || `<div class="muted-sm">No active subagents or background tasks.</div>`;
  document.getElementById("transcript-box").textContent = (data.transcript || []).map((s) => JSON.stringify(s)).join("\n") || "(empty transcript)";
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("workspace");
  bindArrowKeyScrolling(() => document.getElementById("ws-tree"));

  document.querySelectorAll("#ws-mode-tabs .seg-btn").forEach((b) => {
    b.addEventListener("click", () => switchWsMode(b.dataset.mode));
  });

  document.getElementById("btn-ws-up").addEventListener("click", () => loadTree(parentDir));
  document.getElementById("btn-ws-go").addEventListener("click", () => loadTree(document.getElementById("ws-path-input").value.trim()));

  document.getElementById("btn-save-file").addEventListener("click", async () => {
    if (!activeFile) return;
    const resp = await fetch("/api/workspace/file", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: activeFile, content: document.getElementById("code-editor").value })
    });
    const msg = document.getElementById("editor-save-msg");
    msg.textContent = resp.ok ? "Saved" : "Save failed";
    msg.style.color = resp.ok ? "#6ee7b7" : "#fca5a5";
  });

  // Live Terminal listeners
  document.getElementById("btn-term-run").addEventListener("click", () => runTerminalCommand());
  document.getElementById("btn-term-kill").addEventListener("click", killActiveTerminal);
  document.getElementById("btn-term-clear").addEventListener("click", () => {
    document.getElementById("term-screen").textContent = "";
  });
  document.querySelectorAll(".js-term-quick").forEach((b) => {
    b.addEventListener("click", () => runTerminalCommand(b.dataset.cmd));
  });
  document.getElementById("term-cmd-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      runTerminalCommand();
    } else if (e.key === "ArrowUp" && termHistory.length) {
      e.preventDefault();
      termHistIdx = Math.min(termHistory.length - 1, termHistIdx + 1);
      e.target.value = termHistory[termHistIdx];
    } else if (e.key === "ArrowDown" && termHistory.length) {
      e.preventDefault();
      termHistIdx = Math.max(-1, termHistIdx - 1);
      e.target.value = termHistIdx >= 0 ? termHistory[termHistIdx] : "";
    }
  });

  // Live HTTP / API Tester listeners (B4)
  document.getElementById("btn-api-send")?.addEventListener("click", runApiTest);
  document.getElementById("api-url")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      runApiTest();
    }
  });
  document.querySelectorAll(".js-api-preset").forEach((b) => {
    b.addEventListener("click", () => {
      document.getElementById("api-method").value = "GET";
      document.getElementById("api-url").value = b.dataset.url || "";
      runApiTest();
    });
  });

  document.getElementById("art-session-select").addEventListener("change", (e) => loadSessionArtifacts(e.target.value));

  await loadTree();

  const params = new URLSearchParams(window.location.search);
  const targetFile = params.get("file");
  const targetMode = params.get("mode");
  if (targetMode && ["editor", "terminal", "api", "artifacts"].includes(targetMode)) {
    switchWsMode(targetMode);
  }
  if (targetFile) {
    await openFile(targetFile);
  }
});
