/**
 * AiLabs — Skills Showcase Page Controller (/skills)
 */

let allItems = [];
let activeFilter = "all";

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
    if (activeFilter === "other" && it.kind === "skill") return false;
    if (!q) return true;
    return `${it.name} ${it.scope} ${it.description} ${it.originLabel}`.toLowerCase().includes(q);
  });

  if (filtered.length === 0) {
    grid.innerHTML = `
      <div class="card" style="grid-column:1 / -1;text-align:center;padding:40px 20px;">
        <div class="card-title">No matching skills found</div>
        <p class="muted" style="margin-bottom:14px;">Try another search term or build a brand-new skill in Skill Builder.</p>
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
          ${it.isSecurity ? `<span class="tag tag-emerald">Security</span>` : `<span class="muted-sm">Inspect →</span>`}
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
  const backdrop = document.getElementById("skill-drawer-backdrop");
  document.getElementById("drawer-title").textContent = item.name;
  document.getElementById("drawer-tags").innerHTML = `
    <span class="tag ${item.originClass}">${esc(item.originLabel)}</span>
    <span class="tag tag-slate">${esc(item.scope)}</span>
    ${item.isSecurity ? `<span class="tag tag-emerald">Cybersecurity</span>` : ""}`;
  document.getElementById("drawer-path").textContent = item.display_path || item.path || "(built-in)";

  const useLink = document.getElementById("drawer-use-link");
  const auditLink = document.getElementById("drawer-audit-link");
  const editLink = document.getElementById("drawer-edit-link");
  useLink.style.display = item.kind === "skill" ? "inline-flex" : "none";
  useLink.href = `/?skill=${encodeURIComponent(item.name)}`;
  if (auditLink) {
    const canAudit = item.kind === "skill" && SECURITY_SKILL_SLUGS.has(item.name);
    auditLink.style.display = canAudit ? "inline-flex" : "none";
    auditLink.href = `/audits?skill=${encodeURIComponent(item.name)}`;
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

async function loadSkills() {
  const resp = await fetch("/api/customizations");
  if (!resp.ok) return;
  const c = await resp.json();

  const skills = (c.skills || []).map((s) => {
    const isCreated = s.scope !== "builtin";
    return {
      kind: "skill",
      isCreated,
      isSecurity: isSecuritySkill(s),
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
  document.getElementById("skills-subtitle").textContent =
    `${skills.length} total skills — ${createdCnt} created by you, ${builtinCnt} built-in (${secCnt} cybersecurity). Click any card to inspect.`;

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
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeSkillDrawer();
  });

  const params = new URLSearchParams(window.location.search);
  const initialFilter = params.get("filter");
  if (initialFilter && ["all", "created", "builtin", "security", "other"].includes(initialFilter)) {
    activeFilter = initialFilter;
    document.querySelectorAll("#skills-filter-tabs .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.filter === activeFilter);
    });
  }

  await loadSkills();
});
