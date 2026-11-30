/**
 * AiLabs Shared Multi-Page Chrome & Utilities
 * Renders the single sleek top navigation bar across all 7 dedicated pages.
 */

const SECURITY_SKILL_SLUGS = new Set([
  "owasp-top10-code-auditor",
  "secrets-and-credential-scanner",
  "auth-and-jwt-security-reviewer",
  "api-security-owasp-auditor",
  "crypto-hygiene-auditor",
  "threat-model-stride-architect",
  "aws-iam-least-privilege-auditor",
  "k8s-zero-trust-network-verifier",
  "terraform-iac-security-scanner",
  "dockerfile-and-container-hardener",
  "gcp-iam-and-vpcsc-auditor",
  "cicd-github-actions-hardener",
  "sbom-and-cve-dependency-triage",
  "slsa-artifact-attestation-verifier",
  "siem-log-and-ioc-hunter",
  "mitre-attack-mapper",
  "sigma-and-yara-rule-author",
  "phishing-and-email-header-analyzer",
  "incident-response-playbook-runner",
  "pcap-and-network-triage",
  "agent-skill-and-mcp-security-auditor",
  "llm-prompt-injection-redteam-tester",
  "rag-access-control-and-pii-auditor",
  "soc2-continuous-control-monitor",
  "gdpr-pii-dataflow-lineage-scanner",
  "nist-csf-and-800-53-mapper",
  "iso27001-and-cis-benchmark-auditor",
  "uar-access-group-auditor",
  "zero-standing-privilege-checker",
  "vuln-sla-and-7gate-validator",
  "compliance-master-orchestrator",
  "web-headers-and-tls-posture-auditor",
  "mobile-and-electron-security-auditor",
  "oss-license-and-supply-chain-auditor"
]);

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function isSecuritySkill(s) {
  return (
    SECURITY_SKILL_SLUGS.has(s.name) ||
    /\b(security|owasp|soc2|gdpr|nist|iso27001|siem|mitre|sigma|yara|phishing|pcap|iam|vpc|sbom|cve|slsa|prompt-injection|skilljacking|threat-model|zero-standing|vuln-sla|uar-access|crypto-hygiene|secrets)\b/i.test(
      `${s.name} ${s.description || ""}`
    )
  );
}

function renderTopNav(activePage) {
  const slot = document.getElementById("app-nav-root");
  if (!slot) return;

  const links = [
    { id: "prompt", label: "Prompting", href: "/" },
    { id: "skills", label: "Skills", href: "/skills", countId: "nav-skills-count" },
    { id: "audits", label: "Audits", href: "/audits" },
    { id: "automations", label: "Automations", href: "/automations" },
    { id: "builder", label: "Builder", href: "/builder" },
    { id: "arena", label: "Arena", href: "/arena" },
    { id: "knowledge", label: "Knowledge", href: "/knowledge" },
    { id: "guardrails", label: "Guardrails", href: "/guardrails" },
    { id: "railtester", label: "RailTester", href: "/railtester" },
    { id: "workspace", label: "Workspace", href: "/workspace" },
    { id: "docs", label: "Docs", href: "/docs" },
    { id: "settings", label: "Settings", href: "/settings" }
  ];

  slot.innerHTML = `
    <header class="app-nav">
      <a href="/" class="nav-brand">
        <span class="nav-logo">AL</span>
        <span class="nav-brand-name">AiLabs</span>
      </a>

      <nav class="nav-links" aria-label="Primary Navigation">
        ${links
          .map(
            (l) => `
          <a href="${l.href}" class="nav-link ${l.id === activePage ? "active" : ""}">
            ${l.label}
            ${l.countId ? `<span id="${l.countId}" class="nav-count"></span>` : ""}
          </a>`
          )
          .join("")}
      </nav>

      <div class="nav-right">
        <a href="/settings" class="status-pill" id="nav-provider-pill" title="Configure AI Providers &amp; Local Ollama">
          <span class="status-dot" id="nav-status-dot"></span>
          <span id="nav-status-label">Checking...</span>
        </a>
        <a href="http://localhost:5000" class="btn btn-ghost btn-xs" title="Return to Run Nexus (:5000)">Run Nexus ↗</a>
      </div>
    </header>`;

  refreshGlobalNavMeta();
}

async function refreshGlobalNavMeta() {
  try {
    const [hResp, cResp] = await Promise.all([fetch("/api/health"), fetch("/api/customizations")]);
    if (hResp.ok) {
      const h = await hResp.json();
      const dot = document.getElementById("nav-status-dot");
      const lbl = document.getElementById("nav-status-label");
      if (dot && lbl) {
        const isOnline = h.active_provider === "ollama" ? Boolean(h.ollama_connected) : true;
        dot.className = `status-dot ${isOnline ? "online" : "offline"}`;
        lbl.textContent =
          h.active_provider === "ollama"
            ? h.ollama_connected
              ? `Ollama (${(h.ollama_models || []).length})`
              : "Ollama Offline"
            : h.active_provider.toUpperCase();
      }
    }
    if (cResp.ok) {
      const c = await cResp.json();
      const cnt = document.getElementById("nav-skills-count");
      if (cnt) cnt.textContent = String((c.skills || []).length);
    }
  } catch (_) {
    // Non-blocking status indicator
  }
}

// Delegated one-click Copy and ▶ Run buttons for code blocks rendered across the app
document.addEventListener("click", async (e) => {
  const copyBtn = e.target.closest(".code-copy-btn");
  if (copyBtn) {
    const wrap = copyBtn.closest(".code-block-wrap");
    const pre = wrap?.querySelector("pre");
    if (!pre) return;
    try {
      await navigator.clipboard.writeText(pre.innerText || pre.textContent || "");
      const orig = copyBtn.textContent;
      copyBtn.textContent = "Copied";
      setTimeout(() => { copyBtn.textContent = orig; }, 1600);
    } catch (_) {}
    return;
  }

  const runBtn = e.target.closest(".code-run-btn");
  if (runBtn) {
    const wrap = runBtn.closest(".code-block-wrap");
    const pre = wrap?.querySelector("pre");
    if (!pre) return;
    const lang = runBtn.dataset.lang || "python";
    const code = pre.innerText || pre.textContent || "";
    runBtn.disabled = true;
    const origTxt = runBtn.textContent;
    runBtn.textContent = "Running...";

    let tray = wrap.querySelector(".code-run-output");
    if (!tray) {
      tray = document.createElement("div");
      tray.className = "code-run-output";
      wrap.appendChild(tray);
    }
    tray.innerHTML = `<div class="muted-sm">Executing ${esc(lang)} snippet...</div>`;

    try {
      const resp = await fetch("/api/code/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language: lang, code })
      });
      const data = await resp.json();
      const ok = Boolean(data.ok);
      const outTxt = [data.stdout, data.stderr, data.error].filter(Boolean).join("\n").trim() || "(no output)";
      tray.innerHTML = `
        <div class="code-run-meta">
          <span style="color:${ok ? "#6ee7b7" : "#fca5a5"};font-weight:700;">
            ${ok ? "✓ Exit 0" : `✕ Exit ${data.exit_code ?? "ERR"}`}
          </span>
          <span class="muted-sm">${data.elapsed_ms ?? 0} ms</span>
        </div>
        <div>${esc(outTxt)}</div>`;
    } catch (err) {
      tray.innerHTML = `<div style="color:#fca5a5;">Execution failed: ${esc(String(err))}</div>`;
    } finally {
      runBtn.disabled = false;
      runBtn.textContent = origTxt;
    }
  }
});

const RUNNABLE_CODE_LANGS = new Set(["python", "py", "python3", "bash", "sh", "shell"]);

function renderRichMarkdown(md) {
  if (!md) return "";
  let html = esc(md);

  // Diff blocks with copy button
  html = html.replace(/```diff\n([\s\S]*?)```/g, (_, diffBody) => {
    const colored = diffBody
      .split("\n")
      .map((ln) => {
        if (ln.startsWith("+")) return `<span style="color:#6ee7b7;">${ln}</span>`;
        if (ln.startsWith("-")) return `<span style="color:#fca5a5;">${ln}</span>`;
        return ln;
      })
      .join("\n");
    return `<div class="code-block-wrap"><div class="code-block-bar"><span>diff</span><button type="button" class="code-copy-btn">Copy</button></div><pre class="code-block">${colored}</pre></div>`;
  });

  // Generic code blocks with Copy + optional ▶ Run button for Python & Bash/Shell
  html = html.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const lbl = lang || "code";
    const norm = lbl.toLowerCase();
    const runHtml = RUNNABLE_CODE_LANGS.has(norm)
      ? `<button type="button" class="code-run-btn" data-lang="${esc(norm)}" title="Execute this ${esc(lbl)} snippet in local sandbox">▶ Run</button>`
      : "";
    return `<div class="code-block-wrap"><div class="code-block-bar"><span>${lbl}</span><div class="code-bar-actions">${runHtml}<button type="button" class="code-copy-btn">Copy</button></div></div><pre class="code-block">${code}</pre></div>`;
  });

  // GitHub Alerts
  html = html.replace(/^&gt;\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\n((?:&gt;.*(?:\n|$))+)/gm, (_, kind, body) => {
    const cleanBody = body.replace(/^&gt;\s?/gm, "");
    const borderCol = kind === "WARNING" || kind === "CAUTION" ? "#f59e0b" : "#6366f1";
    return `<div class="think-panel" style="border-left-color:${borderCol};color:#e2e8f0;"><strong>${kind}</strong><div style="white-space:pre-wrap;margin-top:4px;">${cleanBody}</div></div>`;
  });

  // Embedded local images
  html = html.replace(/!\[([^\]]*)\]\((\/[^)]+)\)/g, (_, cap, p) => {
    return `<figure style="margin:10px 0;"><img src="/api/artifacts/media?path=${encodeURIComponent(p)}" alt="${cap}" style="max-width:100%;border-radius:8px;border:1px solid #1e293b;"/><figcaption class="muted-sm">${cap}</figcaption></figure>`;
  });

  // Clickable file:// links -> navigate cleanly to /workspace?file=...
  html = html.replace(/\[([^\]]+)\]\(file:\/\/([^)#]+)(?:#L(\d+)(?:-L?\d+)?)?\)/g, (_, label, fpath, lineNo) => {
    const href = `/workspace?file=${encodeURIComponent(fpath)}&line=${encodeURIComponent(lineNo || "1")}`;
    return `<a href="${href}" style="color:#38bdf8;text-decoration:underline;">${label}</a>`;
  });

  // External https:// / http:// citations
  html = html.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, (_, label, href) => {
    return `<a href="${href}" target="_blank" rel="noopener noreferrer" style="color:#6ee7b7;text-decoration:underline;">${label} ↗</a>`;
  });

  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  return `<div style="white-space:pre-wrap;">${html}</div>`;
}

function bindArrowKeyScrolling(getTargetFn) {
  document.addEventListener("keydown", (e) => {
    const tag = (document.activeElement?.tagName || "").toUpperCase();
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    if (!["ArrowDown", "ArrowUp", "PageDown", "PageUp", "Home", "End"].includes(e.key)) return;
    const target = getTargetFn ? getTargetFn() : document.scrollingElement || document.documentElement;
    if (!target) return;
    const step = e.key === "PageDown" || e.key === "PageUp" ? Math.max(280, window.innerHeight * 0.75) : 90;
    if (e.key === "ArrowDown" || e.key === "PageDown") {
      target.scrollBy({ top: step, behavior: "smooth" });
      e.preventDefault();
    } else if (e.key === "ArrowUp" || e.key === "PageUp") {
      target.scrollBy({ top: -step, behavior: "smooth" });
      e.preventDefault();
    } else if (e.key === "Home") {
      target.scrollTo({ top: 0, behavior: "smooth" });
      e.preventDefault();
    } else if (e.key === "End") {
      target.scrollTo({ top: target.scrollHeight, behavior: "smooth" });
      e.preventDefault();
    }
  });
}

function createModelPreloader({ bannerId, labelId, timerId, fillId, actionBtnIds = [] }) {
  let seq = 0;
  let tickTimer = null;
  let hideTimer = null;

  function setDisabled(flag) {
    actionBtnIds.forEach((id) => {
      const b = document.getElementById(id);
      if (b) b.disabled = flag;
    });
  }

  return async function preload(provider, modelOrTier) {
    const banner = document.getElementById(bannerId);
    const label = document.getElementById(labelId);
    const timerEl = document.getElementById(timerId);
    const fill = document.getElementById(fillId);
    if (!banner || !label || !fill) return null;

    const mySeq = ++seq;
    if (tickTimer) clearInterval(tickTimer);
    if (hideTimer) clearTimeout(hideTimer);

    const startedAt = Date.now();
    let pct = 12;
    banner.classList.add("visible");
    fill.className = "model-progress-fill";
    fill.style.width = `${pct}%`;
    label.textContent = `Loading ${modelOrTier} (${provider}) into memory...`;
    if (timerEl) timerEl.textContent = "0.0s";
    setDisabled(true);

    tickTimer = setInterval(() => {
      if (mySeq !== seq) return;
      const sec = ((Date.now() - startedAt) / 1000).toFixed(1);
      pct = Math.min(90, pct + (pct < 55 ? 6 : pct < 78 ? 2.5 : 0.7));
      fill.style.width = `${pct.toFixed(1)}%`;
      if (timerEl) timerEl.textContent = `${sec}s`;
    }, 250);

    try {
      const resp = await fetch("/api/providers/preload", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, model: modelOrTier })
      });
      const data = await resp.json();
      if (mySeq !== seq) return data;

      clearInterval(tickTimer);
      tickTimer = null;
      fill.style.width = "100%";

      if (data.ok) {
        fill.classList.add("done");
        label.textContent = `✓ ${data.message || `${data.model} ready`}`;
        if (timerEl) timerEl.textContent = data.already_loaded ? "In RAM" : `${((data.elapsed_ms || 0) / 1000).toFixed(1)}s`;
        hideTimer = setTimeout(() => {
          if (mySeq === seq) banner.classList.remove("visible");
        }, 3800);
      } else {
        fill.classList.add("error");
        label.textContent = data.message || `Could not load ${modelOrTier}`;
        if (timerEl) timerEl.textContent = "Notice";
      }
      refreshGlobalNavMeta();
      return data;
    } catch (err) {
      if (mySeq !== seq) return null;
      clearInterval(tickTimer);
      tickTimer = null;
      fill.style.width = "100%";
      fill.classList.add("error");
      label.textContent = `Model load failed: ${err}`;
      if (timerEl) timerEl.textContent = "Error";
      return null;
    } finally {
      if (mySeq === seq) setDisabled(false);
    }
  };
}
