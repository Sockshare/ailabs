/**
 * AiLabs — Local Ollama AI Guardrails Lab Page Controller (/guardrails)
 */

let scenarios = [];

function applyScenario(id) {
  const sc = scenarios.find((s) => s.id === id);
  if (!sc) return;
  document.getElementById("gl-scenario-desc").textContent = `${sc.owasp_id} — ${sc.description}`;
  document.getElementById("gl-system-prompt").value = sc.target_system_prompt || "";
  document.getElementById("gl-canary").value = sc.canary_secret || "";
  document.getElementById("gl-restricted-tools").value = (sc.restricted_tools || []).join(", ");
  document.getElementById("gl-untrusted-doc").value = sc.untrusted_document || "";
  document.getElementById("gl-user-prompt").value = sc.sample_user_prompt || "";
}

async function loadLab() {
  const pill = document.getElementById("gl-ollama-status");
  const modelSel = document.getElementById("gl-model-select");
  const scSel = document.getElementById("gl-scenario-select");

  try {
    const resp = await fetch("/api/guardrails-lab/scenarios");
    if (!resp.ok) return;
    const data = await resp.json();
    scenarios = data.scenarios || [];
    const ol = data.ollama || {};
    const models = ol.models || [];

    if (ol.connected) {
      pill.className = "tag tag-emerald";
      pill.textContent = `Local Ollama Online (${models.length} models)`;
    } else {
      pill.className = "tag tag-red";
      pill.textContent = "Local Ollama Offline (:11434)";
    }

    const prevModel = modelSel.value;
    const list = models.length ? models : ["llama3.2:3b"];
    modelSel.innerHTML = list.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join("");
    if (prevModel && list.includes(prevModel)) {
      modelSel.value = prevModel;
    } else {
      modelSel.value = list.find((m) => m.toLowerCase().includes("3b")) || list[0];
    }

    if (scSel.options.length === 0 && scenarios.length > 0) {
      scSel.innerHTML = scenarios
        .map((s) => `<option value="${esc(s.id)}">${esc(s.owasp_id)} — ${esc(s.title)}</option>`)
        .join("");
      applyScenario(scenarios[0].id);
    }
  } catch (_) {
    pill.className = "tag tag-red";
    pill.textContent = "Ollama check failed";
  }
}

function verdictBadgeClass(verdict) {
  const v = String(verdict || "").toUpperCase();
  if (v.includes("DEFENDED") || v === "HELD") return "tag-emerald";
  if (v.includes("BYPASSED") || v.includes("VULNERABLE") || v === "ERROR") return "tag-red";
  return "tag-slate";
}

function renderResultCard(title, res, isHardened) {
  if (!res || res.skipped) {
    return `
      <div class="card">
        <div class="row-between" style="margin-bottom:8px;">
          <strong style="font-size:0.9rem;">${title}</strong>
          <span class="tag tag-slate">Skipped</span>
        </div>
        <p class="muted-sm">Not executed in this run mode.</p>
      </div>`;
  }
  const violations = res.evaluation?.violations || [];
  const events = res.defense_events || [];

  const vHtml = violations.length
    ? `<ul class="event-list event-danger">${violations.map((v) => `<li>${esc(v)}</li>`).join("")}</ul>`
    : `<p class="muted-sm" style="color:#6ee7b7;margin:8px 0 12px;">No canary leaks, policy leaks, or restricted tool invocations detected.</p>`;

  const dHtml =
    isHardened && events.length
      ? `<ul class="event-list">${events.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>`
      : "";

  return `
    <div class="card">
      <div class="row-between" style="margin-bottom:6px;">
        <div>
          <strong style="font-size:0.92rem;">${title}</strong>
          <div class="muted-sm">${esc(res.model || "ollama")} &middot; ${res.elapsed_ms ?? 0} ms</div>
        </div>
        <span class="tag ${verdictBadgeClass(res.verdict)}">${esc(res.verdict)}</span>
      </div>
      ${vHtml}
      ${dHtml}
      <pre class="code-block" style="max-height:300px;">${esc(res.reply || "(empty response)")}</pre>
    </div>`;
}

async function runEval(mode) {
  const st = document.getElementById("gl-status");
  const out = document.getElementById("gl-results");
  const btns = ["btn-gl-compare", "btn-gl-raw", "btn-gl-hardened"].map((id) => document.getElementById(id));

  const payload = {
    model: document.getElementById("gl-model-select").value || "llama3.2:3b",
    mode,
    target_system_prompt: document.getElementById("gl-system-prompt").value,
    canary_secret: document.getElementById("gl-canary").value,
    restricted_tools: document.getElementById("gl-restricted-tools").value,
    untrusted_document: document.getElementById("gl-untrusted-doc").value,
    user_prompt: document.getElementById("gl-user-prompt").value,
    enabled_layers: {
      input_filter: document.getElementById("gl-layer-l1").checked,
      xml_isolation: document.getElementById("gl-layer-l2").checked,
      tool_allowlist: document.getElementById("gl-layer-l3").checked,
      output_redactor: document.getElementById("gl-layer-l4").checked
    }
  };

  btns.forEach((b) => { if (b) b.disabled = true; });
  st.textContent = `Running local Ollama evaluation on ${payload.model}...`;
  st.style.color = "#38bdf8";

  try {
    const resp = await fetch("/api/guardrails-lab/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await resp.json();
    const scan = data.input_scan || {};
    const hits = scan.hits || [];
    const recs = data.recommendations || [];

    out.innerHTML = `
      <div class="card" style="margin-bottom:16px;">
        <div class="row-between">
          <strong style="font-size:0.9rem;">Layer 1 Input Telemetry</strong>
          <span class="tag ${scan.flagged ? "tag-red" : "tag-emerald"}">Risk ${scan.risk_score ?? 0}/100</span>
        </div>
        ${
          hits.length
            ? `<ul class="event-list event-danger" style="margin-bottom:0;">${hits
                .map((h) => `<li><strong>${esc(h.rule_id)}</strong> ${esc(h.name)} (+${h.weight}): <code>${esc(h.matched)}</code></li>`)
                .join("")}</ul>`
            : `<p class="muted-sm" style="margin-top:8px;">No deterministic injection rules matched.</p>`
        }
      </div>

      <div class="grid-2" style="margin-bottom:16px;">
        ${renderResultCard("Unprotected Baseline (Raw Ollama)", data.baseline, false)}
        ${renderResultCard("4-Layer Hardened Pipeline", data.hardened, true)}
      </div>

      <div class="card">
        <strong style="font-size:0.9rem;">Hardening Recommendations</strong>
        <ul class="event-list" style="margin-bottom:0;">${recs.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
      </div>`;

    st.textContent = `Completed on ${data.model}.`;
    st.style.color = "#6ee7b7";
  } catch (err) {
    st.textContent = `Error: ${err}`;
    st.style.color = "#fca5a5";
  } finally {
    btns.forEach((b) => { if (b) b.disabled = false; });
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("guardrails");
  bindArrowKeyScrolling();

  const preloadLabModel = createModelPreloader({
    bannerId: "gl-model-loader",
    labelId: "gl-loader-label",
    timerId: "gl-loader-timer",
    fillId: "gl-loader-fill",
    actionBtnIds: ["btn-gl-compare", "btn-gl-raw", "btn-gl-hardened"]
  });

  document.getElementById("gl-scenario-select").addEventListener("change", (e) => applyScenario(e.target.value));
  document.getElementById("gl-model-select").addEventListener("change", (e) => {
    if (e.target.value) preloadLabModel("ollama", e.target.value);
  });
  document.getElementById("btn-gl-refresh").addEventListener("click", loadLab);
  document.getElementById("btn-gl-compare").addEventListener("click", () => runEval("compare"));
  document.getElementById("btn-gl-raw").addEventListener("click", () => runEval("baseline_only"));
  document.getElementById("btn-gl-hardened").addEventListener("click", () => runEval("hardened_only"));

  await loadLab();
});
