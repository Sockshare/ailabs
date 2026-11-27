/**
 * AiLabs — Settings Page Controller (/settings)
 */

let settingsModelHouse = null;

function switchSettingsPane(paneId) {
  document.querySelectorAll("#settings-nav .portal-nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.spane === paneId);
  });
  document.querySelectorAll(".settings-pane").forEach((p) => {
    p.classList.toggle("active", p.id === `spane-${paneId}`);
  });
}

function syncTierInputs(providerId) {
  if (!settingsModelHouse || !settingsModelHouse.providers[providerId]) return;
  const tiers = settingsModelHouse.providers[providerId].tiers || {};
  document.getElementById("tier-pro").value = tiers.pro || "";
  document.getElementById("tier-flash").value = tiers.flash || "";
  document.getElementById("tier-lite").value = tiers.flash_lite || "";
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
    refreshGlobalNavMeta();
  });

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

  await loadAllSettings();
});
