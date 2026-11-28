/**
 * AiLabs — Local RAG Knowledge Base Controller (/knowledge)
 */

async function loadKb() {
  const resp = await fetch("/api/knowledge");
  if (!resp.ok) return;
  const data = await resp.json();
  document.getElementById("kb-stats-pill").textContent = `${data.docs_count || 0} docs · ${data.chunks_count || 0} chunks`;

  const list = document.getElementById("kb-docs-list");
  const docs = data.docs || [];
  if (docs.length === 0) {
    list.innerHTML = `<div class="muted-sm">No documents indexed yet. Drop files or index a folder on the left.</div>`;
    return;
  }

  list.innerHTML = docs
    .map(
      (d) => `
      <div class="tree-row" style="padding:10px 12px;border:1px solid var(--border);margin-bottom:6px;">
        <div style="min-width:0;flex:1;">
          <div style="font-weight:600;color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(d.name)}</div>
          <div class="muted-sm">${d.chunks_count} chunks &middot; ${d.size_bytes}B &middot; <code>${esc(d.embed_mode)}</code></div>
        </div>
        <button type="button" class="btn btn-danger-ghost btn-xs js-kb-del" data-did="${esc(d.id)}">Remove</button>
      </div>`
    )
    .join("");

  list.querySelectorAll(".js-kb-del").forEach((b) => {
    b.addEventListener("click", async () => {
      await fetch(`/api/knowledge/${encodeURIComponent(b.dataset.did)}`, { method: "DELETE" });
      await loadKb();
    });
  });
}

const KB_BINARY_RE = /\.(pdf|docx|xlsx|zip)$/i;

async function uploadKbFiles(fileList) {
  const st = document.getElementById("kb-add-status");
  const files = Array.from(fileList || []);
  if (!files.length) return;
  st.textContent = `Parsing & indexing ${files.length} file(s)...`;
  st.style.color = "#38bdf8";

  let okCount = 0;
  let lastErr = "";
  for (const f of files) {
    let payload;
    if (KB_BINARY_RE.test(f.name)) {
      const dataUrl = await new Promise((resolve) => {
        const fr = new FileReader();
        fr.onload = () => resolve(String(fr.result || ""));
        fr.readAsDataURL(f);
      });
      payload = { name: f.name, base64: dataUrl };
    } else {
      payload = { name: f.name, content: await f.text() };
    }
    const resp = await fetch("/api/knowledge/add", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const d = await resp.json();
    if (resp.ok) {
      okCount += 1;
    } else {
      lastErr = d.error || `Failed to parse ${f.name}`;
    }
  }
  if (lastErr && okCount === 0) {
    st.textContent = lastErr;
    st.style.color = "#fca5a5";
  } else {
    st.textContent = `Indexed ${okCount}/${files.length} file(s)${lastErr ? ` (warning: ${lastErr})` : ""}.`;
    st.style.color = "#6ee7b7";
  }
  await loadKb();
}

async function runKbSearch() {
  const q = document.getElementById("kb-search-query").value.trim();
  const out = document.getElementById("kb-search-results");
  if (!q) return;
  out.textContent = "Searching...";
  const resp = await fetch("/api/knowledge/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query: q, top_k: 5 })
  });
  const data = await resp.json();
  const rows = data.results || [];
  if (rows.length === 0) {
    out.innerHTML = `<div class="muted-sm">No matching chunks found (mode: <code>${esc(data.mode)}</code>).</div>`;
    return;
  }
  out.innerHTML =
    `<div class="muted-sm" style="margin-bottom:10px;">Retrieval mode: <code>${esc(data.mode)}</code></div>` +
    rows
      .map(
        (r) => `
      <div style="border:1px solid var(--border);border-radius:8px;padding:12px;margin-bottom:10px;background:var(--bg);">
        <div class="row-between" style="margin-bottom:6px;">
          <strong style="font-size:0.84rem;color:var(--text);">${esc(r.doc_name)} (chunk #${r.chunk_index})</strong>
          <span class="tag tag-emerald">Score ${r.score}</span>
        </div>
        <div class="muted-sm" style="white-space:pre-wrap;color:var(--text-secondary);">${esc(r.text)}</div>
      </div>`
      )
      .join("");
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("knowledge");
  bindArrowKeyScrolling();

  const dz = document.getElementById("kb-dropzone");
  const fi = document.getElementById("kb-file-input");
  dz.addEventListener("click", () => fi.click());
  fi.addEventListener("change", async (e) => {
    await uploadKbFiles(e.target.files);
    fi.value = "";
  });
  dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", async (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    await uploadKbFiles(e.dataTransfer?.files);
  });

  document.getElementById("btn-kb-add-note").addEventListener("click", async () => {
    const name = document.getElementById("kb-doc-name").value.trim() || "note.md";
    const content = document.getElementById("kb-doc-content").value.trim();
    const st = document.getElementById("kb-add-status");
    if (!content) {
      st.textContent = "Paste some content first.";
      return;
    }
    st.textContent = "Embedding & indexing...";
    const resp = await fetch("/api/knowledge/add", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, content })
    });
    const d = await resp.json();
    if (resp.ok) {
      document.getElementById("kb-doc-name").value = "";
      document.getElementById("kb-doc-content").value = "";
      st.textContent = `Indexed ${d.document.chunks_count} chunk(s) via ${d.document.embed_mode}.`;
      st.style.color = "#6ee7b7";
      await loadKb();
    } else {
      st.textContent = d.error || "Failed.";
      st.style.color = "#fca5a5";
    }
  });

  document.getElementById("btn-kb-index-folder").addEventListener("click", async () => {
    const folder = document.getElementById("kb-folder-path").value.trim();
    const st = document.getElementById("kb-folder-status");
    if (!folder) return;
    st.textContent = "Indexing folder...";
    st.style.color = "#38bdf8";
    const resp = await fetch("/api/knowledge/add", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder_path: folder, max_files: 25 })
    });
    const d = await resp.json();
    if (resp.ok) {
      st.textContent = `Indexed ${d.indexed_count} file(s).`;
      st.style.color = "#6ee7b7";
      await loadKb();
    } else {
      st.textContent = d.error || "Folder index failed.";
      st.style.color = "#fca5a5";
    }
  });

  document.getElementById("btn-kb-refresh").addEventListener("click", loadKb);
  document.getElementById("btn-kb-search").addEventListener("click", runKbSearch);
  document.getElementById("kb-search-query").addEventListener("keydown", (e) => {
    if (e.key === "Enter") runKbSearch();
  });

  await loadKb();
});
