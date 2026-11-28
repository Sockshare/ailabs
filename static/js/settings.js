/**
 * AiLabs — Settings Page Controller (/settings)
 * Includes 4-Provider Model House, Ollama RAM & Model Manager (Unload / Warm Load / Pull SSE / Delete),
 * Model Tiers, MCP Client Configs, and Guardrail Hooks & Sidecars.
 */

let settingsModelHouse = null;

function switchSettingsPane(paneId) {
  document.querySelectorAll("#settings-nav .portal-nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.spane === paneId);
  });
  document.querySelectorAll(".settings-pane").forEach((p) => {
    p.classList.toggle("active", p.id === `spane-${paneId}`);
  });
  if (paneId === "ollama") loadOllamaManager();
}

function syncTierInputs(providerId) {
  if (!settingsModelHouse || !settingsModelHouse.providers[providerId]) return;
  const tiers = settingsModelHouse.providers[providerId].tiers || {};
  document.getElementById("tier-pro").value = tiers.pro || "";
  document.getElementById("tier-flash").value = tiers.flash || "";
  document.getElementById("tier-lite").value = tiers.flash_lite || "";
}

async function loadOllamaManager() {
  const loadedEl = document.getElementById("ollama-loaded-list");
  const instEl = document.getElementById("ollama-installed-list");
  if (!loadedEl || !instEl) return;

  const [lResp, pResp] = await Promise.all([fetch("/api/providers/loaded"), fetch("/api/providers")]);
  if (lResp.ok) {
    const ld = await lResp.json();
    const loaded = ld.loaded_models || [];
    if (loaded.length === 0) {
      loadedEl.innerHTML = `<div class="muted-sm">No Ollama models currently loaded in RAM (0 MB resident).</div>`;
    } else {
      const totalMb = loaded.reduce((acc, m) => acc + (m.size_mb || 0), 0);
      loadedEl.innerHTML =
        `<div class="muted-sm" style="margin-bottom:8px;">Total resident in RAM: <strong>${(totalMb / 1024).toFixed(2)} GB</strong> (${totalMb.toFixed(0)} MB)</div>` +
        loaded
          .map(
            (m) => `
          <div class="tree-row" style="padding:10px 12px;border:1px solid var(--border);margin-bottom:6px;">
            <div>
              <strong style="color:var(--text);">${esc(m.name)}</strong>
              <div class="muted-sm">${m.size_mb} MB RAM (${(m.size_mb / 1024).toFixed(2)} GB)</div>
            </div>
            <button type="button" class="btn btn-secondary btn-xs js-ollama-unload" data-m="${esc(m.name)}">Unload RAM</button>
          </div>`
          )
          .join("");

      loadedEl.querySelectorAll(".js-ollama-unload").forEach((b) => {
        b.addEventListener("click", async () => {
          b.disabled = true;
          b.textContent = "Unloading...";
          await fetch("/api/ollama/unload", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ model: b.dataset.m })
          });
          await loadOllamaManager();
        });
      });
    }
  }

  if (pResp.ok) {
    const pd = await pResp.json();
    const details = pd.ollama?.details || [];
    if (details.length === 0) {
      instEl.innerHTML = `<div class="muted-sm">No local Ollama models detected (ensure <code>ollama serve</code> is running).</div>`;
    } else {
      instEl.innerHTML = details
        .map(
          (d) => `
        <div class="tree-row" style="padding:10px 12px;border:1px solid var(--border);margin-bottom:6px;">
          <div>
            <strong style="color:var(--text);">${esc(d.name)}</strong>
            <div class="muted-sm">${esc(d.parameter_size || "")} ${esc(d.quantization || "")} &middot; ${esc((d.capabilities || []).join(", "))}</div>
          </div>
          <div class="row" style="gap:6px;">
            ${
              d.embedding_only
                ? `<span class="tag tag-cyan">Embeddings</span>`
                : `<button type="button" class="btn btn-secondary btn-xs js-ollama-warm" data-m="${esc(d.name)}">Warm Load</button>`
            }
            <button type="button" class="btn btn-danger-ghost btn-xs js-ollama-del" data-m="${esc(d.name)}">Delete</button>
          </div>
        </div>`
        )
        .join("");

      instEl.querySelectorAll(".js-ollama-warm").forEach((b) => {
        b.addEventListener("click", async () => {
          b.disabled = true;
          b.textContent = "Loading...";
          await fetch("/api/providers/preload", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ provider: "ollama", model: b.dataset.m })
          });
          await loadOllamaManager();
        });
      });

      instEl.querySelectorAll(".js-ollama-del").forEach((b) => {
        b.addEventListener("click", async () => {
          if (!window.confirm(`Delete local Ollama model "${b.dataset.m}" from disk?`)) return;
          b.disabled = true;
          await fetch(`/api/ollama/model?name=${encodeURIComponent(b.dataset.m)}`, { method: "DELETE" });
          await loadAllSettings();
          await loadOllamaManager();
          refreshGlobalNavMeta();
        });
      });
    }
  }
}

async function pullOllamaModel() {
  const name = document.getElementById("ollama-pull-name").value.trim();
  if (!name) return;
  const banner = document.getElementById("ollama-pull-loader");
  const lbl = document.getElementById("ollama-pull-label");
  const pctEl = document.getElementById("ollama-pull-pct");
  const fill = document.getElementById("ollama-pull-fill");
  const btn = document.getElementById("btn-ollama-pull");

  banner.classList.add("visible");
  fill.className = "model-progress-fill";
  fill.style.width = "8%";
  lbl.textContent = `Starting pull for ${name}...`;
  pctEl.textContent = "0%";
  btn.disabled = true;

  try {
    const resp = await fetch("/api/ollama/pull-stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model: name })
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
        if (ev.type === "progress") {
          lbl.textContent = `${name}: ${ev.status || "downloading..."}`;
          if (typeof ev.percent === "number") {
            fill.style.width = `${Math.max(5, ev.percent)}%`;
            pctEl.textContent = `${ev.percent}%`;
          }
        } else if (ev.type === "done") {
          fill.style.width = "100%";
          fill.classList.add("done");
          lbl.textContent = `✓ Pulled ${name} successfully`;
          pctEl.textContent = "100%";
          await loadAllSettings();
          await loadOllamaManager();
          refreshGlobalNavMeta();
        } else if (ev.type === "error") {
          fill.style.width = "100%";
          fill.classList.add("error");
          lbl.textContent = `Pull failed: ${ev.error}`;
          pctEl.textContent = "Error";
        }
      }
    }
  } catch (err) {
    fill.style.width = "100%";
    fill.classList.add("error");
    lbl.textContent = `Pull error: ${err}`;
  } finally {
    btn.disabled = false;
  }
}

async function loadAllSettings() {
  const [pResp, mResp, cResp] = await Promise.all([
    fetch("/api/providers"),
    fetch("/api/mcp/configs"),
    fetch("/api/customizations")
  ]);

  if (pResp.ok) {
    settingsModelHouse = await pResp.json();
    document.getElementById("set-active-provider").value = settingsModelHouse.active_provider;
    document.getElementById("tier-provider").value = settingsModelHouse.active_provider;
    const ol = settingsModelHouse.ollama || {};
    document.getElementById("set-ollama-url").value = ol.endpoint || "http://127.0.0.1:11434";
    document.getElementById("set-ollama-status").innerHTML = ol.connected
      ? `Connected — installed models: <code>${(ol.models || []).map(esc).join(", ")}</code>`
      : `Offline at ${esc(ol.endpoint || ":11434")} — run <code>ollama serve</code> or configure a cloud API key below.`;
    syncTierInputs(settingsModelHouse.active_provider);
  }

  if (mResp.ok) {
    const m = await mResp.json();
    document.getElementById("mcp-json-box").textContent = JSON.stringify(m.claude_desktop_config || m, null, 2);
  }

  if (cResp.ok) {
    const c = await cResp.json();
    const hooks = c.hooks || [];
    const sidecars = c.sidecars || [];
    const mcpNames = Object.keys(c.mcp_servers || {});
    document.getElementById("hooks-sidecars-box").innerHTML = `
      <div class="field">
        <div class="field-label">Built-in Safety Hooks</div>
        <p class="muted">Active — blocks destructive <code>rm -rf /</code>, <code>cd</code> shell commands, and supports custom <code>exit 2</code> PreToolUse blockers.</p>
      </div>
      <div class="field">
        <div class="field-label">Workspace Hooks (${hooks.length})</div>
        <p class="muted">${hooks.length ? hooks.map((h) => `<code>${esc(h.name || h.event)}</code>`).join(", ") : "None configured in <code>.ailabs/hooks.json</code>."}</p>
      </div>
      <div class="field">
        <div class="field-label">Configured MCP Servers (${mcpNames.length})</div>
        <p class="muted">${mcpNames.length ? mcpNames.map((n) => `<code>${esc(n)}</code>`).join(", ") : "No external MCP servers configured in <code>mcp_config.json</code>."}</p>
      </div>
      <div class="field">
        <div class="field-label">Background Sidecars (${sidecars.length})</div>
        <p class="muted">${sidecars.length ? sidecars.map((s) => `<code>${esc(s.id)}</code>`).join(", ") : "No background sidecars active."}</p>
      </div>`;
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("settings");
  bindArrowKeyScrolling();

  document.querySelectorAll("#settings-nav .portal-nav-btn").forEach((b) => {
    b.addEventListener("click", () => switchSettingsPane(b.dataset.spane));
  });

  document.getElementById("tier-provider").addEventListener("change", (e) => syncTierInputs(e.target.value));
  document.getElementById("btn-refresh-settings").addEventListener("click", () => {
    loadAllSettings();
    loadOllamaManager();
    refreshGlobalNavMeta();
  });
  document.getElementById("btn-refresh-ollama-ram").addEventListener("click", loadOllamaManager);
  document.getElementById("btn-ollama-pull").addEventListener("click", pullOllamaModel);

  document.getElementById("btn-save-providers").addEventListener("click", async () => {
    const activeProv = document.getElementById("set-active-provider").value;
    const resp = await fetch("/api/providers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        active_provider: activeProv,
        provider: activeProv,
        ollama_base_url: document.getElementById("set-ollama-url").value.trim(),
        api_keys: {
          google: document.getElementById("set-google-key").value.trim(),
          claude: document.getElementById("set-claude-key").value.trim(),
          openai: document.getElementById("set-openai-key").value.trim()
        }
      })
    });
    const msg = document.getElementById("set-save-msg");
    if (resp.ok) {
      document.getElementById("set-google-key").value = "";
      document.getElementById("set-claude-key").value = "";
      document.getElementById("set-openai-key").value = "";
      msg.textContent = "Saved.";
      msg.style.color = "#6ee7b7";
      await loadAllSettings();
      refreshGlobalNavMeta();
    } else {
      msg.textContent = "Save failed.";
      msg.style.color = "#fca5a5";
    }
  });

  document.getElementById("btn-save-tiers").addEventListener("click", async () => {
    const prov = document.getElementById("tier-provider").value;
    const resp = await fetch("/api/providers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        provider: prov,
        tiers: {
          pro: document.getElementById("tier-pro").value.trim(),
          flash: document.getElementById("tier-flash").value.trim(),
          flash_lite: document.getElementById("tier-lite").value.trim()
        }
      })
    });
    const msg = document.getElementById("tier-save-msg");
    if (resp.ok) {
      msg.textContent = `Tiers saved for ${prov}.`;
      msg.style.color = "#6ee7b7";
      await loadAllSettings();
    }
  });

  document.getElementById("btn-copy-mcp").addEventListener("click", async () => {
    const txt = document.getElementById("mcp-json-box").textContent || "";
    const btn = document.getElementById("btn-copy-mcp");
    try {
      await navigator.clipboard.writeText(txt);
      btn.textContent = "Copied";
      setTimeout(() => { btn.textContent = "Copy JSON"; }, 1800);
    } catch (_) {}
  });

  await Promise.all([loadAllSettings(), loadOllamaManager()]);
});
