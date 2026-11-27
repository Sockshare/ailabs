/**
 * AiLabs — Workspace Page Controller (/workspace)
 */

let currentDir = "";
let parentDir = "";
let activeFile = "";

function switchWsMode(mode) {
  document.querySelectorAll("#ws-mode-tabs .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });
  document.getElementById("ws-view-editor").style.display = mode === "editor" ? "grid" : "none";
  document.getElementById("ws-view-artifacts").style.display = mode === "artifacts" ? "block" : "none";
  if (mode === "artifacts") loadArtifactsSessions();
}

async function loadTree(pathOverride = "") {
  const q = pathOverride ? `?path=${encodeURIComponent(pathOverride)}` : "";
  const resp = await fetch(`/api/workspace/tree${q}`);
  if (!resp.ok) return;
  const data = await resp.json();
  currentDir = data.current_path;
  parentDir = data.parent_path;
  document.getElementById("ws-path-input").value = currentDir;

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

  document.getElementById("art-session-select").addEventListener("change", (e) => loadSessionArtifacts(e.target.value));

  await loadTree();

  // Deep link support: /workspace?file=/abs/path
  const params = new URLSearchParams(window.location.search);
  const targetFile = params.get("file");
  if (targetFile) {
    await openFile(targetFile);
  }
});
