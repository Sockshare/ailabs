/**
 * AiLabs — One-Click Deterministic Security Audit Runner & Closed-Loop AI Remediation (/audits)
 */

let latestAuditData = null;
let activeSevFilter = "ALL";
let modelHouse = null;
let activeFinding = null;
let latestPatchData = null;
let lastBackupId = "";

function sevTagClass(sev) {
  const s = String(sev || "").toUpperCase();
  if (s === "CRITICAL") return "tag-red";
  if (s === "HIGH") return "tag-indigo";
  if (s === "MEDIUM") return "tag-cyan";
  return "tag-slate";
}

function renderColorizedDiff(diffText) {
  if (!diffText) return `<span class="muted-sm">(No line changes produced — try a larger model or edit manually in Workspace)</span>`;
  return diffText
    .split("\n")
    .map((ln) => {
      const safe = esc(ln);
      if (ln.startsWith("+++") || ln.startsWith("---") || ln.startsWith("@@")) {
        return `<span class="diff-hdr">${safe}</span>`;
      }
      if (ln.startsWith("+")) return `<span class="diff-add">${safe}</span>`;
      if (ln.startsWith("-")) return `<span class="diff-del">${safe}</span>`;
      return `<span>${safe}</span>`;
    })
    .join("\n");
}

function populateRemedModels(prov) {
  const sel = document.getElementById("remed-model");
  if (!sel) return;
  if (prov === "ollama" && modelHouse?.ollama?.models?.length) {
    sel.innerHTML = modelHouse.ollama.models.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
  } else {
    sel.innerHTML = `<option value="pro">pro</option><option value="flash">flash</option>`;
  }
}

function openRemediationDrawer(finding) {
  activeFinding = finding;
  latestPatchData = null;
  lastBackupId = "";

  document.getElementById("remed-title").textContent = `Fix ${finding.rule_id || "Finding"}`;
  document.getElementById("remed-meta").textContent = `${finding.file}:${finding.line}`;
  document.getElementById("remed-finding-box").innerHTML = `
    <div class="row" style="margin-bottom:6px;">
      <span class="tag ${sevTagClass(finding.severity)}">${esc(finding.severity)}</span>
      <strong>${esc(finding.title)}</strong>
    </div>
    ${finding.snippet ? `<pre class="code-block" style="margin:6px 0;">${esc(finding.snippet)}</pre>` : ""}
    <div class="muted-sm"><strong>Guidance:</strong> ${esc(finding.remediation)}</div>`;

  document.getElementById("remed-status").textContent = "Choose a model above and click Generate AI Patch.";
  document.getElementById("remed-status").style.color = "var(--muted)";
  document.getElementById("remed-patch-area").style.display = "none";
  document.getElementById("btn-remed-undo").style.display = "none";
  document.getElementById("btn-remed-verify").style.display = "none";
  document.getElementById("remed-verify-banner").style.display = "none";
  document.getElementById("remed-drawer-backdrop").classList.add("open");
}

function closeRemediationDrawer() {
  document.getElementById("remed-drawer-backdrop").classList.remove("open");
}

async function generateAiPatch() {
  if (!activeFinding) return;
  const btn = document.getElementById("btn-remed-generate");
  const st = document.getElementById("remed-status");
  btn.disabled = true;
  btn.textContent = "Generating patch...";
  st.textContent = "Analyzing vulnerable window and drafting minimal security patch...";
  st.style.color = "#38bdf8";

  try {
    const resp = await fetch("/api/audits/remediate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        abs_path: activeFinding.abs_path || activeFinding.file,
        file: activeFinding.file,
        line: activeFinding.line,
        rule_id: activeFinding.rule_id,
        title: activeFinding.title,
        severity: activeFinding.severity,
        snippet: activeFinding.snippet,
        remediation: activeFinding.remediation,
        provider: document.getElementById("remed-provider").value,
        model: document.getElementById("remed-model").value
      })
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      st.textContent = data.error || "Patch generation failed.";
      st.style.color = "#fca5a5";
      return;
    }

    latestPatchData = data;
    document.getElementById("remed-patch-area").style.display = "flex";
    document.getElementById("remed-explanation").innerHTML = `<strong>Fix Explanation (${esc(data.provider)} / ${esc(data.model)}):</strong> ${esc(data.explanation)}`;
    document.getElementById("remed-diff-box").innerHTML = renderColorizedDiff(data.diff);
    document.getElementById("btn-remed-apply").disabled = !data.has_changes;
    st.textContent = data.has_changes
      ? `Patch ready (+${data.lines_added} / -${data.lines_removed} lines, strategy: ${data.match_strategy}). Review diff before applying.`
      : "Model returned no file changes. Try another model or open in Workspace.";
    st.style.color = data.has_changes ? "#6ee7b7" : "#fcd34d";
  } catch (err) {
    st.textContent = `Error: ${err}`;
    st.style.color = "#fca5a5";
  } finally {
    btn.disabled = false;
    btn.textContent = "✨ Generate AI Patch";
  }
}

async function applyAiPatch() {
  if (!latestPatchData || !latestPatchData.has_changes) return;
  const st = document.getElementById("remed-status");
  const resp = await fetch("/api/audits/apply-patch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      file_path: latestPatchData.file_path,
      patched_content: latestPatchData.patched_content
    })
  });
  const data = await resp.json();
  if (resp.ok && data.applied) {
    lastBackupId = data.backup_id;
    st.textContent = `Patch applied to ${data.file_path} (backup snapshot: ${data.backup_id}). Click Re-Scan & Verify Fix.`;
    st.style.color = "#6ee7b7";
    document.getElementById("btn-remed-undo").style.display = "inline-flex";
    document.getElementById("btn-remed-verify").style.display = "inline-flex";
  } else {
    st.textContent = data.error || "Failed to apply patch.";
    st.style.color = "#fca5a5";
  }
}

async function undoAiPatch() {
  if (!lastBackupId) return;
  const st = document.getElementById("remed-status");
  const resp = await fetch("/api/audits/undo-patch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ backup_id: lastBackupId })
  });
  const data = await resp.json();
  if (resp.ok && data.restored) {
    st.textContent = `Original file restored cleanly from backup ${lastBackupId}.`;
    st.style.color = "#fcd34d";
    document.getElementById("remed-verify-banner").style.display = "none";
    document.getElementById("btn-remed-undo").style.display = "none";
  } else {
    st.textContent = data.error || "Undo failed.";
    st.style.color = "#fca5a5";
  }
}

async function verifyFixByRescan() {
  if (!activeFinding || !latestAuditData) return;
  const btn = document.getElementById("btn-remed-verify");
  const banner = document.getElementById("remed-verify-banner");
  btn.disabled = true;
  btn.textContent = "Re-scanning...";

  try {
    const resp = await fetch("/api/audits/verify-fix", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        skill_slug: activeFinding.skill_slug || latestAuditData.report.skill,
        target_path: document.getElementById("audit-target-path").value.trim(),
        rule_id: activeFinding.rule_id,
        rel_file: activeFinding.file,
        orig_line: activeFinding.line
      })
    });
    const data = await resp.json();
    banner.style.display = "block";
    if (data.resolved) {
      banner.style.background = "rgba(16, 185, 129, 0.14)";
      banner.style.border = "1px solid rgba(16, 185, 129, 0.5)";
      banner.style.color = "#6ee7b7";
      banner.textContent = `✓ VERIFIED RESOLVED — Deterministic re-scan confirmed ${activeFinding.rule_id} at ${activeFinding.file}:${activeFinding.line} is eliminated!`;
    } else {
      banner.style.background = "rgba(245, 158, 11, 0.14)";
      banner.style.border = "1px solid rgba(245, 158, 11, 0.5)";
      banner.style.color = "#fcd34d";
      banner.textContent = `Still detected (${data.remaining_matching} matching finding near line ${activeFinding.line}). You can undo or refine the patch.`;
    }
    if (data.audit_result) {
      applyAuditResultToView(data.audit_result);
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "✓ Re-Scan & Verify Fix";
  }
}

function renderFindingsTable() {
  const tbody = document.getElementById("audit-findings-tbody");
  if (!latestAuditData || !latestAuditData.report) return;
  const findings = (latestAuditData.report.findings || []).filter((f) => {
    if (activeSevFilter === "ALL") return true;
    return String(f.severity || "").toUpperCase() === activeSevFilter;
  });

  if (findings.length === 0) {
    tbody.innerHTML = `<tr><td colspan="6" class="muted-sm" style="text-align:center;padding:24px;">No findings matched this filter.</td></tr>`;
    return;
  }

  tbody.innerHTML = findings
    .map(
      (f, idx) => `
      <tr>
        <td><span class="tag ${sevTagClass(f.severity)}">${esc(f.severity)}</span></td>
        <td><code>${esc(f.rule_id)}</code></td>
        <td>
          <a href="/workspace?file=${encodeURIComponent(f.abs_path || f.file || "")}" style="color:var(--cyan);text-decoration:underline;font-family:var(--font-mono);font-size:0.78rem;">
            ${esc(f.file)}:${esc(f.line)}
          </a>
        </td>
        <td>
          <strong style="color:var(--text);">${esc(f.title)}</strong>
          ${f.snippet ? `<div class="muted-sm" style="font-family:var(--font-mono);margin-top:4px;">${esc(f.snippet)}</div>` : ""}
        </td>
        <td>${esc(f.remediation)}</td>
        <td>
          <button type="button" class="btn btn-secondary btn-xs js-fix-ai" data-idx="${idx}" style="white-space:nowrap;">✨ Fix with AI</button>
        </td>
      </tr>`
    )
    .join("");

  tbody.querySelectorAll(".js-fix-ai").forEach((b) => {
    b.addEventListener("click", () => {
      const f = findings[parseInt(b.dataset.idx, 10)];
      if (f) openRemediationDrawer(f);
    });
  });
}

function renderHistory(hist) {
  const box = document.getElementById("audit-history-list");
  if (!hist || hist.length === 0) {
    box.innerHTML = `<div class="muted-sm">No runs recorded yet. Select a skill above and click Run Deterministic Audit.</div>`;
    return;
  }
  box.innerHTML = `
    <table class="data-table" style="margin:8px 0 0;">
      <thead><tr><th>Time (UTC)</th><th>Skill</th><th>Target</th><th>Findings</th><th>SHA-256</th></tr></thead>
      <tbody>
        ${hist
          .map(
            (h) => `
          <tr>
            <td style="font-family:var(--font-mono);font-size:0.76rem;">${esc(h.timestamp)}</td>
            <td><code>${esc(h.skill)}</code></td>
            <td style="font-family:var(--font-mono);font-size:0.76rem;">${esc(h.target)}</td>
            <td><strong>${h.findings_count ?? 0}</strong> (${h.files_scanned ?? 0} files)</td>
            <td><span class="tag ${h.determinism_verified ? "tag-emerald" : "tag-slate"}">${esc((h.determinism_sha256 || "").slice(0, 12))}</span></td>
          </tr>`
          )
          .join("")}
      </tbody>
    </table>`;
}

function downloadBlob(content, filename, mime) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

let auditRunMode = "single";

function setAuditRunMode(mode) {
  auditRunMode = mode;
  document.querySelectorAll("#audit-run-mode .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.rmode === mode);
  });
  document.getElementById("audit-skill-select").style.display = mode === "single" ? "inline-flex" : "none";
  document.getElementById("audit-domain-select").style.display = mode === "batch" ? "inline-flex" : "none";
  document.getElementById("btn-run-audit").textContent =
    mode === "batch" ? "Run Parallel Batch Suite" : "Run Deterministic Audit";
}

function applyAuditResultToView(data) {
  latestAuditData = data;
  const rep = data.report || {};
  const sev = rep.severity_summary || {};
  document.getElementById("audit-results-area").style.display = "block";
  document.getElementById("audit-export-actions").style.display = "flex";

  document.getElementById("sev-crit").textContent = String(sev.CRITICAL || 0);
  document.getElementById("sev-high").textContent = String(sev.HIGH || 0);
  document.getElementById("sev-med").textContent = String(sev.MEDIUM || 0);
  document.getElementById("sev-low").textContent = String((sev.LOW || 0) + (sev.INFO || 0));
  if (typeof rep.posture_score === "number") {
    document.getElementById("sev-sha").textContent = `${rep.posture_score}/100`;
    document.getElementById("sev-sha-lbl").textContent = `Posture · ${rep.skills_executed || 0} skills · SHA ${(rep.determinism_sha256 || "").slice(0, 8)}`;
  } else {
    document.getElementById("sev-sha").textContent = rep.determinism_verified ? "PASS" : "CHECK";
    document.getElementById("sev-sha-lbl").textContent = `SHA-256 ${(rep.determinism_sha256 || "").slice(0, 12)}`;
  }

  document.getElementById("audit-report-title").textContent = rep.title || rep.skill || "Audit Findings";
  document.getElementById("audit-report-meta").textContent =
    `${rep.framework || "Security Audit"} · Scanned ${rep.files_scanned || 0} files in ${data.elapsed_ms || 0} ms · ${rep.findings_count || 0} findings`;

  renderFindingsTable();
  renderHistory(data.history || []);
}

async function runAudit() {
  const target = document.getElementById("audit-target-path").value.trim();
  const btn = document.getElementById("btn-run-audit");
  const st = document.getElementById("audit-status");

  btn.disabled = true;
  btn.textContent = "Scanning...";
  st.style.color = "#38bdf8";

  try {
    let resp;
    if (auditRunMode === "batch") {
      const dom = document.getElementById("audit-domain-select").value || "ALL";
      st.textContent = `Running parallel batch suite (${dom}) with --verify-determinism...`;
      resp = await fetch("/api/audits/batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ domain: dom, target_path: target })
      });
    } else {
      const slug = document.getElementById("audit-skill-select").value;
      st.textContent = `Running ${slug} with --verify-determinism...`;
      resp = await fetch("/api/audits/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ skill_slug: slug, target_path: target, verify_determinism: true })
      });
    }
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      st.textContent = data.error || "Audit failed.";
      st.style.color = "#fca5a5";
      return;
    }

    applyAuditResultToView(data);
    st.textContent = data.batch
      ? `Batch suite complete: Posture Score ${data.posture_score}/100 · ${data.report?.findings_count || 0} deduplicated findings across ${data.report?.skills_executed || 0} skills.`
      : `Audit complete (${data.report?.findings_count || 0} findings, deterministic SHA-256 verified).`;
    st.style.color = "#6ee7b7";
  } catch (err) {
    st.textContent = `Error: ${err}`;
    st.style.color = "#fca5a5";
  } finally {
    btn.disabled = false;
    btn.textContent = auditRunMode === "batch" ? "Run Parallel Batch Suite" : "Run Deterministic Audit";
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("audits");
  bindArrowKeyScrolling();

  const [skResp, pResp] = await Promise.all([fetch("/api/audits/skills"), fetch("/api/providers")]);
  if (pResp.ok) {
    modelHouse = await pResp.json();
    const prov = modelHouse.active_provider || "ollama";
    document.getElementById("remed-provider").value = prov;
    populateRemedModels(prov);
  }

  if (skResp.ok) {
    const data = await skResp.json();
    const sel = document.getElementById("audit-skill-select");
    const byDomain = {};
    for (const s of data.skills || []) {
      const dom = s.domain || "Cybersecurity";
      if (!byDomain[dom]) byDomain[dom] = [];
      byDomain[dom].push(s);
    }
    sel.innerHTML = Object.entries(byDomain)
      .map(
        ([dom, list]) =>
          `<optgroup label="${esc(dom)}">${list
            .map((s) => `<option value="${esc(s.slug)}">${esc(s.slug)}</option>`)
            .join("")}</optgroup>`
      )
      .join("");

    const domSel = document.getElementById("audit-domain-select");
    const doms = data.domains || [];
    domSel.innerHTML =
      `<option value="ALL">Full Repository Suite (All ${(data.skills || []).length} Skills)</option>` +
      doms.map((d) => `<option value="${esc(d.domain)}">${esc(d.domain)} (${d.count} skills)</option>`).join("");

    document.getElementById("audit-target-path").value = data.default_target || "";
    renderHistory(data.history || []);

    const params = new URLSearchParams(window.location.search);
    const preSkill = params.get("skill");
    if (preSkill) sel.value = preSkill;
  }

  document.querySelectorAll("#audit-run-mode .seg-btn").forEach((b) => {
    b.addEventListener("click", () => setAuditRunMode(b.dataset.rmode));
  });
  document.getElementById("btn-run-audit").addEventListener("click", runAudit);
  document.getElementById("remed-provider").addEventListener("change", (e) => populateRemedModels(e.target.value));
  document.getElementById("btn-close-remed").addEventListener("click", closeRemediationDrawer);
  document.getElementById("remed-drawer-backdrop").addEventListener("click", (e) => {
    if (e.target.id === "remed-drawer-backdrop") closeRemediationDrawer();
  });
  document.getElementById("btn-remed-generate").addEventListener("click", generateAiPatch);
  document.getElementById("btn-remed-apply").addEventListener("click", applyAiPatch);
  document.getElementById("btn-remed-undo").addEventListener("click", undoAiPatch);
  document.getElementById("btn-remed-verify").addEventListener("click", verifyFixByRescan);

  document.querySelectorAll("#audit-sev-filter .seg-btn").forEach((b) => {
    b.addEventListener("click", () => {
      activeSevFilter = b.dataset.sev;
      document.querySelectorAll("#audit-sev-filter .seg-btn").forEach((el) => el.classList.toggle("active", el === b));
      renderFindingsTable();
    });
  });

  document.getElementById("btn-dl-md").addEventListener("click", () => {
    if (!latestAuditData) return;
    downloadBlob(latestAuditData.markdown, `${(latestAuditData.report.skill || "audit").replace(":", "-")}-report.md`, "text/markdown");
  });
  document.getElementById("btn-dl-json").addEventListener("click", () => {
    if (!latestAuditData) return;
    downloadBlob(JSON.stringify(latestAuditData.report, null, 2), `${(latestAuditData.report.skill || "audit").replace(":", "-")}-report.json`, "application/json");
  });
});
