/**
 * AiLabs — RailTester Controller (/railtester)
 * Iterative Request -> Craft a Prompt (Live SSE Progress Bar) -> Thumbs Up (Save) / Thumbs Down (Craft New Prompt)
 */

let rtModelHouse = null;
let rtSavedItems = [];
let rtBusy = false;
let rtPreloadModel = null;
let rtAbortController = null;

const RT_MAX_WORDS = 100;

const rtProgress = {
  timer: null,
  hideTimer: null,
  startedAt: 0,
  lastTokenAt: 0,
  pct: 0,
  words: 0,
  targetWords: 80,
  receivingTokens: false,
  passNo: 1,
  strategyLabel: "",
  provider: "",
  model: ""
};

const rtCycle = {
  active: false,
  request: "",
  useCase: "",
  attempt: 0,
  prompt: "",
  thinking: "",
  provider: "",
  model: "",
  strategy: "",
  strategyLabel: "",
  depth: "detailed",
  wordCount: 0,
  autoRefined: false,
  elapsedMs: 0,
  temperature: 0.6,
  rejectedAttempts: []
};

function countWords(txt) {
  return String(txt || "").trim().split(/\s+/).filter(Boolean).length;
}

function updateWordCounter(text) {
  const badge = document.getElementById("rt-word-counter");
  if (!badge) return;
  const n = countWords(text);
  badge.textContent = `${n} / ${RT_MAX_WORDS} words`;
  badge.className = n > RT_MAX_WORDS ? "tag tag-red" : n > 0 ? "tag tag-emerald" : "tag tag-slate";
}

function setRtStatus(msg, color) {
  const el = document.getElementById("rt-status");
  if (!el) return;
  el.textContent = msg || "";
  el.style.color = color || "var(--muted)";
}

function _renderProgressMetrics() {
  const sec = Math.max(0, (Date.now() - rtProgress.startedAt) / 1000);
  const metricsEl = document.getElementById("rt-progress-metrics");
  const pctEl = document.getElementById("rt-progress-pct");
  const fillEl = document.getElementById("rt-progress-fill");
  const detailEl = document.getElementById("rt-progress-detail");

  if (rtProgress.receivingTokens) {
    const tokenPct = Math.min(95, 28 + Math.round((rtProgress.words / Math.max(25, rtProgress.targetWords)) * 67));
    rtProgress.pct = Math.max(rtProgress.pct, tokenPct);
    const rate = sec > 0.3 ? (rtProgress.words / sec).toFixed(1) : "0.0";
    const quietSec = (Date.now() - rtProgress.lastTokenAt) / 1000;
    if (metricsEl) metricsEl.textContent = `${sec.toFixed(1)}s · ${rtProgress.words} / ${RT_MAX_WORDS}w · ${rate} w/s`;
    if (detailEl) {
      detailEl.textContent =
        quietSec > 6
          ? `Pass ${rtProgress.passNo} · Waiting on next token (${quietSec.toFixed(0)}s pause)...`
          : `Pass ${rtProgress.passNo} · Streaming live tokens from ${rtProgress.provider} / ${rtProgress.model}`;
    }
  } else {
    // Smooth creeping bar during model warm-up / prefill or non-streaming cloud API call
    const cap = rtProgress.provider === "ollama" ? 48 : 88;
    const step = rtProgress.pct < 25 ? 0.9 : rtProgress.pct < 45 ? 0.35 : 0.14;
    rtProgress.pct = Math.min(cap, rtProgress.pct + step);
    if (metricsEl) metricsEl.textContent = `${sec.toFixed(1)}s · waiting for tokens`;
    if (detailEl && sec >= 18) {
      detailEl.textContent = `Pass ${rtProgress.passNo} · Still running model prefill on ${rtProgress.model} (not frozen — click Cancel anytime)`;
    }
  }

  const shownPct = Math.min(99, Math.max(4, Math.round(rtProgress.pct)));
  if (pctEl) pctEl.textContent = `${shownPct}%`;
  if (fillEl) fillEl.style.width = `${shownPct}%`;
}

function startCraftProgress({ attempt, provider, model, isRetry, targetWords }) {
  if (rtProgress.timer) clearInterval(rtProgress.timer);
  if (rtProgress.hideTimer) clearTimeout(rtProgress.hideTimer);

  rtProgress.startedAt = Date.now();
  rtProgress.lastTokenAt = 0;
  rtProgress.pct = 8;
  rtProgress.words = 0;
  rtProgress.targetWords = targetWords || 80;
  rtProgress.receivingTokens = false;
  rtProgress.passNo = 1;
  rtProgress.provider = provider;
  rtProgress.model = model;
  rtProgress.strategyLabel = "";

  const card = document.getElementById("rt-craft-progress");
  const label = document.getElementById("rt-progress-label");
  const detail = document.getElementById("rt-progress-detail");
  const pctEl = document.getElementById("rt-progress-pct");
  const fill = document.getElementById("rt-progress-fill");
  const metrics = document.getElementById("rt-progress-metrics");
  const cancelBtn = document.getElementById("btn-rt-cancel");

  if (card) card.className = "rt-progress-card visible";
  if (fill) {
    fill.className = "rt-progress-fill";
    fill.style.width = "8%";
  }
  if (pctEl) {
    pctEl.className = "tag tag-cyan";
    pctEl.textContent = "8%";
  }
  if (label) {
    label.textContent = isRetry
      ? `Crafting fresh Attempt #${attempt} with ${provider} / ${model}...`
      : `Crafting Attempt #${attempt} with ${provider} / ${model}...`;
  }
  if (detail) {
    detail.textContent =
      provider === "ollama"
        ? `Connecting to local Ollama & running prompt prefill for ${model}...`
        : `Sending prompt-crafting request to ${provider.toUpperCase()} (${model})...`;
  }
  if (metrics) metrics.textContent = `0.0s · 0 / ${RT_MAX_WORDS}w`;
  if (cancelBtn) cancelBtn.style.display = "inline-flex";

  rtProgress.timer = setInterval(_renderProgressMetrics, 150);
}

function finishCraftProgress({ ok, cancelled = false, labelText, detailText, elapsedMs, words }) {
  if (rtProgress.timer) {
    clearInterval(rtProgress.timer);
    rtProgress.timer = null;
  }

  const card = document.getElementById("rt-craft-progress");
  const label = document.getElementById("rt-progress-label");
  const detail = document.getElementById("rt-progress-detail");
  const pctEl = document.getElementById("rt-progress-pct");
  const fill = document.getElementById("rt-progress-fill");
  const metrics = document.getElementById("rt-progress-metrics");
  const cancelBtn = document.getElementById("btn-rt-cancel");

  if (cancelBtn) cancelBtn.style.display = "none";
  const secStr = ((elapsedMs != null ? elapsedMs : Date.now() - rtProgress.startedAt) / 1000).toFixed(1);

  if (ok) {
    if (card) card.className = "rt-progress-card visible done";
    if (fill) {
      fill.className = "rt-progress-fill done";
      fill.style.width = "100%";
    }
    if (pctEl) {
      pctEl.className = "tag tag-emerald";
      pctEl.textContent = "100%";
    }
    if (label) label.textContent = labelText || "Prompt crafted!";
    if (detail) detail.textContent = detailText || "Ready for your 👍 or 👎 review below.";
    if (metrics) metrics.textContent = `${secStr}s · ${words || rtProgress.words} / ${RT_MAX_WORDS} words`;

    rtProgress.hideTimer = setTimeout(() => {
      if (!rtBusy && card) card.classList.remove("visible");
    }, 5000);
  } else {
    if (card) card.className = "rt-progress-card visible error";
    if (fill) {
      fill.className = "rt-progress-fill error";
      fill.style.width = "100%";
    }
    if (pctEl) {
      pctEl.className = "tag tag-red";
      pctEl.textContent = cancelled ? "Cancelled" : "Failed";
    }
    if (label) label.textContent = labelText || (cancelled ? "Prompt crafting cancelled." : "Prompt crafting failed.");
    if (detail) detail.textContent = detailText || "";
    if (metrics) metrics.textContent = `${secStr}s`;
  }
}

function updateProviderBadge() {
  const badge = document.getElementById("rt-provider-badge");
  const prov = document.getElementById("rt-provider").value;
  if (!badge || !rtModelHouse || !rtModelHouse.providers[prov]) return;
  const info = rtModelHouse.providers[prov];
  const isOpen = prov === "ollama";
  if (info.configured) {
    badge.className = "tag tag-emerald";
    badge.textContent = isOpen
      ? `Open Source · Ollama Online (${(info.available_models || []).length})`
      : `Closed Source · ${prov.toUpperCase()} Ready`;
  } else {
    badge.className = "tag tag-red";
    badge.textContent = isOpen
      ? "Ollama Offline"
      : `${prov.toUpperCase()} API Key Needed`;
  }
}

function populateRtModels(preferredModel) {
  const prov = document.getElementById("rt-provider").value;
  const sel = document.getElementById("rt-model");
  if (!rtModelHouse || !rtModelHouse.providers[prov]) return;
  const p = rtModelHouse.providers[prov];
  const tiers = p.tiers || {};
  const tierOpts = [
    `<option value="pro">pro (${esc(tiers.pro || "")})</option>`,
    `<option value="flash">flash (${esc(tiers.flash || "")})</option>`,
    `<option value="flash_lite">flash_lite (${esc(tiers.flash_lite || "")})</option>`
  ];
  const explicitOpts = (p.available_models || []).map(
    (m) => `<option value="${esc(m)}">${esc(m)}</option>`
  );
  sel.innerHTML = `<optgroup label="Tiers">${tierOpts.join("")}</optgroup><optgroup label="Models">${explicitOpts.join("")}</optgroup>`;
  if (preferredModel && Array.from(sel.options).some((o) => o.value === preferredModel)) {
    sel.value = preferredModel;
  } else {
    sel.value = "pro";
  }
  updateProviderBadge();
}

async function loadProviders(preserveSelection = false) {
  const prevProv = document.getElementById("rt-provider").value;
  const prevModel = document.getElementById("rt-model").value;
  try {
    const resp = await fetch("/api/providers");
    if (!resp.ok) return;
    rtModelHouse = await resp.json();
    const provSel = document.getElementById("rt-provider");
    if (preserveSelection && prevProv) {
      provSel.value = prevProv;
      populateRtModels(prevModel);
    } else {
      const savedProv = window.localStorage.getItem("ailabs_rt_provider");
      const savedModel = window.localStorage.getItem("ailabs_rt_model");
      const defaultProv = savedProv && rtModelHouse.providers[savedProv]
        ? savedProv
        : (rtModelHouse.active_provider || "ollama");
      provSel.value = defaultProv;
      populateRtModels(savedModel || "pro");
    }
  } catch (err) {
    setRtStatus(`Could not load model list: ${err}`, "#fca5a5");
  }
}

function setBusyState(busy, modeLabel) {
  rtBusy = busy;
  const craftBtn = document.getElementById("btn-rt-craft");
  const upBtn = document.getElementById("btn-rt-thumbs-up");
  const downBtn = document.getElementById("btn-rt-thumbs-down");
  const resetBtn = document.getElementById("btn-rt-reset");
  if (craftBtn) {
    craftBtn.disabled = busy;
    craftBtn.textContent = busy && modeLabel === "craft" ? "Crafting..." : "Craft a Prompt";
  }
  if (upBtn) {
    upBtn.disabled = busy;
    upBtn.textContent = busy && modeLabel === "approve" ? "Saving..." : "👍 Thumbs Up — Save Pair";
  }
  if (downBtn) {
    downBtn.disabled = busy;
    downBtn.textContent = busy && modeLabel === "retry" ? "Crafting New Prompt..." : "👎 Thumbs Down — Craft New Prompt";
  }
  if (resetBtn) resetBtn.disabled = busy;
}

function renderActiveCycle() {
  const card = document.getElementById("rt-candidate-card");
  const pill = document.getElementById("rt-cycle-pill");
  const resetBtn = document.getElementById("btn-rt-reset");
  const rejWrap = document.getElementById("rt-rejected-wrap");
  const rejSum = document.getElementById("rt-rejected-summary");
  const rejList = document.getElementById("rt-rejected-list");

  if (!rtCycle.active) {
    card.style.display = "none";
    resetBtn.style.display = "none";
    pill.className = "tag tag-slate";
    pill.textContent = "Idle";
    return;
  }

  card.style.display = "block";
  resetBtn.style.display = "inline-flex";
  pill.className = "tag tag-indigo";
  pill.textContent = `Active Cycle · Attempt #${rtCycle.attempt}`;

  document.getElementById("rt-attempt-badge").textContent = `Attempt #${rtCycle.attempt}`;
  const stratBadge = document.getElementById("rt-strategy-badge");
  if (stratBadge) {
    stratBadge.textContent = rtCycle.strategyLabel || rtCycle.strategy || "Auto";
    stratBadge.style.display = stratBadge.textContent ? "inline-flex" : "none";
  }
  document.getElementById("rt-meta-badge").textContent =
    `${rtCycle.provider} / ${rtCycle.model} · ${rtCycle.wordCount || 0} / ${RT_MAX_WORDS}w · ${rtCycle.elapsedMs} ms`;
  document.getElementById("rt-crafted-prompt").value = rtCycle.prompt || "";
  updateWordCounter(rtCycle.prompt || "");

  const thinkWrap = document.getElementById("rt-thinking-wrap");
  const thinkBody = document.getElementById("rt-thinking-body");
  if (rtCycle.thinking) {
    thinkWrap.style.display = "block";
    thinkBody.textContent = rtCycle.thinking;
  } else {
    thinkWrap.style.display = "none";
    thinkBody.textContent = "";
  }

  const rejected = rtCycle.rejectedAttempts || [];
  if (rejected.length > 0) {
    rejWrap.style.display = "block";
    rejSum.textContent = `Previous Rejected Attempts (${rejected.length})`;
    rejList.innerHTML = rejected
      .slice()
      .reverse()
      .map(
        (r) => `
      <div class="rt-rejected-item">
        <div class="row-between" style="margin-bottom:4px;flex-wrap:wrap;">
          <strong style="font-size:0.78rem;color:#fca5a5;">👎 Attempt #${r.attempt}${r.strategyLabel ? ` · ${esc(r.strategyLabel)}` : ""}</strong>
          <span class="muted-sm">${esc(r.provider)} / ${esc(r.model)}</span>
        </div>
        ${r.feedback ? `<div class="muted-sm" style="margin-bottom:6px;color:#fcd34d;">Note: ${esc(r.feedback)}</div>` : ""}
        <div style="font-family:var(--font-mono);font-size:0.77rem;white-space:pre-wrap;color:var(--text-secondary);">${esc(r.prompt)}</div>
      </div>`
      )
      .join("");
  } else {
    rejWrap.style.display = "none";
    rejList.innerHTML = "";
  }
}

function resetCycle(clearRequest = false) {
  rtCycle.active = false;
  rtCycle.request = "";
  rtCycle.useCase = "";
  rtCycle.attempt = 0;
  rtCycle.prompt = "";
  rtCycle.thinking = "";
  rtCycle.provider = "";
  rtCycle.model = "";
  rtCycle.strategy = "";
  rtCycle.strategyLabel = "";
  rtCycle.wordCount = 0;
  rtCycle.autoRefined = false;
  rtCycle.elapsedMs = 0;
  rtCycle.rejectedAttempts = [];
  document.getElementById("rt-feedback").value = "";
  if (clearRequest) {
    document.getElementById("rt-request").value = "";
    document.getElementById("rt-usecase").value = "";
  }
  updateWordCounter("");
  renderActiveCycle();
}

function _applyCraftSuccess(data, fallbackRequest, fallbackUseCase, fallbackProv, fallbackModel, fallbackStrat, fallbackDepth, nextAttempt) {
  rtCycle.active = true;
  rtCycle.request = data.request || fallbackRequest;
  rtCycle.useCase = data.use_case || fallbackUseCase;
  rtCycle.attempt = data.attempt || nextAttempt;
  rtCycle.prompt = data.prompt || "";
  rtCycle.thinking = data.thinking || "";
  rtCycle.provider = data.provider || fallbackProv;
  rtCycle.model = data.model || fallbackModel;
  rtCycle.strategy = data.strategy || fallbackStrat;
  rtCycle.strategyLabel = data.strategy_label || rtCycle.strategy;
  rtCycle.depth = data.depth || fallbackDepth;
  rtCycle.wordCount = data.word_count || countWords(rtCycle.prompt);
  rtCycle.autoRefined = Boolean(data.auto_refined);
  rtCycle.elapsedMs = data.elapsed_ms || 0;
  rtCycle.temperature = data.temperature ?? 0.6;

  renderActiveCycle();
  const refinedNote = rtCycle.autoRefined ? " · auto-refined" : "";
  setRtStatus(
    `Attempt #${rtCycle.attempt} ready via ${rtCycle.strategyLabel} (${rtCycle.wordCount} / ${RT_MAX_WORDS} words, ${rtCycle.elapsedMs} ms${refinedNote}). Give 👍 to save or 👎 to craft a new one.`,
    "#6ee7b7"
  );
  finishCraftProgress({
    ok: true,
    labelText: `✓ Crafted Attempt #${rtCycle.attempt} (${rtCycle.strategyLabel})`,
    detailText: rtCycle.autoRefined
      ? "Auto-refined on Pass 2 to enforce ≤100 words and avoid echo."
      : "Prompt ready for 👍 Save or 👎 Craft New Prompt.",
    elapsedMs: rtCycle.elapsedMs,
    words: rtCycle.wordCount
  });
}

async function runCraftRequest({ isRetry = false, feedback = "" } = {}) {
  const reqEl = document.getElementById("rt-request");
  const ucEl = document.getElementById("rt-usecase");
  const requestText = isRetry ? rtCycle.request : reqEl.value.trim();
  const useCaseText = isRetry ? rtCycle.useCase : ucEl.value.trim();

  if (!requestText) {
    setRtStatus("Please enter a request first.", "#fca5a5");
    reqEl.focus();
    return;
  }

  const provider = document.getElementById("rt-provider").value;
  const model = document.getElementById("rt-model").value;
  const strategy = document.getElementById("rt-strategy")?.value || "auto";
  const depth = document.getElementById("rt-depth")?.value || "detailed";
  const nextAttempt = isRetry ? rtCycle.rejectedAttempts.length + 1 : 1;
  const targetWords = depth === "standard" ? 55 : depth === "comprehensive" ? 95 : 80;

  if (!isRetry) {
    rtCycle.request = requestText;
    rtCycle.useCase = useCaseText;
    rtCycle.rejectedAttempts = [];
    document.getElementById("rt-feedback").value = "";
  }

  if (rtAbortController) {
    try { rtAbortController.abort(); } catch (_) {}
  }
  rtAbortController = new AbortController();

  setBusyState(true, isRetry ? "retry" : "craft");
  startCraftProgress({ attempt: nextAttempt, provider, model, isRetry, targetWords });
  setRtStatus(
    isRetry
      ? `👎 Rejected Attempt #${nextAttempt - 1}. Rotating strategy & crafting fresh Attempt #${nextAttempt}...`
      : `Crafting sophisticated prompt (≤${RT_MAX_WORDS} words) with ${provider} / ${model}...`,
    "#38bdf8"
  );

  let streamText = "";
  let finalData = null;
  let streamError = "";

  try {
    const resp = await fetch("/api/railtester/craft-stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: rtAbortController.signal,
      body: JSON.stringify({
        request: requestText,
        use_case: useCaseText,
        provider,
        model,
        strategy,
        depth,
        attempt: nextAttempt,
        feedback,
        previous_attempts: rtCycle.rejectedAttempts
      })
    });

    if (!resp.ok || !resp.body) {
      const errTxt = await resp.text().catch(() => "Stream connection failed");
      throw new Error(errTxt || `HTTP ${resp.status}`);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let sseBuf = "";

    const handleEvent = (ev) => {
      if (!ev || !ev.type) return;
      const labelEl = document.getElementById("rt-progress-label");
      const detailEl = document.getElementById("rt-progress-detail");

      if (ev.type === "start") {
        rtProgress.strategyLabel = ev.strategy_label || "";
        rtProgress.provider = ev.provider || provider;
        rtProgress.model = ev.model || model;
        rtProgress.targetWords = ev.target_words || targetWords;
        if (labelEl) {
          labelEl.textContent = `Attempt #${ev.attempt || nextAttempt} · ${ev.strategy_label || "Crafting"} (${rtProgress.model})`;
        }
        return;
      }

      if (ev.type === "stage") {
        rtProgress.passNo = ev.pass || 1;
        if (detailEl && ev.message) detailEl.textContent = ev.message;
        return;
      }

      if (ev.type === "refining") {
        rtProgress.passNo = ev.pass || 2;
        rtProgress.receivingTokens = false;
        rtProgress.words = 0;
        streamText = "";
        updateWordCounter("");
        rtProgress.pct = Math.max(rtProgress.pct, 42);
        if (labelEl) {
          labelEl.textContent = `Auto-refining Attempt #${nextAttempt} (Pass 2) — tightening to ≤${RT_MAX_WORDS} words...`;
        }
        if (detailEl) {
          detailEl.textContent = ev.reason || "Pass 1 failed quality/length check; generating a refined rewrite.";
        }
        return;
      }

      if (ev.type === "token") {
        if (!rtProgress.receivingTokens) {
          rtProgress.receivingTokens = true;
          // Show candidate card live as tokens start arriving so user sees real text streaming
          const card = document.getElementById("rt-candidate-card");
          if (card) card.style.display = "block";
          document.getElementById("rt-attempt-badge").textContent = `Attempt #${nextAttempt}`;
          const stratBadge = document.getElementById("rt-strategy-badge");
          if (stratBadge && rtProgress.strategyLabel) {
            stratBadge.textContent = rtProgress.strategyLabel;
            stratBadge.style.display = "inline-flex";
          }
          document.getElementById("rt-meta-badge").textContent =
            `${rtProgress.provider} / ${rtProgress.model} · streaming...`;
        }
        rtProgress.lastTokenAt = Date.now();
        rtProgress.words = ev.words || rtProgress.words;
        streamText += ev.delta || "";
        const promptBox = document.getElementById("rt-crafted-prompt");
        if (promptBox) {
          promptBox.value = streamText;
          promptBox.scrollTop = promptBox.scrollHeight;
        }
        updateWordCounter(streamText);
        _renderProgressMetrics();
        return;
      }

      if (ev.type === "done" && ev.result) {
        finalData = ev.result;
        return;
      }

      if (ev.type === "error") {
        streamError = ev.error || ev.result?.error || "Prompt crafting failed.";
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      sseBuf += decoder.decode(value, { stream: true });
      const frames = sseBuf.split("\n\n");
      sseBuf = frames.pop() || "";
      for (const frame of frames) {
        const line = frame.split("\n").find((ln) => ln.startsWith("data:"));
        if (!line) continue;
        try {
          handleEvent(JSON.parse(line.slice(5).trim()));
        } catch (_) {}
      }
    }

    if (sseBuf.trim().startsWith("data:")) {
      try {
        handleEvent(JSON.parse(sseBuf.trim().slice(5).trim()));
      } catch (_) {}
    }

    if (streamError) {
      setRtStatus(streamError, "#fca5a5");
      finishCraftProgress({ ok: false, labelText: "Prompt crafting failed.", detailText: streamError });
      return;
    }

    if (!finalData || !finalData.ok) {
      const msg = finalData?.error || "No crafted prompt received.";
      setRtStatus(msg, "#fca5a5");
      finishCraftProgress({ ok: false, labelText: "Prompt crafting failed.", detailText: msg });
      return;
    }

    _applyCraftSuccess(finalData, requestText, useCaseText, provider, model, strategy, depth, nextAttempt);
  } catch (err) {
    if (err && err.name === "AbortError") {
      setRtStatus("Crafting cancelled. You can adjust the model/strategy or try again.", "#fcd34d");
      finishCraftProgress({
        ok: false,
        cancelled: true,
        labelText: "Crafting cancelled by user.",
        detailText: "Switch models or click Craft a Prompt whenever you are ready."
      });
    } else {
      const msg = `Error crafting prompt: ${err}`;
      setRtStatus(msg, "#fca5a5");
      finishCraftProgress({ ok: false, labelText: "Prompt crafting error.", detailText: String(err) });
    }
  } finally {
    rtAbortController = null;
    setBusyState(false);
  }
}

async function handleThumbsUp() {
  if (rtBusy || !rtCycle.active) return;
  const finalPrompt = document.getElementById("rt-crafted-prompt").value.trim();
  if (!finalPrompt) {
    setRtStatus("Prompt cannot be empty when saving.", "#fca5a5");
    return;
  }
  const wc = countWords(finalPrompt);
  if (wc > RT_MAX_WORDS) {
    setRtStatus(`Prompt is ${wc} words (max ${RT_MAX_WORDS} words). Trim it to ${RT_MAX_WORDS} words or fewer before saving.`, "#fca5a5");
    return;
  }

  setBusyState(true, "approve");
  setRtStatus("Saving approved request & prompt pair...", "#38bdf8");

  try {
    const resp = await fetch("/api/railtester/approve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        request: rtCycle.request,
        use_case: rtCycle.useCase,
        prompt: finalPrompt,
        provider: rtCycle.provider,
        model: rtCycle.model,
        strategy: rtCycle.strategy,
        strategy_label: rtCycle.strategyLabel,
        depth: rtCycle.depth,
        attempts: rtCycle.attempt,
        rejected_attempts: rtCycle.rejectedAttempts
      })
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      setRtStatus(data.error || "Failed to save prompt.", "#fca5a5");
      return;
    }

    const approvedAttempt = rtCycle.attempt;
    rtSavedItems = data.saved || [];
    renderSavedLibrary();
    resetCycle(false);
    setRtStatus(
      `👍 Saved! Approved on Attempt #${approvedAttempt} and added to your Saved Prompts Library.`,
      "#6ee7b7"
    );
  } catch (err) {
    setRtStatus(`Save failed: ${err}`, "#fca5a5");
  } finally {
    setBusyState(false);
  }
}

async function handleThumbsDown() {
  if (rtBusy || !rtCycle.active) return;
  const currentPrompt = document.getElementById("rt-crafted-prompt").value.trim() || rtCycle.prompt;
  const fbInput = document.getElementById("rt-feedback");
  const feedback = fbInput.value.trim();

  rtCycle.rejectedAttempts.push({
    attempt: rtCycle.attempt,
    prompt: currentPrompt,
    feedback,
    provider: rtCycle.provider,
    model: rtCycle.model,
    strategy: rtCycle.strategy,
    strategyLabel: rtCycle.strategyLabel
  });
  fbInput.value = "";
  renderActiveCycle();

  await runCraftRequest({ isRetry: true, feedback });
}

function renderSavedLibrary() {
  const listEl = document.getElementById("rt-saved-list");
  const badge = document.getElementById("rt-saved-badge");
  const q = (document.getElementById("rt-search")?.value || "").trim().toLowerCase();

  badge.textContent = `${rtSavedItems.length} Saved ${rtSavedItems.length === 1 ? "Pair" : "Pairs"}`;

  const filtered = q
    ? rtSavedItems.filter(
        (it) =>
          (it.request || "").toLowerCase().includes(q) ||
          (it.prompt || "").toLowerCase().includes(q) ||
          (it.use_case || "").toLowerCase().includes(q) ||
          (it.model || "").toLowerCase().includes(q) ||
          (it.strategy_label || "").toLowerCase().includes(q)
      )
    : rtSavedItems;

  if (!filtered.length) {
    listEl.innerHTML = `<div class="muted-sm" style="padding:24px 10px;text-align:center;">${
      rtSavedItems.length
        ? "No saved pairs match your search."
        : "No saved prompts yet. Enter a request, click <strong>Craft a Prompt</strong>, and click <strong>👍 Thumbs Up</strong> to save your first pair."
    }</div>`;
    return;
  }

  listEl.innerHTML = filtered
    .map((it) => {
      const ts = (it.created_at || "").replace("T", " ").replace("Z", " UTC");
      return `
      <div class="rt-saved-card" data-id="${esc(it.id)}">
        <div class="row-between row-wrap" style="margin-bottom:8px;gap:6px;">
          <div class="row row-wrap" style="gap:6px;">
            <span class="tag tag-emerald">👍 Attempt #${it.attempts || 1}</span>
            ${it.strategy_label ? `<span class="tag tag-cyan">${esc(it.strategy_label)}</span>` : ""}
            <span class="tag tag-slate">${esc(it.provider || "")} / ${esc(it.model || "")}</span>
          </div>
          <span class="muted-sm">${esc(ts)}</span>
        </div>

        <div class="rt-saved-label">Request</div>
        <div class="rt-saved-req">${esc(it.request || "")}</div>
        ${it.use_case ? `<div class="muted-sm" style="margin-top:-6px;margin-bottom:8px;">Use case: ${esc(it.use_case)}</div>` : ""}

        <div class="rt-saved-label">Saved Prompt</div>
        <div class="rt-saved-prompt">${esc(it.prompt || "")}</div>

        <div class="row-between row-wrap" style="margin-top:10px;gap:6px;">
          <div class="row" style="gap:6px;">
            <button type="button" class="btn btn-secondary btn-xs js-rt-copy" data-id="${esc(it.id)}">Copy Prompt</button>
            <button type="button" class="btn btn-ghost btn-xs js-rt-reuse" data-id="${esc(it.id)}">Load Request</button>
          </div>
          <button type="button" class="btn btn-ghost btn-xs js-rt-del" data-id="${esc(it.id)}" style="color:#fca5a5;">Delete</button>
        </div>
      </div>`;
    })
    .join("");
}

async function loadSavedLibrary() {
  try {
    const resp = await fetch("/api/railtester/saved");
    if (!resp.ok) return;
    const data = await resp.json();
    rtSavedItems = data.items || [];
    renderSavedLibrary();
  } catch (_) {
    // Non-blocking initial load
  }
}

async function deleteSavedItem(itemId) {
  try {
    const resp = await fetch(`/api/railtester/saved/${encodeURIComponent(itemId)}`, { method: "DELETE" });
    if (!resp.ok) return;
    const data = await resp.json();
    rtSavedItems = data.saved || [];
    renderSavedLibrary();
    setRtStatus("Deleted saved pair.", "var(--muted)");
  } catch (err) {
    setRtStatus(`Delete failed: ${err}`, "#fca5a5");
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  renderTopNav("railtester");
  bindArrowKeyScrolling();

  rtPreloadModel = createModelPreloader({
    bannerId: "rt-model-loader",
    labelId: "rt-loader-label",
    timerId: "rt-loader-timer",
    fillId: "rt-loader-fill",
    actionBtnIds: ["btn-rt-craft", "btn-rt-thumbs-down"]
  });

  await Promise.all([loadProviders(false), loadSavedLibrary()]);

  document.getElementById("rt-provider").addEventListener("change", () => {
    const prov = document.getElementById("rt-provider").value;
    window.localStorage.setItem("ailabs_rt_provider", prov);
    populateRtModels("pro");
    window.localStorage.setItem("ailabs_rt_model", document.getElementById("rt-model").value);
  });

  document.getElementById("rt-model").addEventListener("change", () => {
    const prov = document.getElementById("rt-provider").value;
    const model = document.getElementById("rt-model").value;
    window.localStorage.setItem("ailabs_rt_model", model);
    if (prov === "ollama" && rtPreloadModel) {
      rtPreloadModel(prov, model);
    }
  });

  document.getElementById("btn-rt-refresh").addEventListener("click", () => loadProviders(true));
  document.getElementById("btn-rt-craft").addEventListener("click", () => runCraftRequest({ isRetry: false }));
  document.getElementById("btn-rt-thumbs-up").addEventListener("click", handleThumbsUp);
  document.getElementById("btn-rt-thumbs-down").addEventListener("click", handleThumbsDown);
  document.getElementById("btn-rt-cancel").addEventListener("click", () => {
    if (rtAbortController) rtAbortController.abort();
  });
  document.getElementById("btn-rt-reset").addEventListener("click", () => {
    resetCycle(false);
    setRtStatus("Cycle reset. Enter or edit your request and click Craft a Prompt.", "var(--muted)");
  });

  document.getElementById("btn-rt-copy-active").addEventListener("click", async () => {
    const txt = document.getElementById("rt-crafted-prompt").value;
    try {
      await navigator.clipboard.writeText(txt);
      const btn = document.getElementById("btn-rt-copy-active");
      btn.textContent = "Copied!";
      setTimeout(() => { btn.textContent = "Copy Prompt"; }, 1500);
    } catch (_) {}
  });

  document.getElementById("rt-request").addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      runCraftRequest({ isRetry: false });
    }
  });

  document.getElementById("rt-feedback").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      handleThumbsDown();
    }
  });

  document.getElementById("rt-crafted-prompt").addEventListener("input", (e) => {
    updateWordCounter(e.target.value);
  });

  document.getElementById("rt-search").addEventListener("input", renderSavedLibrary);

  // Delegated actions for Saved Library cards
  document.getElementById("rt-saved-list").addEventListener("click", async (e) => {
    const copyBtn = e.target.closest(".js-rt-copy");
    if (copyBtn) {
      const item = rtSavedItems.find((x) => x.id === copyBtn.dataset.id);
      if (!item) return;
      try {
        await navigator.clipboard.writeText(item.prompt || "");
        copyBtn.textContent = "Copied!";
        setTimeout(() => { copyBtn.textContent = "Copy Prompt"; }, 1400);
      } catch (_) {}
      return;
    }

    const reuseBtn = e.target.closest(".js-rt-reuse");
    if (reuseBtn) {
      const item = rtSavedItems.find((x) => x.id === reuseBtn.dataset.id);
      if (!item) return;
      resetCycle(false);
      document.getElementById("rt-request").value = item.request || "";
      document.getElementById("rt-usecase").value = item.use_case || "";
      document.getElementById("rt-request").focus();
      setRtStatus("Loaded saved request into editor. Click Craft a Prompt to start a new cycle.", "#38bdf8");
      return;
    }

    const delBtn = e.target.closest(".js-rt-del");
    if (delBtn) {
      await deleteSavedItem(delBtn.dataset.id);
    }
  });
});
