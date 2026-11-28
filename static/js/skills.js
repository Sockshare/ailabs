/**
 * AiLabs — Skills Showcase Page Controller (/skills)
 * Supports Built-in (43 skills), Created Skills, Import (.zip / .md / URL), Export (.zip), & Delete Custom Skill.
 */

let allItems = [];
let activeFilter = "all";
let currentDrawerItem = null;
let runnableAuditSlugs = new Set();

const ENGINEERING_SKILL_SLUGS = new Set([
  "dead-code-and-complexity-auditor",
  "performance-and-memory-hotspot-auditor",
  "sql-and-schema-migration-auditor",
  "test-coverage-and-flaky-test-auditor",
  "repo-release-readiness-auditor",
  "dataset-quality-and-pii-leakage-auditor",
  "prompt-and-tool-schema-auditor",
  "skill-builder",
  "ailabs-customizations"
]);

function setFilter(key) {
  activeFilter = key;
  document.querySelectorAll("#skills-filter-tabs .seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.filter === key);
  });
  renderGrid();
}

function renderGrid() {
  const grid = document.getElementById("skills-grid");
  const q = (document.getElementById("skills-search")?.value || "").trim().toLowerCase();

  const filtered = allItems.filter((it) => {
    if (activeFilter === "created" && !(it.kind === "skill" && it.isCreated)) return false;
    if (activeFilter === "builtin" && !(it.kind === "skill" && !it.isCreated)) return false;
    if (activeFilter === "security" && !it.isSecurity) return false;
    if (activeFilter === "engineering" && !it.isEngineering) return false;
    if (activeFilter === "other" && it.kind === "skill") return false;
    if (!q) return true;
    return `${it.name} ${it.scope} ${it.description} ${it.originLabel}`.toLowerCase().includes(q);
  });

  if (filtered.length === 0) {
    grid.innerHTML = `
      <div class="card" style="grid-column:1 / -1;text-align:center;padding:40px 20px;">
        <div class="card-title">No matching skills found</div>
        <p class="muted" style="margin-bottom:14px;">Try another search term, import a .zip skill, or build one in Skill Builder.</p>
        <a href="/builder" class="btn btn-primary btn-sm">+ Build New Skill</a>
      </div>`;
    return;
  }

  grid.innerHTML = filtered
    .map(
      (it, idx) => `
      <article class="skill-card" data-idx="${idx}">
        <div class="skill-card-head">
          <div class="skill-card-name">${esc(it.name)}</div>
          <span class="tag ${it.originClass}">${esc(it.originLabel)}</span>
        </div>
        <p class="skill-card-desc">${esc(it.description)}</p>
        <div class="skill-card-foot">
          <span class="muted-sm">${esc(it.scope)}</span>
          ${
            it.isSecurity
              ? `<span class="tag tag-emerald">Security</span>`
              : it.isEngineering
                ? `<span class="tag tag-cyan">Engineering</span>`
                : `<span class="muted-sm">Inspect →</span>`
          }
        </div>
      </article>`
    )
    .join("");

  grid.querySelectorAll(".skill-card").forEach((card) => {
    card.addEventListener("click", () => openSkillDrawer(filtered[parseInt(card.dataset.idx, 10)]));
  });
}

async function openSkillDrawer(item) {
  if (!item) return;
  currentDrawerItem = item;
  const backdrop = document.getElementById("skill-drawer-backdrop");
  document.getElementById("drawer-title").textContent = item.name;
  document.getElementById("drawer-tags").innerHTML = `
    <span class="tag ${item.originClass}">${esc(item.originLabel)}</span>
    <span class="tag tag-slate">${esc(item.scope)}</span>
    ${item.isSecurity ? `<span class="tag tag-emerald">Cybersecurity</span>` : ""}
    ${item.isEngineering ? `<span class="tag tag-cyan">Engineering &amp; AI</span>` : ""}`;
  document.getElementById("drawer-path").textContent = item.display_path || item.path || "(built-in)";

  const useLink = document.getElementById("drawer-use-link");
  const auditLink = document.getElementById("drawer-audit-link");
  const exportLink = document.getElementById("drawer-export-link");
  const editLink = document.getElementById("drawer-edit-link");
  const delBtn = document.getElementById("drawer-delete-btn");

  useLink.style.display = item.kind === "skill" ? "inline-flex" : "none";
  useLink.href = `/?skill=${encodeURIComponent(item.name)}`;

  if (auditLink) {
    const canAudit = item.kind === "skill" && (SECURITY_SKILL_SLUGS.has(item.name) || runnableAuditSlugs.has(item.name));
    auditLink.style.display = canAudit ? "inline-flex" : "none";
    auditLink.href = `/audits?skill=${encodeURIComponent(item.name)}`;
  }

  if (exportLink) {
    exportLink.style.display = item.kind === "skill" ? "inline-flex" : "none";
    exportLink.href = `/api/skills/export?name=${encodeURIComponent(item.name)}`;
  }

  if (delBtn) {
    delBtn.style.display = item.kind === "skill" && item.isCreated && item.path ? "inline-flex" : "none";
  }

  editLink.style.display = item.path ? "inline-flex" : "none";
  editLink.href = `/workspace?file=${encodeURIComponent(item.path || "")}`;

  const bodyEl = document.getElementById("drawer-body");
  bodyEl.textContent = "Loading specification...";
  backdrop.classList.add("open");

  if (!item.path) {
    bodyEl.textContent = item.description;
    return;
  }
  const resp = await fetch(`/api/workspace/file?path=${encodeURIComponent(item.path)}`);
  if (resp.ok) {
    const data = await resp.json();
    bodyEl.textContent = data.content || "";
  } else {
    bodyEl.textContent = item.description;
  }
}

function closeSkillDrawer() {
  document.getElementById("skill-drawer-backdrop").classList.remove("open");
}

function openImportModal() {
  document.getElementById("imp-status").textContent = "";
  document.getElementById("import-modal-backdrop").classList.add("open");
}

function closeImportModal() {
  document.getElementById("import-modal-backdrop").classList.remove("open");
}

async function importSkillFile(file) {
  if (!file) return;
  const st = document.getElementById("imp-status");
  const scope = document.getElementById("imp-scope").value;
  st.textContent = `Importing ${file.name}...`;
  st.style.color = "#38bdf8";

  const dataUrl = await new Promise((resolve) => {
    const fr = new FileReader();
    fr.onload = () => resolve(String(fr.result || ""));
    fr.readAsDataURL(file);
  });

  const resp = await fetch("/api/skills/import", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scope, filename: file.name, base64: dataUrl })
  });
  const data = await resp.json();
  if (resp.ok && data.ok) {
    st.textContent = `✓ Imported skill "${data.name}" (${data.files_written} file(s)) into ${data.scope} scope.`;
    st.style.color = "#6ee7b7";
    await loadSkills();
    refreshGlobalNavMeta();
  } else {
    st.textContent = data.error || "Import failed.";
    st.style.color = "#fca5a5";
  }
}

async function loadSkills() {
  const [cResp, aResp] = await Promise.all([fetch("/api/customizations"), fetch("/api/audits/skills")]);
  if (aResp.ok) {
    const ad = await aResp.json();
    runnableAuditSlugs = new Set((ad.skills || []).map((x) => x.slug));
  }
  if (!cResp.ok) return;
  const c = await cResp.json();

  const skills = (c.skills || []).map((s) => {
    const isCreated = s.scope !== "builtin";
    const isEng = ENGINEERING_SKILL_SLUGS.has(s.name);
    const isSec = !isEng && isSecuritySkill(s);
    return {
      kind: "skill",
      isCreated,
      isSecurity: isSec,
      isEngineering: isEng,
      name: s.name,
      scope: s.scope,
      originLabel: isCreated ? "Created" : "Built-in",
      originClass: isCreated ? "tag-cyan" : "tag-slate",
      path: s.path,
      display_path: s.display_path || s.path,
      description: s.description || "Progressive-disclosure SKILL.md package."
    };
  });

  const rules = (c.rules || []).map((r) => ({
    kind: "rule",
    isCreated: r.scope !== "builtin",
    isSecurity: false,
    isEngineering: false,
    name: r.name,
    scope: r.scope,
    originLabel: "Rule",
    originClass: "tag-indigo",
    path: r.path,
    display_path: r.display_path || r.path,
    description: r.description || `Trigger: ${r.trigger || "always_on"}`
  }));

  const agents = (c.agents || []).map((a) => ({
    kind: "agent",
    isCreated: a.scope !== "builtin",
    isSecurity: false,
    isEngineering: false,
    name: a.name,
    scope: a.scope,
    originLabel: "Subagent",
    originClass: "tag-indigo",
    path: a.path || "",
    display_path: a.display_path || a.path || "",
    description: a.description || "Custom subagent profile."
  }));

  allItems = [...skills, ...rules, ...agents];

  const createdCnt = skills.filter((s) => s.isCreated).length;
  const builtinCnt = skills.filter((s) => !s.isCreated).length;
  const secCnt = skills.filter((s) => s.isSecurity).length;
  const engCnt = skills.filter((s) => s.isEngineering).length;
  document.getElementById("skills-subtitle").textContent =
    `${skills.length} total skills — ${createdCnt} created, ${builtinCnt} built-in (${secCnt} cybersecurity, ${engCnt} engineering/AI). Click any card to inspect, run, or export.`;

  renderGrid();
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("skills");
  bindArrowKeyScrolling();

  document.querySelectorAll("#skills-filter-tabs .seg-btn").forEach((b) => {
    b.addEventListener("click", () => setFilter(b.dataset.filter));
  });
  document.getElementById("skills-search").addEventListener("input", renderGrid);
  document.getElementById("btn-refresh").addEventListener("click", () => {
    loadSkills();
    refreshGlobalNavMeta();
  });

  document.getElementById("btn-close-drawer").addEventListener("click", closeSkillDrawer);
  document.getElementById("skill-drawer-backdrop").addEventListener("click", (e) => {
    if (e.target.id === "skill-drawer-backdrop") closeSkillDrawer();
  });

  document.getElementById("drawer-delete-btn").addEventListener("click", async () => {
    if (!currentDrawerItem || !currentDrawerItem.path) return;
    if (!window.confirm(`Permanently delete custom skill "${currentDrawerItem.name}"?`)) return;
    const resp = await fetch(`/api/skills/custom?path=${encodeURIComponent(currentDrawerItem.path)}`, { method: "DELETE" });
    const data = await resp.json();
    if (resp.ok && data.deleted) {
      closeSkillDrawer();
      await loadSkills();
      refreshGlobalNavMeta();
    } else {
      window.alert(data.error || "Could not delete skill.");
    }
  });

  // Import Skill Modal bindings
  document.getElementById("btn-open-import").addEventListener("click", openImportModal);
  document.getElementById("btn-close-import").addEventListener("click", closeImportModal);
  document.getElementById("import-modal-backdrop").addEventListener("click", (e) => {
    if (e.target.id === "import-modal-backdrop") closeImportModal();
  });
  const dz = document.getElementById("imp-dropzone");
  const fi = document.getElementById("imp-file-input");
  dz.addEventListener("click", () => fi.click());
  fi.addEventListener("change", async (e) => {
    if (e.target.files?.[0]) await importSkillFile(e.target.files[0]);
    fi.value = "";
  });
  dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", async (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    if (e.dataTransfer?.files?.[0]) await importSkillFile(e.dataTransfer.files[0]);
  });
  document.getElementById("btn-imp-url").addEventListener("click", async () => {
    const url = document.getElementById("imp-url").value.trim();
    const scope = document.getElementById("imp-scope").value;
    const st = document.getElementById("imp-status");
    if (!url) return;
    st.textContent = "Fetching remote skill...";
    st.style.color = "#38bdf8";
    const resp = await fetch("/api/skills/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scope, url })
    });
    const data = await resp.json();
    if (resp.ok && data.ok) {
      st.textContent = `✓ Imported "${data.name}" into ${data.scope} scope.`;
      st.style.color = "#6ee7b7";
      document.getElementById("imp-url").value = "";
      await loadSkills();
      refreshGlobalNavMeta();
    } else {
      st.textContent = data.error || "URL import failed.";
      st.style.color = "#fca5a5";
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeSkillDrawer();
      closeImportModal();
    }
  });

  const params = new URLSearchParams(window.location.search);
  const initialFilter = params.get("filter");
  if (initialFilter && ["all", "created", "builtin", "security", "engineering", "other"].includes(initialFilter)) {
    activeFilter = initialFilter;
    document.querySelectorAll("#skills-filter-tabs .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.filter === activeFilter);
    });
  }

  await loadSkills();
});
