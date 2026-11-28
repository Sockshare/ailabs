/**
 * AiLabs — Side-by-Side Model Arena Controller (/arena)
 */

let arenaModelHouse = null;
const score = { a: 0, b: 0, tie: 0 };

function updateScoreboard() {
  document.getElementById("arena-scoreboard").textContent = `Score — A: ${score.a} · B: ${score.b} · Ties: ${score.tie}`;
}

function populateArenaModels(providerSelId, modelSelId, defaultTier) {
  const prov = document.getElementById(providerSelId).value;
  const sel = document.getElementById(modelSelId);
  if (!arenaModelHouse || !arenaModelHouse.providers[prov]) return;
  const p = arenaModelHouse.providers[prov];
  const tiers = p.tiers || {};
  const tierOpts = [
    `<option value="flash">flash (${esc(tiers.flash)})</option>`,
    `<option value="pro">pro (${esc(tiers.pro)})</option>`,
    `<option value="flash_lite">flash_lite (${esc(tiers.flash_lite)})</option>`
  ];
  const explicitOpts = (p.available_models || []).map((m) => `<option value="${esc(m)}">${esc(m)}</option>`);
  sel.innerHTML = `<optgroup label="Tiers">${tierOpts.join("")}</optgroup><optgroup label="Models">${explicitOpts.join("")}</optgroup>`;
  if (defaultTier) sel.value = defaultTier;
}

function renderContestantCard(sideLabel, accentColor, data) {
  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:10px;flex-wrap:wrap;">
        <div>
          <strong style="color:${accentColor};font-size:0.94rem;">${sideLabel}: ${esc(data.provider)} / ${esc(data.model)}</strong>
          <div class="muted-sm">${data.elapsed_ms} ms &middot; ${data.tokens_per_sec} tok/s &middot; ${data.words} words</div>
        </div>
        <span class="tag ${data.error ? "tag-red" : "tag-emerald"}">${data.error ? "Error" : `${data.tokens_per_sec} tok/s`}</span>
      </div>
      <div style="font-size:0.88rem;line-height:1.65;">${renderRichMarkdown(data.reply || "(empty)")}</div>
    </div>`;
}

async function runComparison() {
  const prompt = document.getElementById("arena-prompt").value.trim();
  const sys = document.getElementById("arena-sys").value.trim();
  const st = document.getElementById("arena-status");
  const btn = document.getElementById("btn-arena-run");
  const out = document.getElementById("arena-results");
  if (!prompt) {
    st.textContent = "Enter a prompt to compare.";
    return;
  }

  btn.disabled = true;
  btn.textContent = "Comparing...";
  st.textContent = "Running both models...";
  st.style.color = "#38bdf8";

  try {
    const resp = await fetch("/api/arena/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        prompt,
        system_prompt: sys,
        left_provider: document.getElementById("arena-left-provider").value,
        left_model: document.getElementById("arena-left-model").value,
        right_provider: document.getElementById("arena-right-provider").value,
        right_model: document.getElementById("arena-right-model").value
      })
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      st.textContent = data.error || "Comparison failed.";
      st.style.color = "#fca5a5";
      return;
    }

    out.innerHTML = `
      <div class="grid-2" style="margin-bottom:16px;align-items:start;">
        ${renderContestantCard("Model A", "#38bdf8", data.left)}
        ${renderContestantCard("Model B", "#a5b4fc", data.right)}
      </div>
      <div class="card">
        <div class="row-between" style="flex-wrap:wrap;">
          <strong style="font-size:0.88rem;">Which response was better?</strong>
          <div class="row">
            <button type="button" class="btn btn-secondary btn-sm js-vote" data-win="a">Model A Wins</button>
            <button type="button" class="btn btn-secondary btn-sm js-vote" data-win="b">Model B Wins</button>
            <button type="button" class="btn btn-ghost btn-sm js-vote" data-win="tie">Tie</button>
          </div>
        </div>
      </div>`;

    out.querySelectorAll(".js-vote").forEach((b) => {
      b.addEventListener("click", () => {
        score[b.dataset.win] += 1;
        updateScoreboard();
        out.querySelectorAll(".js-vote").forEach((x) => { x.disabled = true; });
        b.classList.add("btn-primary");
      });
    });

    st.textContent = "Comparison complete.";
    st.style.color = "#6ee7b7";
  } catch (err) {
    st.textContent = `Error: ${err}`;
    st.style.color = "#fca5a5";
  } finally {
    btn.disabled = false;
    btn.textContent = "Compare Models";
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("arena");
  bindArrowKeyScrolling();

  const resp = await fetch("/api/providers");
  if (resp.ok) {
    arenaModelHouse = await resp.json();
    populateArenaModels("arena-left-provider", "arena-left-model", "flash");
    populateArenaModels("arena-right-provider", "arena-right-model", "pro");
  }

  document.getElementById("arena-left-provider").addEventListener("change", () => populateArenaModels("arena-left-provider", "arena-left-model", "flash"));
  document.getElementById("arena-right-provider").addEventListener("change", () => populateArenaModels("arena-right-provider", "arena-right-model", "pro"));
  document.getElementById("btn-arena-run").addEventListener("click", runComparison);
  document.getElementById("arena-prompt").addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") runComparison();
  });
});
