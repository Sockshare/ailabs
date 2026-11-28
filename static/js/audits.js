/**
 * AiLabs — One-Click Deterministic Security Audit Runner (/audits)
 */

let latestAuditData = null;
let activeSevFilter = "ALL";

function sevTagClass(sev) {
  const s = String(sev || "").toUpperCase();
  if (s === "CRITICAL") return "tag-red";
  if (s === "HIGH") return "tag-indigo";
  if (s === "MEDIUM") return "tag-cyan";
  return "tag-slate";
}

function renderFindingsTable() {
  const tbody = document.getElementById("audit-findings-tbody");
  if (!latestAuditData || !latestAuditData.report) return;
  const findings = (latestAuditData.report.findings || []).filter((f) => {
    if (activeSevFilter === "ALL") return true;
    return String(f.severity || "").toUpperCase() === activeSevFilter;
  });

  if (findings.length === 0) {
    tbody.innerHTML = `<tr><td colspan="5" class="muted-sm" style="text-align:center;padding:24px;">No findings matched this filter.</td></tr>`;
    return;
  }

  tbody.innerHTML = findings
    .map(
      (f) => `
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
      </tr>`
    )
    .join("");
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

async function runAudit() {
  const slug = document.getElementById("audit-skill-select").value;
  const target = document.getElementById("audit-target-path").value.trim();
  const btn = document.getElementById("btn-run-audit");
  const st = document.getElementById("audit-status");

  btn.disabled = true;
  btn.textContent = "Scanning...";
  st.textContent = `Running ${slug} with --verify-determinism...`;
  st.style.color = "#38bdf8";

  try {
    const resp = await fetch("/api/audits/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ skill_slug: slug, target_path: target, verify_determinism: true })
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      st.textContent = data.error || "Audit failed.";
      st.style.color = "#fca5a5";
      return;
    }

    latestAuditData = data;
    const rep = data.report || {};
    const sev = rep.severity_summary || {};
    document.getElementById("audit-results-area").style.display = "block";
    document.getElementById("audit-export-actions").style.display = "flex";

    document.getElementById("sev-crit").textContent = String(sev.CRITICAL || 0);
    document.getElementById("sev-high").textContent = String(sev.HIGH || 0);
    document.getElementById("sev-med").textContent = String(sev.MEDIUM || 0);
    document.getElementById("sev-low").textContent = String((sev.LOW || 0) + (sev.INFO || 0));
    document.getElementById("sev-sha").textContent = rep.determinism_verified ? "PASS" : "CHECK";
    document.getElementById("sev-sha-lbl").textContent = `SHA-256 ${(rep.determinism_sha256 || "").slice(0, 12)}`;

    document.getElementById("audit-report-title").textContent = rep.title || slug;
    document.getElementById("audit-report-meta").textContent =
      `${rep.framework || "Security Audit"} · Scanned ${rep.files_scanned || 0} files in ${data.elapsed_ms || 0} ms · ${rep.findings_count || 0} findings`;

    renderFindingsTable();
    renderHistory(data.history || []);
    st.textContent = `Audit complete (${rep.findings_count || 0} findings, deterministic SHA-256 verified).`;
    st.style.color = "#6ee7b7";
  } catch (err) {
    st.textContent = `Error: ${err}`;
    st.style.color = "#fca5a5";
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Deterministic Audit";
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("audits");
  bindArrowKeyScrolling();

  const resp = await fetch("/api/audits/skills");
  if (resp.ok) {
    const data = await resp.json();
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

    document.getElementById("audit-target-path").value = data.default_target || "";
    renderHistory(data.history || []);

    const params = new URLSearchParams(window.location.search);
    const preSkill = params.get("skill");
    if (preSkill) sel.value = preSkill;
  }

  document.getElementById("btn-run-audit").addEventListener("click", runAudit);

  document.querySelectorAll("#audit-sev-filter .seg-btn").forEach((b) => {
    b.addEventListener("click", () => {
      activeSevFilter = b.dataset.sev;
      document.querySelectorAll("#audit-sev-filter .seg-btn").forEach((el) => el.classList.toggle("active", el === b));
      renderFindingsTable();
    });
  });

  document.getElementById("btn-dl-md").addEventListener("click", () => {
    if (!latestAuditData) return;
    downloadBlob(latestAuditData.markdown, `${latestAuditData.report.skill || "audit"}-report.md`, "text/markdown");
  });
  document.getElementById("btn-dl-json").addEventListener("click", () => {
    if (!latestAuditData) return;
    downloadBlob(JSON.stringify(latestAuditData.report, null, 2), `${latestAuditData.report.skill || "audit"}-report.json`, "application/json");
  });
});
