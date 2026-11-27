/**
 * AiLabs — Native Skill Builder Page Controller (/builder)
 */

let compiledArtifacts = {};
let activeArtifactFile = "";

function switchBuilderMode(mode) {
  document.querySelectorAll("#builder-mode-tabs .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });
  document.querySelectorAll(".builder-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `panel-${mode}`);
  });
}

function renderArtifactTabs() {
  const bar = document.getElementById("sf-file-tabs");
  const pre = document.getElementById("sf-artifact-preview");
  const keys = Object.keys(compiledArtifacts || {});
  if (keys.length === 0) {
    bar.innerHTML = "";
    return;
  }
  if (!activeArtifactFile || !compiledArtifacts[activeArtifactFile]) {
    activeArtifactFile = keys[0];
  }
  bar.innerHTML = keys
    .map((k) => `<button type="button" class="file-tab ${k === activeArtifactFile ? "active" : ""}" data-fname="${esc(k)}">${esc(k)}</button>`)
    .join("");
  pre.textContent = compiledArtifacts[activeArtifactFile] || "";

  bar.querySelectorAll(".file-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeArtifactFile = btn.dataset.fname;
      renderArtifactTabs();
    });
  });
}

function buildCompilePayload(install = true) {
  const presetId = document.getElementById("sf-preset").value;
  const blueprint = document.getElementById("sf-blueprint").value.trim();
  const payload = { install_to_workspace: install };
  if (blueprint) {
    payload.blueprint = blueprint;
  } else if (presetId) {
    payload.preset_id = presetId;
  }
  return payload;
}

async function loadPresetsAndPipelines() {
  try {
    const [pResp, oResp] = await Promise.all([fetch("/api/presets"), fetch("/api/orchestrator/pipelines")]);
    if (pResp.ok) {
      const pd = await pResp.json();
      const sel = document.getElementById("sf-preset");
      sel.innerHTML = (pd.presets || [])
        .map((p) => `<option value="${esc(p.id)}">${esc(p.title || p.name)} (${esc(p.category || "preset")})</option>`)
        .join("");
    }
    if (oResp.ok) {
      const od = await oResp.json();
      const osel = document.getElementById("orch-select");
      const pipes = od.pipelines || [];
      osel.innerHTML =
        pipes.map((p) => `<option value="${esc(p.slug || p.id)}">${esc(p.title || p.slug || p.id)}</option>`).join("") ||
        `<option value="compliance-master-orchestrator">compliance-master-orchestrator (Provision first)</option>`;
    }
  } catch (_) {}
}

async function scanSample(endpoint) {
  const st = document.getElementById("sf-compile-status");
  st.textContent = "Scanning sample application...";
  const resp = await fetch(endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  const data = await resp.json();
  if (!resp.ok) {
    st.textContent = data.error || "Sample scan failed.";
    return;
  }
  document.getElementById("sf-app-path").value = data.path || "";
  document.getElementById("sf-blueprint").value = data.blueprint || data.summary || JSON.stringify(data, null, 2);
  st.textContent = `Scanned ${data.app_name || "sample app"} (${data.files_scanned || 0} files). Click "Compile & Install to AiLabs".`;
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("builder");
  bindArrowKeyScrolling();

  document.querySelectorAll("#builder-mode-tabs .seg-btn").forEach((b) => {
    b.addEventListener("click", () => switchBuilderMode(b.dataset.mode));
  });

  // Mode 1: Quick Skill Creator
  document.getElementById("btn-save-quick").addEventListener("click", async () => {
    const name = document.getElementById("q-name").value.trim();
    const item_type = document.getElementById("q-type").value;
    const scope = document.getElementById("q-scope").value;
    const description = document.getElementById("q-desc").value.trim();
    const content = document.getElementById("q-body").value;
    const st = document.getElementById("quick-status");

    if (!name) {
      st.textContent = "Please enter a slug name.";
      st.style.color = "#fca5a5";
      return;
    }

    const resp = await fetch("/api/customizations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scope, item_type, name, description, content })
    });
    if (resp.ok) {
      st.innerHTML = `Saved <code>${esc(name)}</code>. <a href="/skills?filter=created" style="color:#38bdf8;text-decoration:underline;">View in Skills Showcase →</a>`;
      st.style.color = "#6ee7b7";
      refreshGlobalNavMeta();
    } else {
      const err = await resp.json();
      st.textContent = err.error || "Save failed.";
      st.style.color = "#fca5a5";
    }
  });

  // Mode 2: Embedded SkillForge Compiler
  document.getElementById("btn-sf-sample").addEventListener("click", () => scanSample("/api/fs/load-sample-app"));
  document.getElementById("btn-sf-billing").addEventListener("click", () => scanSample("/api/fs/load-billing-ops-app"));

  document.getElementById("btn-sf-scan").addEventListener("click", async () => {
    const path = document.getElementById("sf-app-path").value.trim();
    const st = document.getElementById("sf-compile-status");
    if (!path) return;
    st.textContent = "Scanning folder...";
    const resp = await fetch("/api/fs/scan-app", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path })
    });
    const data = await resp.json();
    if (resp.ok) {
      document.getElementById("sf-blueprint").value = data.blueprint || data.summary || JSON.stringify(data, null, 2);
      st.textContent = `Scanned folder (${data.files_scanned || 0} files). Ready to compile.`;
    } else {
      st.textContent = data.error || "Scan failed.";
    }
  });

  document.getElementById("btn-sf-compile").addEventListener("click", async () => {
    const st = document.getElementById("sf-compile-status");
    const badge = document.getElementById("sf-gates-badge");
    st.textContent = "Compiling standalone skill bundle...";
    const resp = await fetch("/api/compile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildCompilePayload(true))
    });
    const data = await resp.json();
    if (resp.ok) {
      compiledArtifacts = data.artifacts || {};
      activeArtifactFile = "";
      renderArtifactTabs();
      badge.className = `tag ${data.all_gates_passed ? "tag-emerald" : "tag-red"}`;
      badge.textContent = data.all_gates_passed ? "All Gates Passed" : "Review Gates";
      st.innerHTML = `Compiled &amp; installed <code>${esc(data.spec?.name || "skill")}</code>. <a href="/skills?filter=created" style="color:#38bdf8;text-decoration:underline;">Open in Skills Showcase →</a>`;
      refreshGlobalNavMeta();
    } else {
      st.textContent = data.error || "Compile failed.";
    }
  });

  document.getElementById("btn-sf-verify").addEventListener("click", async () => {
    const st = document.getElementById("sf-compile-status");
    st.textContent = "Running 3x SHA-256 determinism verification...";
    const resp = await fetch("/api/verify-determinism", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildCompilePayload(false))
    });
    const data = await resp.json();
    if (resp.ok) {
      st.innerHTML = data.deterministic
        ? `Deterministic across 3 runs: <code>${esc((data.run_1_sha256 || "").slice(0, 20))}...</code>`
        : "Determinism mismatch detected.";
    }
  });

  document.getElementById("btn-sf-zip").addEventListener("click", async () => {
    const resp = await fetch("/api/bundle.zip", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(buildCompilePayload(false))
    });
    if (!resp.ok) return;
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "skill-bundle.zip";
    a.click();
    URL.revokeObjectURL(url);
  });

  // Mode 3: Orchestrator & Trigger Optimizer
  document.getElementById("btn-orch-provision").addEventListener("click", async () => {
    const out = document.getElementById("orch-output");
    out.textContent = "Provisioning reference compliance suite...";
    const resp = await fetch("/api/orchestrator/provision-reference-suite", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}"
    });
    const data = await resp.json();
    out.textContent = JSON.stringify(data, null, 2);
    await loadPresetsAndPipelines();
    refreshGlobalNavMeta();
  });

  document.getElementById("btn-orch-run").addEventListener("click", async () => {
    const out = document.getElementById("orch-output");
    out.textContent = "Executing orchestrator pipeline...";
    const resp = await fetch("/api/orchestrator/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pipeline_slug: document.getElementById("orch-select").value,
        target_app: document.getElementById("orch-target").value.trim() || "PaymentsCore"
      })
    });
    const data = await resp.json();
    out.textContent = JSON.stringify(data, null, 2);
  });

  document.getElementById("btn-opt-run").addEventListener("click", async () => {
    const out = document.getElementById("opt-output");
    out.textContent = "Optimizing trigger description...";
    const resp = await fetch("/api/skill-creator/optimize-description", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ initial_description: document.getElementById("opt-desc").value })
    });
    const data = await resp.json();
    out.textContent = JSON.stringify(data, null, 2);
  });

  await loadPresetsAndPipelines();
});
