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
    renderRulesAndHooks(c);
  }
}

function renderRulesAndHooks(c) {
  const rulesEl = document.getElementById("rules-active-list");
  const hooksEl = document.getElementById("hooks-active-list");
  const rules = c.rules || [];
  const hooks = c.hooks || [];

  if (rulesEl) {
    if (rules.length === 0) {
      rulesEl.innerHTML = `<div class="muted-sm">No workspace or personal rules found yet. Add one above to inject persistent guidance into every LLM prompt.</div>`;
    } else {
      rulesEl.innerHTML = rules
        .map((r) => {
          const isBuiltin = r.scope === "builtin";
          const preview = String(r.content || "").replace(/^---[\s\S]*?---\s*/, "").trim().slice(0, 140);
          return `
          <div class="tree-row" style="padding:10px 12px;border:1px solid var(--border);margin-bottom:6px;align-items:flex-start;gap:10px;cursor:default;">
            <div style="min-width:0;flex:1;">
              <div class="row" style="gap:6px;flex-wrap:wrap;">
                <strong style="color:var(--text);">${esc(r.name || "rule")}</strong>
                <span class="tag tag-slate">${esc(r.scope || "project")}</span>
                ${r.trigger ? `<span class="tag tag-cyan">${esc(r.trigger)}</span>` : ""}
              </div>
              <div class="muted-sm" style="font-family:var(--font-mono);font-size:0.74rem;margin-top:2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(r.display_path || r.path || "")}</div>
              ${preview ? `<div class="muted-sm" style="margin-top:4px;font-size:0.78rem;">${esc(preview)}${preview.length >= 140 ? "…" : ""}</div>` : ""}
            </div>
            <div class="row" style="gap:6px;flex-shrink:0;">
              <a href="/workspace?file=${encodeURIComponent(r.path || "")}" class="btn btn-secondary btn-xs">Edit</a>
              ${isBuiltin ? "" : `<button type="button" class="btn btn-danger-ghost btn-xs js-rule-del" data-path="${esc(r.path || "")}" data-name="${esc(r.name || "")}">Delete</button>`}
            </div>
          </div>`;
        })
        .join("");

      rulesEl.querySelectorAll(".js-rule-del").forEach((b) => {
        b.addEventListener("click", async () => {
          if (!window.confirm(`Delete project rule "${b.dataset.name}"?`)) return;
          const resp = await fetch(`/api/rules?path=${encodeURIComponent(b.dataset.path)}`, { method: "DELETE" });
          if (resp.ok) await loadAllSettings();
        });
      });
    }
  }

  if (hooksEl) {
    const builtinCard = `
      <div class="tree-row" style="padding:10px 12px;border:1px solid var(--border);margin-bottom:6px;cursor:default;">
        <div style="min-width:0;flex:1;">
          <div class="row" style="gap:6px;flex-wrap:wrap;">
            <strong style="color:var(--text);">builtin_catastrophic_guard</strong>
            <span class="tag tag-emerald">ALWAYS ACTIVE</span>
            <span class="tag tag-slate">PreToolUse · run_command</span>
          </div>
          <div class="muted-sm" style="margin-top:3px;">Deterministically blocks destructive <code>rm -rf /</code>, <code>mkfs</code>, <code>dd of=/dev/</code>, fork bombs, and raw <code>cd</code> shell commands.</div>
        </div>
      </div>`;

    const customCards = hooks
      .map(
        (h) => `
      <div class="tree-row" style="padding:10px 12px;border:1px solid var(--border);margin-bottom:6px;cursor:default;">
        <div style="min-width:0;flex:1;">
          <div class="row" style="gap:6px;flex-wrap:wrap;">
            <strong style="color:var(--text);">${esc(h.name || "custom-hook")}</strong>
            <span class="tag tag-amber">${esc(h.event || "PreToolUse")}</span>
            <span class="tag tag-slate">${esc(h.matcher || "*")}</span>
          </div>
          <div class="muted-sm" style="font-family:var(--font-mono);font-size:0.76rem;margin-top:3px;">
            ${h.deny_regex ? `deny_regex: /${esc(h.deny_regex)}/` : `command: ${esc(h.command || "")}`}
          </div>
          ${h.reason ? `<div class="muted-sm" style="margin-top:2px;">${esc(h.reason)}</div>` : ""}
        </div>
        <button type="button" class="btn btn-danger-ghost btn-xs js-hook-del" data-name="${esc(h.name || "")}">Delete</button>
      </div>`
      )
      .join("");

    hooksEl.innerHTML = builtinCard + customCards;
    hooksEl.querySelectorAll(".js-hook-del").forEach((b) => {
      b.addEventListener("click", async () => {
        if (!window.confirm(`Delete guardrail hook "${b.dataset.name}"?`)) return;
        const resp = await fetch(`/api/hooks?name=${encodeURIComponent(b.dataset.name)}`, { method: "DELETE" });
        if (resp.ok) await loadAllSettings();
      });
    });
  }
}

let mcpBuiltinPreset = null;
let activeInspectedMcpServer = "";
let activeInspectedTools = [];

function buildStarterArgs(schema) {
  const props = (schema && schema.properties) || {};
  const out = {};
  for (const [k, def] of Object.entries(props)) {
    if (def && def.default !== undefined) out[k] = def.default;
    else if (def && def.type === "boolean") out[k] = false;
    else if (def && (def.type === "integer" || def.type === "number")) out[k] = 0;
    else if (def && def.type === "array") out[k] = [];
    else if (def && def.type === "object") out[k] = {};
    else out[k] = "";
  }
  return out;
}

function syncSelectedMcpTool() {
  const sel = document.getElementById("mcp-tool-select");
  const descEl = document.getElementById("mcp-tool-desc");
  const argsEl = document.getElementById("mcp-tool-args");
  const tool = activeInspectedTools.find((t) => t.name === sel?.value);
  if (!tool) return;
  descEl.textContent = tool.description || "No description provided.";
  argsEl.value = JSON.stringify(buildStarterArgs(tool.inputSchema), null, 2);
}

async function inspectMcpServer(serverName) {
  const panel = document.getElementById("mcp-inspector-panel");
  const titleEl = document.getElementById("mcp-insp-title");
  const badgeEl = document.getElementById("mcp-insp-badge");
  const sel = document.getElementById("mcp-tool-select");
  const outEl = document.getElementById("mcp-call-output");

  panel.style.display = "block";
  titleEl.textContent = `Inspecting ${serverName}...`;
  badgeEl.className = "tag tag-cyan";
  badgeEl.textContent = "PINGING...";
  outEl.textContent = "Running JSON-RPC initialize + tools/list...";

  const resp = await fetch("/api/mcp/inspect", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ server_name: serverName })
  });
  const data = await resp.json();
  activeInspectedMcpServer = serverName;
  activeInspectedTools = data.tools || [];

  if (data.online) {
    titleEl.textContent = `${serverName} — ${data.tools_count} Live Tools`;
    badgeEl.className = "tag tag-emerald";
    badgeEl.textContent = `ONLINE · ${data.latency_ms} ms`;
    sel.innerHTML = activeInspectedTools
      .map((t) => `<option value="${esc(t.name)}">${esc(t.name)}</option>`)
      .join("");
    syncSelectedMcpTool();
    outEl.textContent = JSON.stringify({ server_info: data.server_info, tools_count: data.tools_count }, null, 2);
  } else {
    titleEl.textContent = `${serverName} — Offline / Error`;
    badgeEl.className = "tag tag-red";
    badgeEl.textContent = "ERROR";
    sel.innerHTML = "";
    outEl.textContent = data.error || "Could not connect to MCP server.";
  }
}

async function loadMcpManager() {
  const listEl = document.getElementById("mcp-servers-list");
  if (!listEl) return;
  const resp = await fetch("/api/mcp/servers");
  if (!resp.ok) return;
  const data = await resp.json();
  mcpBuiltinPreset = data.builtin_preset || null;
  const servers = data.servers || {};
  const entries = Object.entries(servers);

  if (entries.length === 0) {
    listEl.innerHTML = `<div class="muted-sm">No MCP servers registered yet. Click <strong>+ Add Built-in SkillForge MCP</strong> above to test a live MCP server immediately.</div>`;
    return;
  }

  listEl.innerHTML = entries
    .map(
      ([name, cfg]) => `
      <div class="tree-row" style="padding:10px 12px;border:1px solid var(--border);margin-bottom:6px;">
        <div style="min-width:0;flex:1;">
          <strong style="color:var(--text);">${esc(name)}</strong>
          <span class="tag tag-slate" style="margin-left:6px;">${esc(cfg.loading || "lazy")}</span>
          <div class="muted-sm" style="font-family:var(--font-mono);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
            ${esc(cfg.url || [cfg.command, ...(cfg.args || [])].filter(Boolean).join(" "))}
          </div>
        </div>
        <div class="row" style="gap:6px;">
          <button type="button" class="btn btn-primary btn-xs js-mcp-inspect" data-srv="${esc(name)}">Inspect Live</button>
          <button type="button" class="btn btn-danger-ghost btn-xs js-mcp-del" data-srv="${esc(name)}">Remove</button>
        </div>
      </div>`
    )
    .join("");

  listEl.querySelectorAll(".js-mcp-inspect").forEach((b) => {
    b.addEventListener("click", () => inspectMcpServer(b.dataset.srv));
  });
  listEl.querySelectorAll(".js-mcp-del").forEach((b) => {
    b.addEventListener("click", async () => {
      await fetch(`/api/mcp/servers/${encodeURIComponent(b.dataset.srv)}`, { method: "DELETE" });
      await loadMcpManager();
    });
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("settings");
  bindArrowKeyScrolling();

  document.querySelectorAll("#settings-nav .portal-nav-btn").forEach((b) => {
    b.addEventListener("click", () => {
      switchSettingsPane(b.dataset.spane);
      if (b.dataset.spane === "mcp") loadMcpManager();
    });
  });

  document.getElementById("tier-provider").addEventListener("change", (e) => syncTierInputs(e.target.value));
  document.getElementById("btn-refresh-settings").addEventListener("click", () => {
    loadAllSettings();
    loadOllamaManager();
    loadMcpManager();
    refreshGlobalNavMeta();
  });
  document.getElementById("btn-refresh-ollama-ram").addEventListener("click", loadOllamaManager);
  document.getElementById("btn-ollama-pull").addEventListener("click", pullOllamaModel);

  document.getElementById("btn-mcp-add-builtin").addEventListener("click", async () => {
    if (!mcpBuiltinPreset) return;
    const msg = document.getElementById("mcp-srv-msg");
    const resp = await fetch("/api/mcp/servers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(mcpBuiltinPreset)
    });
    if (resp.ok) {
      msg.textContent = `Registered "${mcpBuiltinPreset.name}" — inspecting live tools...`;
      msg.style.color = "#6ee7b7";
      await loadMcpManager();
      await inspectMcpServer(mcpBuiltinPreset.name);
    }
  });

  document.getElementById("btn-mcp-save-srv").addEventListener("click", async () => {
    const msg = document.getElementById("mcp-srv-msg");
    const resp = await fetch("/api/mcp/servers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: document.getElementById("mcp-new-name").value.trim(),
        command: document.getElementById("mcp-new-cmd").value.trim(),
        args: document.getElementById("mcp-new-args").value.trim(),
        url: document.getElementById("mcp-new-url").value.trim(),
        loading: document.getElementById("mcp-new-loading").value
      })
    });
    const data = await resp.json();
    if (resp.ok && data.ok) {
      msg.textContent = `Saved MCP server "${data.server_name}".`;
      msg.style.color = "#6ee7b7";
      document.getElementById("mcp-new-name").value = "";
      document.getElementById("mcp-new-cmd").value = "";
      document.getElementById("mcp-new-args").value = "";
      document.getElementById("mcp-new-url").value = "";
      await loadMcpManager();
    } else {
      msg.textContent = data.error || "Could not save MCP server.";
      msg.style.color = "#fca5a5";
    }
  });

  document.getElementById("mcp-tool-select").addEventListener("change", syncSelectedMcpTool);
  document.getElementById("btn-mcp-call").addEventListener("click", async () => {
    if (!activeInspectedMcpServer) return;
    const toolName = document.getElementById("mcp-tool-select").value;
    const st = document.getElementById("mcp-call-status");
    const out = document.getElementById("mcp-call-output");
    let parsedArgs = {};
    try {
      parsedArgs = JSON.parse(document.getElementById("mcp-tool-args").value || "{}");
    } catch (err) {
      st.textContent = `Invalid JSON arguments: ${err.message}`;
      st.style.color = "#fca5a5";
      return;
    }
    st.textContent = `Calling ${toolName}...`;
    st.style.color = "#38bdf8";
    const resp = await fetch("/api/mcp/call", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        server_name: activeInspectedMcpServer,
        tool_name: toolName,
        arguments: parsedArgs
      })
    });
    const data = await resp.json();
    st.textContent = data.ok ? `✓ Completed in ${data.elapsed_ms} ms` : `✕ Error (${data.elapsed_ms || 0} ms)`;
    st.style.color = data.ok ? "#6ee7b7" : "#fca5a5";
    out.textContent = JSON.stringify(data.response || data, null, 2);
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

  document.getElementById("btn-save-rule")?.addEventListener("click", async () => {
    const name = document.getElementById("rule-name").value.trim();
    const scope = document.getElementById("rule-scope").value || "project";
    const content = document.getElementById("rule-content").value.trim();
    const msg = document.getElementById("rule-save-msg");
    if (!name || !content) {
      msg.textContent = "Rule slug and content are required.";
      msg.style.color = "#fca5a5";
      return;
    }
    const resp = await fetch("/api/customizations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        item_type: "rule",
        scope,
        name,
        description: name,
        content
      })
    });
    const data = await resp.json();
    if (resp.ok && data.saved) {
      msg.textContent = `Saved rule "${name}" (${scope}).`;
      msg.style.color = "#6ee7b7";
      document.getElementById("rule-name").value = "";
      document.getElementById("rule-content").value = "";
      await loadAllSettings();
    } else {
      msg.textContent = data.error || "Could not save rule.";
      msg.style.color = "#fca5a5";
    }
  });

  document.getElementById("btn-save-hook")?.addEventListener("click", async () => {
    const name = document.getElementById("hook-name").value.trim();
    const matcher = document.getElementById("hook-matcher").value.trim() || "*";
    const deny_regex = document.getElementById("hook-regex").value.trim();
    const reason = document.getElementById("hook-reason").value.trim();
    const msg = document.getElementById("hook-save-msg");
    if (!name || !deny_regex) {
      msg.textContent = "Hook name and deny regex are required.";
      msg.style.color = "#fca5a5";
      return;
    }
    const resp = await fetch("/api/hooks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        event: "PreToolUse",
        matcher,
        deny_regex,
        reason
      })
    });
    const data = await resp.json();
    if (resp.ok && data.ok) {
      msg.textContent = `Saved guardrail hook "${data.hook.name}".`;
      msg.style.color = "#6ee7b7";
      document.getElementById("hook-name").value = "";
      document.getElementById("hook-regex").value = "";
      document.getElementById("hook-reason").value = "";
      await loadAllSettings();
    } else {
      msg.textContent = data.error || "Could not save hook.";
      msg.style.color = "#fca5a5";
    }
  });

  await Promise.all([loadAllSettings(), loadOllamaManager(), loadMcpManager()]);
  if (window.location.hash === "#mcp") switchSettingsPane("mcp");
  if (window.location.hash === "#hooks") switchSettingsPane("hooks");
});
