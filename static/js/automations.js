/**
 * AiLabs — Automations Page Controller (/automations)
 * Tab 1: Chainable Multi-Step Workflow Pipelines (SSE live step streaming)
 * Tab 2: Background Jobs & Scheduled Monitors Dashboard (Run Now / Pause / Logs / Delete)
 */

let allWorkflows = [];
let auditSkillsList = [];
let defaultAuditTarget = "";
let defaultJobCwd = "";
let currentSteps = [];
let activeWfId = "";
let latestWfMarkdown = "";

function switchAutoMode(mode) {
  document.querySelectorAll("#auto-mode-tabs .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.amode === mode);
  });
  document.getElementById("auto-view-workflows").style.display = mode === "workflows" ? "block" : "none";
  document.getElementById("auto-view-jobs").style.display = mode === "jobs" ? "block" : "none";
  if (mode === "jobs") loadJobs();
}

// ============================================================================
// TAB 1: WORKFLOW PIPELINE BUILDER & LIVE SSE RUNNER
// ============================================================================
function renderStepEditors() {
  const host = document.getElementById("wf-steps-editor");
  if (!currentSteps.length) {
    host.innerHTML = `<div class="muted-sm">No steps yet. Click + Add Step.</div>`;
    return;
  }

  const skillOpts = auditSkillsList
    .map((s) => `<option value="${esc(s.slug)}">${esc(s.slug)}</option>`)
    .join("");

  host.innerHTML = currentSteps
    .map((st, idx) => {
      const t = st.type || "security_audit";
      let bodyHtml = "";
      if (t === "security_audit") {
        bodyHtml = `
          <div class="grid-2" style="gap:8px;margin-top:8px;">
            <select class="select js-st-skill" data-idx="${idx}">${skillOpts}</select>
            <input type="text" class="input js-st-target" data-idx="${idx}" value="${esc(st.target_path || defaultAuditTarget)}" placeholder="/path/to/target" />
          </div>`;
      } else if (t === "shell_command") {
        bodyHtml = `
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:8px;">
            <input type="text" class="input js-st-cmd" data-idx="${idx}" style="font-family:var(--font-mono);font-size:0.8rem;" value="${esc(st.command || "")}" placeholder="e.g. ./run.sh --test" />
            <input type="text" class="input js-st-cwd" data-idx="${idx}" value="${esc(st.cwd || defaultJobCwd)}" placeholder="Working directory" />
          </div>`;
      } else if (t === "guardrails_suite") {
        const pr = st.preset || "full";
        bodyHtml = `
          <div class="grid-2" style="gap:8px;margin-top:8px;">
            <select class="select js-st-gl-preset" data-idx="${idx}">
              <option value="full" ${pr === "full" ? "selected" : ""}>Full Blue Hardening (60 Red + 12 Benign)</option>
              <option value="basic" ${pr === "basic" ? "selected" : ""}>Basic Config (Expose Circumvention Gaps)</option>
            </select>
            <input type="text" class="input js-st-gl-cat" data-idx="${idx}" value="${esc(st.category || "ALL")}" placeholder="Category or ALL" />
          </div>`;
      } else if (t === "knowledge_search") {
        bodyHtml = `
          <div style="margin-top:8px;">
            <input type="text" class="input js-st-query" data-idx="${idx}" value="${esc(st.query || "")}" placeholder="RAG search query (supports {{prev_output}})" />
          </div>`;
      } else {
        bodyHtml = `
          <div style="display:flex;flex-direction:column;gap:6px;margin-top:8px;">
            <div class="row" style="gap:6px;">
              <select class="select select-inline js-st-prov" data-idx="${idx}">
                <option value="ollama" ${st.provider === "ollama" ? "selected" : ""}>Ollama (Local)</option>
                <option value="google" ${st.provider === "google" ? "selected" : ""}>Google Gemini</option>
                <option value="claude" ${st.provider === "claude" ? "selected" : ""}>Claude API</option>
                <option value="openai" ${st.provider === "openai" ? "selected" : ""}>OpenAI API</option>
              </select>
              <input type="text" class="input js-st-model" data-idx="${idx}" value="${esc(st.model || "flash")}" placeholder="model or tier (pro / flash)" />
            </div>
            <textarea class="textarea js-st-prompt" data-idx="${idx}" rows="3" placeholder="Prompt template (use {{prev_output}} or {{all_outputs}})">${esc(st.prompt || "")}</textarea>
          </div>`;
      }

      return `
        <div class="step-card" style="margin:0;padding:12px;">
          <div class="row-between" style="gap:8px;flex-wrap:wrap;">
            <div class="row" style="flex:1;gap:6px;">
              <span class="tag tag-slate">#${idx + 1}</span>
              <input type="text" class="input js-st-name" data-idx="${idx}" style="padding:5px 8px;font-size:0.82rem;" value="${esc(st.name || `Step ${idx + 1}`)}" />
            </div>
            <div class="row" style="gap:6px;">
              <select class="select select-inline js-st-type" data-idx="${idx}" style="padding:4px 8px;font-size:0.78rem;">
                <option value="security_audit" ${t === "security_audit" ? "selected" : ""}>Security Audit</option>
                <option value="guardrails_suite" ${t === "guardrails_suite" ? "selected" : ""}>Red &amp; Blue Guardrails (60+12)</option>
                <option value="shell_command" ${t === "shell_command" ? "selected" : ""}>Shell Command</option>
                <option value="knowledge_search" ${t === "knowledge_search" ? "selected" : ""}>RAG Search</option>
                <option value="llm_step" ${t === "llm_step" ? "selected" : ""}>LLM Step</option>
              </select>
              <button type="button" class="btn btn-danger-ghost btn-xs js-st-rm" data-idx="${idx}">✕</button>
            </div>
          </div>
          ${bodyHtml}
          <label class="muted-sm" style="display:inline-flex;align-items:center;gap:6px;margin-top:8px;cursor:pointer;">
            <input type="checkbox" class="js-st-stop" data-idx="${idx}" ${st.stop_on_fail ? "checked" : ""} />
            Stop pipeline if this step fails
          </label>
        </div>`;
    })
    .join("");

  // Set selected security audit skill values
  host.querySelectorAll(".js-st-skill").forEach((sel) => {
    const i = parseInt(sel.dataset.idx, 10);
    if (currentSteps[i]?.skill_slug) sel.value = currentSteps[i].skill_slug;
    sel.addEventListener("change", () => { currentSteps[i].skill_slug = sel.value; });
  });
  host.querySelectorAll(".js-st-gl-preset").forEach((sel) => {
    sel.addEventListener("change", () => { currentSteps[parseInt(sel.dataset.idx, 10)].preset = sel.value; });
  });
  host.querySelectorAll(".js-st-gl-cat").forEach((el) => {
    el.addEventListener("input", () => { currentSteps[parseInt(el.dataset.idx, 10)].category = el.value; });
  });
  host.querySelectorAll(".js-st-name").forEach((el) => {
    el.addEventListener("input", () => { currentSteps[parseInt(el.dataset.idx, 10)].name = el.value; });
  });
  host.querySelectorAll(".js-st-type").forEach((el) => {
    el.addEventListener("change", () => {
      const i = parseInt(el.dataset.idx, 10);
      currentSteps[i] = {
        name: currentSteps[i].name,
        type: el.value,
        skill_slug: "owasp-top10-code-auditor",
        target_path: defaultAuditTarget,
        preset: "full",
        category: "ALL",
        include_benign: true,
        command: "./run.sh --test",
        cwd: defaultJobCwd,
        provider: "ollama",
        model: "flash",
        prompt: "Analyze and summarize:\n\n{{prev_output}}",
        stop_on_fail: false
      };
      renderStepEditors();
    });
  });
  host.querySelectorAll(".js-st-target").forEach((el) => {
    el.addEventListener("input", () => { currentSteps[parseInt(el.dataset.idx, 10)].target_path = el.value; });
  });
  host.querySelectorAll(".js-st-cmd").forEach((el) => {
    el.addEventListener("input", () => { currentSteps[parseInt(el.dataset.idx, 10)].command = el.value; });
  });
  host.querySelectorAll(".js-st-cwd").forEach((el) => {
    el.addEventListener("input", () => { currentSteps[parseInt(el.dataset.idx, 10)].cwd = el.value; });
  });
  host.querySelectorAll(".js-st-query").forEach((el) => {
    el.addEventListener("input", () => { currentSteps[parseInt(el.dataset.idx, 10)].query = el.value; });
  });
  host.querySelectorAll(".js-st-prov").forEach((el) => {
    el.addEventListener("change", () => { currentSteps[parseInt(el.dataset.idx, 10)].provider = el.value; });
  });
  host.querySelectorAll(".js-st-model").forEach((el) => {
    el.addEventListener("input", () => { currentSteps[parseInt(el.dataset.idx, 10)].model = el.value; });
  });
  host.querySelectorAll(".js-st-prompt").forEach((el) => {
    el.addEventListener("input", () => { currentSteps[parseInt(el.dataset.idx, 10)].prompt = el.value; });
  });
  host.querySelectorAll(".js-st-stop").forEach((el) => {
    el.addEventListener("change", () => { currentSteps[parseInt(el.dataset.idx, 10)].stop_on_fail = el.checked; });
  });
  host.querySelectorAll(".js-st-rm").forEach((el) => {
    el.addEventListener("click", () => {
      currentSteps.splice(parseInt(el.dataset.idx, 10), 1);
      renderStepEditors();
    });
  });
}

function loadWorkflowIntoEditor(wf) {
  if (!wf) return;
  activeWfId = wf.id || "";
  document.getElementById("wf-name").value = wf.name || "";
  document.getElementById("wf-desc").value = wf.description || "";
  currentSteps = JSON.parse(JSON.stringify(wf.steps || []));
  document.getElementById("btn-wf-delete").style.display = wf.builtin ? "none" : "inline-flex";
  renderStepEditors();
}

function renderWfHistory(runs) {
  const box = document.getElementById("wf-history-box");
  if (!runs || !runs.length) {
    box.innerHTML = `<div class="muted-sm">No pipeline runs recorded yet.</div>`;
    return;
  }
  box.innerHTML = `
    <table class="data-table" style="margin:6px 0 0;">
      <thead><tr><th>Time</th><th>Pipeline</th><th>Status</th><th>Steps</th><th>Elapsed</th></tr></thead>
      <tbody>
        ${runs
          .map(
            (r) => `
          <tr>
            <td style="font-family:var(--font-mono);font-size:0.75rem;">${esc(r.timestamp)}</td>
            <td><strong>${esc(r.name)}</strong></td>
            <td><span class="tag ${r.status === "PASS" ? "tag-emerald" : "tag-red"}">${esc(r.status)}</span></td>
            <td>${r.steps_completed}/${r.total_steps}</td>
            <td style="font-family:var(--font-mono);font-size:0.76rem;">${r.elapsed_ms} ms</td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>`;
}

async function runWorkflowLive() {
  const btn = document.getElementById("btn-wf-run");
  const st = document.getElementById("wf-run-status");
  const liveBox = document.getElementById("wf-live-steps");
  const dlBtn = document.getElementById("btn-wf-dl-md");

  if (!currentSteps.length) {
    st.textContent = "Add at least one step first.";
    return;
  }

  btn.disabled = true;
  btn.textContent = "Running...";
  dlBtn.style.display = "none";
  latestWfMarkdown = "";
  liveBox.innerHTML = "";
  st.textContent = "Executing multi-step pipeline...";
  st.style.color = "#38bdf8";

  const payload = {
    id: activeWfId || "ad-hoc",
    name: document.getElementById("wf-name").value.trim() || "Custom Pipeline",
    steps: currentSteps
  };

  try {
    const resp = await fetch("/api/workflows/run-stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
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
        if (ev.type === "step_start") {
          const card = document.createElement("div");
          card.id = `wf-live-step-${ev.index}`;
          card.className = "step-card running";
          card.innerHTML = `
            <div class="row-between">
              <strong>Step ${ev.index + 1}: ${esc(ev.name)}</strong>
              <span class="tag tag-cyan">Running...</span>
            </div>
            <div class="muted-sm" style="margin-top:4px;">Type: <code>${esc(ev.step_type)}</code></div>`;
          liveBox.appendChild(card);
        } else if (ev.type === "step_done") {
          const card = document.getElementById(`wf-live-step-${ev.index}`);
          if (card) {
            card.className = `step-card ${ev.ok ? "pass" : "fail"}`;
            card.innerHTML = `
              <div class="row-between" style="margin-bottom:6px;">
                <strong>Step ${ev.index + 1}: ${esc(ev.name)}</strong>
                <span class="tag ${ev.ok ? "tag-emerald" : "tag-red"}">${esc(ev.status)} · ${ev.elapsed_ms} ms</span>
              </div>
              <div class="muted-sm" style="margin-bottom:8px;">${esc(ev.summary)}</div>
              <details>
                <summary class="muted-sm" style="cursor:pointer;">View full step output</summary>
                <div style="margin-top:8px;">${renderRichMarkdown(ev.output || "")}</div>
              </details>`;
          }
        } else if (ev.type === "done") {
          latestWfMarkdown = ev.markdown || "";
          const ok = ev.run?.status === "PASS";
          st.textContent = `Pipeline finished: ${ev.run?.status} (${ev.run?.steps_completed}/${ev.run?.total_steps} steps in ${ev.run?.elapsed_ms} ms).`;
          st.style.color = ok ? "#6ee7b7" : "#fca5a5";
          if (latestWfMarkdown) dlBtn.style.display = "inline-flex";
          if (ev.history) renderWfHistory(ev.history);
        } else if (ev.type === "error") {
          st.textContent = `Error: ${ev.error}`;
          st.style.color = "#fca5a5";
        }
      }
    }
  } catch (err) {
    st.textContent = `Pipeline error: ${err}`;
    st.style.color = "#fca5a5";
  } finally {
    btn.disabled = false;
    btn.textContent = "▶ Run Pipeline Live";
  }
}

async function loadWorkflows() {
  const [wfResp, skResp] = await Promise.all([fetch("/api/workflows"), fetch("/api/audits/skills")]);
  if (skResp.ok) {
    const sd = await skResp.json();
    auditSkillsList = sd.skills || [];
    defaultAuditTarget = sd.default_target || "";
    const jSk = document.getElementById("job-skill");
    if (jSk) {
      jSk.innerHTML = auditSkillsList.map((s) => `<option value="${esc(s.slug)}">${esc(s.slug)}</option>`).join("");
    }
    const jt = document.getElementById("job-target");
    if (jt && !jt.value) jt.value = defaultAuditTarget;
  }
  if (wfResp.ok) {
    const wd = await wfResp.json();
    allWorkflows = wd.workflows || [];
    const sel = document.getElementById("wf-select");
    sel.innerHTML = allWorkflows.map((w) => `<option value="${esc(w.id)}">${esc(w.name)}</option>`).join("");
    const jWf = document.getElementById("job-wf-id");
    if (jWf) {
      jWf.innerHTML = allWorkflows.map((w) => `<option value="${esc(w.id)}">${esc(w.name)}</option>`).join("");
    }
    if (allWorkflows.length) {
      const targetWf = allWorkflows.find((w) => w.id === activeWfId) || allWorkflows[0];
      sel.value = targetWf.id;
      loadWorkflowIntoEditor(targetWf);
    }
    renderWfHistory(wd.history || []);
  }
}

// ============================================================================
// TAB 2: SCHEDULED JOBS & BACKGROUND MONITORS (#8)
// ============================================================================
function syncJobTypeFields() {
  const t = document.getElementById("job-type").value;
  document.getElementById("job-cfg-audit").style.display = t === "security_audit" ? "block" : "none";
  document.getElementById("job-cfg-guardrails").style.display = t === "guardrails_suite" ? "block" : "none";
  document.getElementById("job-cfg-shell").style.display = t === "shell_command" ? "block" : "none";
  document.getElementById("job-cfg-workflow").style.display = t === "workflow" ? "block" : "none";
}

function renderJobsList(jobs) {
  const box = document.getElementById("jobs-list-box");
  if (!jobs || !jobs.length) {
    box.innerHTML = `<div class="muted-sm">No background monitors configured yet. Create one on the left.</div>`;
    return;
  }
  box.innerHTML = jobs
    .map((j) => {
      const statusCls = j.disabled ? "tag-slate" : j.last_status === "PASS" ? "tag-emerald" : j.last_status === "FAIL" ? "tag-red" : "tag-cyan";
      const statusLbl = j.disabled ? "PAUSED" : j.last_status || "READY";
      const ivLbl = j.interval_seconds > 0 ? `Every ${j.interval_seconds}s` : "Manual";
      return `
        <div class="step-card ${j.disabled ? "" : j.last_status === "PASS" ? "pass" : j.last_status === "FAIL" ? "fail" : ""}" style="padding:12px 14px;">
          <div class="row-between" style="gap:8px;flex-wrap:wrap;margin-bottom:6px;">
            <div>
              <strong style="color:var(--text);">${esc(j.id)}</strong>
              <span class="tag ${statusCls}" style="margin-left:6px;">${esc(statusLbl)}</span>
              <span class="tag tag-slate" style="margin-left:4px;">${esc(ivLbl)}</span>
            </div>
            <div class="row" style="gap:6px;">
              <button type="button" class="btn btn-primary btn-xs js-job-run" data-jid="${esc(j.id)}">▶ Run Now</button>
              <button type="button" class="btn btn-secondary btn-xs js-job-toggle" data-jid="${esc(j.id)}" data-dis="${j.disabled ? "0" : "1"}">${j.disabled ? "Resume" : "Pause"}</button>
              <button type="button" class="btn btn-ghost btn-xs js-job-logs" data-jid="${esc(j.id)}">Logs</button>
              <button type="button" class="btn btn-danger-ghost btn-xs js-job-del" data-jid="${esc(j.id)}">Delete</button>
            </div>
          </div>
          <div class="muted-sm">${esc(j.description || j.job_type)}</div>
          ${j.last_summary ? `<div class="muted-sm" style="margin-top:4px;font-family:var(--font-mono);color:var(--text-secondary);">Last (${esc(j.last_run_at || "")}): ${esc(j.last_summary)}</div>` : ""}
        </div>`;
    })
    .join("");

  box.querySelectorAll(".js-job-run").forEach((b) => {
    b.addEventListener("click", async () => {
      b.disabled = true;
      b.textContent = "Running...";
      const resp = await fetch(`/api/jobs/${encodeURIComponent(b.dataset.jid)}/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}"
      });
      const data = await resp.json();
      if (data.jobs) renderJobsList(data.jobs);
      await inspectJobLogs(b.dataset.jid);
    });
  });

  box.querySelectorAll(".js-job-toggle").forEach((b) => {
    b.addEventListener("click", async () => {
      const resp = await fetch(`/api/jobs/${encodeURIComponent(b.dataset.jid)}/toggle`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ disabled: b.dataset.dis === "1" })
      });
      const data = await resp.json();
      if (data.jobs) renderJobsList(data.jobs);
    });
  });

  box.querySelectorAll(".js-job-logs").forEach((b) => {
    b.addEventListener("click", () => inspectJobLogs(b.dataset.jid));
  });

  box.querySelectorAll(".js-job-del").forEach((b) => {
    b.addEventListener("click", async () => {
      if (!window.confirm(`Delete monitor "${b.dataset.jid}"?`)) return;
      const resp = await fetch(`/api/jobs/${encodeURIComponent(b.dataset.jid)}`, { method: "DELETE" });
      const data = await resp.json();
      if (data.jobs) renderJobsList(data.jobs);
    });
  });
}

async function inspectJobLogs(jid) {
  document.getElementById("job-logs-title").textContent = `Logs — ${jid}`;
  const resp = await fetch(`/api/jobs/${encodeURIComponent(jid)}/logs`);
  if (!resp.ok) return;
  const data = await resp.json();
  const runs = data.runs || [];
  document.getElementById("job-runs-summary").innerHTML = runs.length
    ? `Recorded runs: <strong>${runs.length}</strong> · Latest: <span class="tag ${runs[0].status === "PASS" ? "tag-emerald" : "tag-red"}">${esc(runs[0].status)}</span> (${esc(runs[0].timestamp)})`
    : "No executions recorded for this monitor yet.";
  document.getElementById("job-logs-pre").textContent = data.log_text || "(empty log)";
}

async function loadJobs() {
  const resp = await fetch("/api/jobs");
  if (!resp.ok) return;
  const data = await resp.json();
  defaultJobCwd = data.default_cwd || "";
  const jc = document.getElementById("job-cwd");
  if (jc && !jc.value) jc.value = defaultJobCwd;
  renderJobsList(data.jobs || []);
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("automations");
  bindArrowKeyScrolling();

  document.querySelectorAll("#auto-mode-tabs .seg-btn").forEach((b) => {
    b.addEventListener("click", () => switchAutoMode(b.dataset.amode));
  });

  document.getElementById("wf-select").addEventListener("change", (e) => {
    const wf = allWorkflows.find((w) => w.id === e.target.value);
    if (wf) loadWorkflowIntoEditor(wf);
  });
  document.getElementById("btn-wf-new").addEventListener("click", () => {
    activeWfId = "";
    document.getElementById("wf-name").value = "Custom Security & Test Chain";
    document.getElementById("wf-desc").value = "";
    document.getElementById("btn-wf-delete").style.display = "none";
    currentSteps = [
      { name: "Secrets Audit", type: "security_audit", skill_slug: "secrets-and-credential-scanner", target_path: defaultAuditTarget, stop_on_fail: false }
    ];
    renderStepEditors();
  });
  document.getElementById("btn-wf-add-step").addEventListener("click", () => {
    currentSteps.push({
      name: `Step ${currentSteps.length + 1}`,
      type: "shell_command",
      command: "python3 --version",
      cwd: defaultJobCwd,
      stop_on_fail: false
    });
    renderStepEditors();
  });
  document.getElementById("btn-wf-run").addEventListener("click", runWorkflowLive);
  document.getElementById("btn-wf-save").addEventListener("click", async () => {
    const msg = document.getElementById("wf-save-msg");
    const resp = await fetch("/api/workflows", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id: activeWfId || undefined,
        name: document.getElementById("wf-name").value.trim() || "Custom Pipeline",
        description: document.getElementById("wf-desc").value.trim(),
        steps: currentSteps
      })
    });
    const data = await resp.json();
    if (resp.ok && data.ok) {
      activeWfId = data.workflow.id;
      msg.textContent = `Saved (${activeWfId}).`;
      msg.style.color = "#6ee7b7";
      await loadWorkflows();
    } else {
      msg.textContent = data.error || "Save failed.";
      msg.style.color = "#fca5a5";
    }
  });
  document.getElementById("btn-wf-delete").addEventListener("click", async () => {
    if (!activeWfId || !window.confirm(`Delete workflow "${activeWfId}"?`)) return;
    await fetch(`/api/workflows/${encodeURIComponent(activeWfId)}`, { method: "DELETE" });
    activeWfId = "";
    await loadWorkflows();
  });
  document.getElementById("btn-wf-dl-md").addEventListener("click", () => {
    if (!latestWfMarkdown) return;
    const blob = new Blob([latestWfMarkdown], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${activeWfId || "workflow"}-report.md`;
    a.click();
    URL.revokeObjectURL(url);
  });

  // Jobs tab bindings
  document.getElementById("job-type").addEventListener("change", syncJobTypeFields);
  document.getElementById("btn-jobs-refresh").addEventListener("click", loadJobs);
  document.getElementById("btn-job-create").addEventListener("click", async () => {
    const msg = document.getElementById("job-create-msg");
    const jid = document.getElementById("job-id").value.trim() || `monitor-${Date.now().toString().slice(-4)}`;
    const resp = await fetch("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id: jid,
        description: document.getElementById("job-desc").value.trim(),
        job_type: document.getElementById("job-type").value,
        interval_seconds: parseInt(document.getElementById("job-interval").value, 10) || 0,
        skill_slug: document.getElementById("job-skill").value,
        target_path: document.getElementById("job-target").value.trim(),
        shell_cmd: document.getElementById("job-shell-cmd").value.trim(),
        cwd: document.getElementById("job-cwd").value.trim(),
        workflow_id: document.getElementById("job-wf-id").value,
        guardrails_preset: document.getElementById("job-gl-preset")?.value || "full"
      })
    });
    const data = await resp.json();
    if (resp.ok && data.ok) {
      msg.textContent = `Monitor "${data.sidecar_id}" saved.`;
      msg.style.color = "#6ee7b7";
      document.getElementById("job-id").value = "";
      renderJobsList(data.jobs || []);
    } else {
      msg.textContent = data.error || "Failed to save monitor.";
      msg.style.color = "#fca5a5";
    }
  });

  await Promise.all([loadWorkflows(), loadJobs()]);
  syncJobTypeFields();

  const params = new URLSearchParams(window.location.search);
  if (params.get("tab") === "jobs") switchAutoMode("jobs");
});
