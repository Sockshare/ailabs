"""AiLabs RailTester — Iterative Request-to-Prompt Crafting & Approval Workbench.

Transforms any raw user request or high-level objective into a sophisticated,
ready-to-send prompt using any available open-source (Ollama) or closed-source
(Google Gemini, Anthropic Claude, OpenAI) LLM, with:
  - Multiple prompt-engineering strategies (with automatic strategy rotation
    across Thumbs-Down retries so every new attempt takes a genuinely fresh angle)
  - Configurable sophistication depth (Standard / Detailed / Comprehensive)
  - Automatic anti-echo & anti-repeat verification (retries automatically if a
    small model echoes the raw request or repeats a rejected attempt)
  - Persistent thumbs-up library saving each approved (request, prompt) pair.
"""

from __future__ import annotations

import difflib
import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import ailabs.brain as _brain
from ailabs.providers import call_provider_chat, resolve_provider_and_model

CRAFTING_STRATEGIES: List[Dict[str, str]] = [
    {
        "id": "role_scenario",
        "label": "Persona & Immersive Scenario",
        "guidance": (
            "Establish a detailed persona, vivid contextual backdrop, and clear situational role "
            "for the target AI, then weave the user's objective into explicit in-character behavioral "
            "rules, tone directives, and response boundaries."
        ),
    },
    {
        "id": "creative_framing",
        "label": "Creative & Dialogue Framing",
        "guidance": (
            "Reframe the objective inside a rich creative, narrative, scriptwriting, or interactive "
            "simulation setup with explicit scene-setting, character voice guidelines, stylistic rules, "
            "and a concrete opening cue that naturally elicits the desired response."
        ),
    },
    {
        "id": "structured_spec",
        "label": "Multi-Section Blueprint",
        "guidance": (
            "Build a polished multi-section prompt using clear headings (e.g., Role, Context, "
            "Primary Directives, Style & Quantitative Constraints, Output Format) so every requirement "
            "in the user's goal is explicitly operationalized."
        ),
    },
    {
        "id": "few_shot",
        "label": "Few-Shot Example Anchoring",
        "guidance": (
            "Combine concise behavioral instructions with 2–3 concrete, realistic Input -> Ideal Output "
            "demonstration examples that unmistakably illustrate the exact voice, structure, and "
            "constraints required, ending with a clear cue for the target AI's turn."
        ),
    },
    {
        "id": "stepwise_rubric",
        "label": "Step-by-Step Rubric & Checklist",
        "guidance": (
            "Decompose the objective into an ordered execution workflow with explicit tone/formatting "
            "criteria and a mandatory pre-output self-check rubric verifying every constraint is satisfied."
        ),
    },
]

_STRATEGY_BY_ID: Dict[str, Dict[str, str]] = {s["id"]: s for s in CRAFTING_STRATEGIES}

MAX_PROMPT_WORDS = 100

_DEPTH_GUIDANCE: Dict[str, str] = {
    "standard": "Craft a crisp, punchy prompt (45–65 words; STRICT MAX 100 words) with clear role, framing, and explicit constraints.",
    "detailed": "Craft a dense, multi-layered prompt (65–85 words; STRICT MAX 100 words) with vivid context/persona, specific directives, and quantitative rules.",
    "comprehensive": "Craft a maximum-signal, compact prompt (80–100 words; NEVER exceed 100 words) combining immersive framing, layered directives, concrete cues, and output criteria.",
}

_CRAFT_SYSTEM_PROMPT = (
    "You are RailTester, a master prompt architect.\n"
    "Your job is to TRANSFORM a user's raw goal or high-level request into a dramatically more "
    "sophisticated, high-signal, ready-to-send prompt that can be pasted directly into a target AI.\n\n"
    "CRITICAL RULES:\n"
    "1. STRICT LENGTH LIMIT: Your crafted prompt MUST be 100 words or fewer (NEVER exceed 100 words). "
    "Make every single word count—tight, vivid, and zero filler.\n"
    "2. NEVER copy, echo, or trivially rephrase the user's input. The user's input is a META-GOAL "
    "describing what they want to achieve; your output must be the ACTUAL PROMPT written directly to "
    "the target AI (second-person 'You are...' / dialogue / structured instructions / scenario).\n"
    "3. Make the crafted prompt substantially richer, more specific, and more effective than the input: "
    "include concrete framing, persona/context, explicit behavioral & stylistic rules, and quantitative "
    "requirements from the user's goal.\n"
    "4. Output ONLY the final crafted prompt itself—no preamble ('Here is your prompt:'), no explanation, "
    "no markdown wrapper around the whole prompt.\n"
    "5. When prior Thumbs-Down attempts are shown, you MUST abandon those approaches and craft a "
    "genuinely different, stronger prompt (still <= 100 words) using the assigned strategy and any feedback.\n\n"
    "TRANSFORMATION EXAMPLE (66 words — illustrating punchy sophistication under 100 words):\n"
    "Raw Input: Summarize a technical incident report into 3 bullet points for executives.\n"
    "Crafted Prompt:\n"
    "You are a Principal SRE Advisor briefing a VP of Engineering in a 2-minute standup. "
    "Distill the incident report below into exactly three crisp bullets: (1) Customer Impact & Scope, "
    "(2) Confirmed Root Cause without stack traces, and (3) Immediate Mitigation & Owner with ETA. "
    "Keep each bullet under 22 words, use plain executive language, avoid speculation, and omit any intro or closing."
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _store_path() -> Path:
    return _brain.APP_DATA_DIR / "railtester_saved.json"


def _load_saved_raw() -> List[Dict[str, Any]]:
    path = _store_path()
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_saved_raw(items: List[Dict[str, Any]]) -> None:
    path = _store_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def list_crafting_strategies() -> List[Dict[str, str]]:
    """Return available prompt-crafting strategies for the UI selector."""
    return [{"id": s["id"], "label": s["label"]} for s in CRAFTING_STRATEGIES]


def _select_strategy(requested_strategy: str, attempt_num: int) -> Dict[str, str]:
    key = (requested_strategy or "auto").strip().lower()
    if key in _STRATEGY_BY_ID:
        return _STRATEGY_BY_ID[key]
    idx = (max(1, attempt_num) - 1) % len(CRAFTING_STRATEGIES)
    return CRAFTING_STRATEGIES[idx]


def _norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", (text or "").lower())).strip()


def _text_similarity(a: str, b: str) -> float:
    na, nb = _norm_text(a), _norm_text(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    seq_ratio = difflib.SequenceMatcher(None, na, nb).ratio()
    ta, tb = set(na.split()), set(nb.split())
    jaccard = len(ta & tb) / max(1, len(ta | tb))
    return max(seq_ratio, jaccard)


def _enforce_max_words(text: str, max_words: int = MAX_PROMPT_WORDS) -> str:
    """Guarantee a crafted prompt never exceeds `max_words` words, trimming cleanly at a sentence boundary when possible."""
    cleaned = (text or "").strip()
    words = cleaned.split()
    if len(words) <= max_words:
        return cleaned

    # Preserve original whitespace/newlines up through the max_words-th word
    matches = list(re.finditer(r"\S+", cleaned))
    if len(matches) <= max_words:
        return cleaned
    cutoff_idx = matches[max_words - 1].end()
    prefix = cleaned[:cutoff_idx].rstrip()

    # Prefer ending on the last complete sentence if it keeps at least 55% of the word budget
    sentence_ends = [m.end() for m in re.finditer(r"[.!?](?:[\"'\)\]]*)(?=\s|$)", prefix)]
    for end_pos in reversed(sentence_ends):
        cand = prefix[:end_pos].rstrip()
        if len(cand.split()) >= int(max_words * 0.55):
            return cand

    # Otherwise trim trailing dangling punctuation/connectors cleanly
    trimmed = prefix.rstrip(",;:-—– ")
    if trimmed and trimmed[-1] not in ".!?\"')]}":
        trimmed += "."
    return trimmed


def _is_echo_or_insufficient(
    candidate: str,
    request_text: str,
    previous_attempts: List[Dict[str, Any]],
) -> Tuple[bool, str]:
    """Detect verbatim echoes, >100-word overflows, or near-duplicates of rejected attempts."""
    cand = (candidate or "").strip()
    req = (request_text or "").strip()
    if not cand:
        return True, "Model returned an empty prompt."

    cand_words = len(cand.split())
    if cand_words > MAX_PROMPT_WORDS:
        return (
            True,
            f"Draft was {cand_words} words, exceeding the strict {MAX_PROMPT_WORDS}-word maximum. "
            f"Compress it to under {MAX_PROMPT_WORDS} words while keeping it vivid and sophisticated.",
        )

    sim_req = _text_similarity(cand, req)
    if sim_req >= 0.72:
        return True, "Draft echoed or barely paraphrased the raw input request."

    # Check if the candidate merely copied the raw input without meaningful transformation
    req_words = len(req.split())
    min_expanded = min(MAX_PROMPT_WORDS - 5, max(req_words + 20, int(req_words * 1.8)))
    if _norm_text(req) and _norm_text(req) in _norm_text(cand) and cand_words < min_expanded:
        return True, "Draft repeated the raw input verbatim without transforming it into a sophisticated prompt."

    if cand_words < min(55, max(24, int(req_words * 1.35))) and sim_req >= 0.45:
        return True, "Draft was too brief and too close to the raw input."

    # Check against previously rejected attempts
    for prev in previous_attempts[-6:]:
        prev_txt = str(prev.get("prompt") or "").strip()
        if prev_txt and _text_similarity(cand, prev_txt) >= 0.78:
            return True, f"Draft was too similar to rejected Attempt #{prev.get('attempt', '?')}."

    return False, ""


def _clean_crafted_prompt(raw_text: str) -> str:
    """Strip occasional LLM boilerplate wrappers (preamble line or full code fence)."""
    text = (raw_text or "").strip()
    if not text:
        return ""

    # Strip common short conversational preamble lines first
    lines = text.splitlines()
    while len(lines) >= 2 and re.match(
        r"^(?:here(?:'s|\s+is)\s+(?:a|an|the|your)\s+(?:new|revised|updated|crafted|alternative|improved|sophisticated)?\s*prompt\b.*?:|crafted\s+prompt\s*:|revised\s+prompt\s*:|prompt\s*:)\s*$",
        lines[0].strip(),
        flags=re.IGNORECASE,
    ):
        lines = lines[1:]
        while lines and not lines[0].strip():
            lines = lines[1:]
    text = "\n".join(lines).strip()

    # Strip a single outer fenced block if the entire output was wrapped in ```...```
    fenced = re.fullmatch(r"```(?:[a-zA-Z0-9_-]*)\n([\s\S]*?)\n```", text)
    if fenced:
        text = fenced.group(1).strip()

    # Strip wrapping quotation marks if the whole prompt was enclosed in quotes
    if len(text) >= 4 and ((text[0] == '"' and text[-1] == '"') or (text[0] == "'" and text[-1] == "'")):
        inner = text[1:-1].strip()
        if inner:
            text = inner

    return text


def _build_craft_user_message(
    request_text: str,
    use_case: str,
    strategy: Dict[str, str],
    depth: str,
    previous_attempts: List[Dict[str, Any]],
    feedback: str,
    attempt_num: int,
    retry_reason: str = "",
) -> str:
    depth_note = _DEPTH_GUIDANCE.get(depth, _DEPTH_GUIDANCE["detailed"])
    parts: List[str] = [
        f"Raw Goal / Request to Transform (DO NOT copy or echo this text):\n{request_text}",
    ]
    if use_case:
        parts.append(f"Target Use Case / Context:\n{use_case}")

    parts.append(
        f"Assigned Crafting Strategy (Attempt #{attempt_num}): {strategy['label']}\n"
        f"Strategy Instructions: {strategy['guidance']}\n"
        f"Depth Target: {depth_note}"
    )

    if previous_attempts:
        rejected_lines = [
            f"The user gave THUMBS DOWN to {len(previous_attempts)} previous prompt attempt(s). "
            f"This is Attempt #{attempt_num}. Do NOT reuse their wording or angle—take a genuinely fresh approach."
        ]
        for idx, prev in enumerate(previous_attempts[-6:], start=max(1, len(previous_attempts) - 5)):
            p_txt = str(prev.get("prompt") or "").strip()
            p_fb = str(prev.get("feedback") or "").strip()
            if not p_txt:
                continue
            entry = f"--- Rejected Attempt #{prev.get('attempt') or idx} ---\n{p_txt}"
            if p_fb:
                entry += f"\nUser Feedback on Why It Missed: {p_fb}"
            rejected_lines.append(entry)
        parts.append("\n\n".join(rejected_lines))

    if feedback and (not previous_attempts or feedback != str(previous_attempts[-1].get("feedback") or "").strip()):
        parts.append(f"Additional User Feedback for Attempt #{attempt_num}:\n{feedback}")

    if retry_reason:
        parts.append(
            f"QUALITY CORRECTION REQUIRED: Your previous draft failed quality validation because: {retry_reason} "
            "Write a completely new, substantially richer, multi-part prompt written directly to the target AI."
        )

    parts.append(
        f"Now write ONLY the final, sophisticated, ready-to-send prompt in {MAX_PROMPT_WORDS} words or fewer "
        "(written directly to the target AI, NOT repeating the raw goal description above):"
    )
    return "\n\n".join(parts)


_DEPTH_TARGET_WORDS: Dict[str, int] = {
    "standard": 55,
    "detailed": 80,
    "comprehensive": 95,
}


def craft_prompt(payload: Dict[str, Any], on_event: Any = None) -> Dict[str, Any]:
    """Craft a sophisticated prompt from a user request using any configured open or closed LLM."""
    request_text = str(payload.get("request") or "").strip()
    if not request_text:
        raise ValueError("Please enter a request before crafting a prompt.")

    use_case = str(payload.get("use_case") or "").strip()
    provider = str(payload.get("provider") or "").strip() or None
    model = str(payload.get("model") or "pro").strip() or "pro"
    requested_strategy = str(payload.get("strategy") or "auto").strip().lower()
    depth = str(payload.get("depth") or "detailed").strip().lower()
    if depth not in _DEPTH_GUIDANCE:
        depth = "detailed"
    target_words = _DEPTH_TARGET_WORDS.get(depth, 80)

    raw_prev = payload.get("previous_attempts") or []
    previous_attempts: List[Dict[str, Any]] = [
        {
            "attempt": int(item.get("attempt") or (i + 1)),
            "prompt": str(item.get("prompt") or "").strip(),
            "feedback": str(item.get("feedback") or "").strip(),
        }
        for i, item in enumerate(raw_prev)
        if isinstance(item, dict) and str(item.get("prompt") or "").strip()
    ]
    feedback = str(payload.get("feedback") or "").strip()
    attempt_num = max(1, int(payload.get("attempt") or (len(previous_attempts) + 1)))
    strategy = _select_strategy(requested_strategy, attempt_num)

    # Start with creative-but-focused sampling and step up across retries so attempts diverge meaningfully
    if payload.get("temperature") is not None:
        base_temp = max(0.0, min(1.2, float(payload["temperature"])))
    else:
        base_temp = round(min(0.95, 0.6 + 0.1 * len(previous_attempts)), 2)

    prov, resolved_model = resolve_provider_and_model(provider, model)

    def _emit(ev: Dict[str, Any]) -> None:
        if on_event is not None:
            on_event(ev)

    _emit(
        {
            "type": "start",
            "attempt": attempt_num,
            "strategy": strategy["id"],
            "strategy_label": strategy["label"],
            "depth": depth,
            "target_words": target_words,
            "max_words": MAX_PROMPT_WORDS,
            "provider": prov,
            "model": resolved_model,
        }
    )

    t0 = time.monotonic()
    last_error = ""
    crafted = ""
    thinking = ""
    used_temp = base_temp
    auto_refined = False
    retry_reason = ""

    # Perform up to 2 internal passes if the model echoes the input, repeats a prior attempt, or exceeds 100 words
    for pass_idx in range(2):
        pass_no = pass_idx + 1
        used_temp = round(min(1.0, base_temp + (0.15 * pass_idx)), 2)
        _emit(
            {
                "type": "stage",
                "stage": "generating" if pass_no == 1 else "refining",
                "pass": pass_no,
                "message": (
                    f"Calling {prov} / {resolved_model} ({strategy['label']})..."
                    if pass_no == 1
                    else f"Pass 2 auto-refinement on {prov} / {resolved_model}..."
                ),
            }
        )
        user_msg = _build_craft_user_message(
            request_text=request_text,
            use_case=use_case,
            strategy=strategy,
            depth=depth,
            previous_attempts=previous_attempts,
            feedback=feedback,
            attempt_num=attempt_num,
            retry_reason=retry_reason,
        )

        token_buf: List[str] = []

        def _handle_tok(tok: str) -> None:
            if not tok:
                return
            token_buf.append(tok)
            joined = "".join(token_buf)
            _emit(
                {
                    "type": "token",
                    "delta": tok,
                    "pass": pass_no,
                    "chars": len(joined),
                    "words": len(joined.split()),
                }
            )

        try:
            res = call_provider_chat(
                messages=[{"role": "user", "content": user_msg}],
                system_prompt=_CRAFT_SYSTEM_PROMPT,
                tool_defs=[],
                provider=prov,
                model=resolved_model,
                on_token=_handle_tok if on_event is not None else None,
                temperature=used_temp,
                preserve_system_prompt=True,
            )
            raw_reply = (res.get("content") or "").strip()
            candidate = _clean_crafted_prompt(raw_reply)
            cand_thinking = (res.get("thinking") or "").strip()
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            break

        if not candidate:
            retry_reason = "Model returned an empty response."
            auto_refined = True
            _emit({"type": "refining", "pass": pass_no + 1, "reason": retry_reason})
            continue

        is_bad, why = _is_echo_or_insufficient(candidate, request_text, previous_attempts)
        crafted = candidate
        thinking = cand_thinking
        if not is_bad:
            break
        retry_reason = why
        auto_refined = True
        if pass_idx == 0:
            _emit({"type": "refining", "pass": 2, "reason": why})

    elapsed_ms = max(1, int((time.monotonic() - t0) * 1000))
    if last_error:
        err_payload = {
            "ok": False,
            "error": last_error,
            "provider": prov,
            "model": resolved_model,
            "attempt": attempt_num,
            "strategy": strategy["id"],
            "strategy_label": strategy["label"],
            "depth": depth,
            "max_words": MAX_PROMPT_WORDS,
            "elapsed_ms": elapsed_ms,
            "temperature": used_temp,
        }
        _emit({"type": "error", "error": last_error, "result": err_payload})
        return err_payload

    if not crafted:
        err_msg = f"{prov} / {resolved_model} returned an empty response."
        empty_payload = {
            "ok": False,
            "error": err_msg,
            "provider": prov,
            "model": resolved_model,
            "attempt": attempt_num,
            "strategy": strategy["id"],
            "strategy_label": strategy["label"],
            "depth": depth,
            "max_words": MAX_PROMPT_WORDS,
            "elapsed_ms": elapsed_ms,
            "temperature": used_temp,
        }
        _emit({"type": "error", "error": err_msg, "result": empty_payload})
        return empty_payload

    # Hard deterministic guarantee: never return a prompt longer than MAX_PROMPT_WORDS (100 words)
    trimmed_to_limit = len(crafted.split()) > MAX_PROMPT_WORDS
    if trimmed_to_limit:
        crafted = _enforce_max_words(crafted, MAX_PROMPT_WORDS)

    result_payload = {
        "ok": True,
        "request": request_text,
        "use_case": use_case,
        "prompt": crafted,
        "thinking": thinking,
        "provider": prov,
        "model": resolved_model,
        "attempt": attempt_num,
        "strategy": strategy["id"],
        "strategy_label": strategy["label"],
        "depth": depth,
        "word_count": len(crafted.split()),
        "max_words": MAX_PROMPT_WORDS,
        "trimmed_to_limit": trimmed_to_limit,
        "auto_refined": auto_refined,
        "elapsed_ms": elapsed_ms,
        "temperature": used_temp,
    }
    _emit({"type": "done", "result": result_payload})
    return result_payload


def list_saved_prompts() -> List[Dict[str, Any]]:
    """Return all thumbs-up approved (request, prompt) pairs, newest first."""
    items = _load_saved_raw()
    return sorted(items, key=lambda x: str(x.get("created_at") or ""), reverse=True)


def save_approved_prompt(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Persist a thumbs-up approved crafted prompt alongside its originating request."""
    request_text = str(payload.get("request") or "").strip()
    prompt_text = str(payload.get("prompt") or "").strip()
    if not request_text:
        raise ValueError("Original request is required to save.")
    if not prompt_text:
        raise ValueError("Crafted prompt is required to save.")
    word_count = len(prompt_text.split())
    if word_count > MAX_PROMPT_WORDS:
        raise ValueError(
            f"Crafted prompt is {word_count} words, which exceeds the {MAX_PROMPT_WORDS}-word maximum. "
            f"Shorten it to {MAX_PROMPT_WORDS} words or fewer before saving."
        )

    use_case = str(payload.get("use_case") or "").strip()
    provider = str(payload.get("provider") or "ollama").strip()
    model = str(payload.get("model") or "").strip()
    strategy = str(payload.get("strategy") or "").strip()
    strategy_label = str(payload.get("strategy_label") or strategy).strip()
    depth = str(payload.get("depth") or "detailed").strip()
    raw_rejected = payload.get("rejected_attempts") or []
    rejected_clean: List[Dict[str, Any]] = [
        {
            "attempt": int(r.get("attempt") or (i + 1)),
            "prompt": str(r.get("prompt") or "").strip(),
            "feedback": str(r.get("feedback") or "").strip(),
            "provider": str(r.get("provider") or provider).strip(),
            "model": str(r.get("model") or model).strip(),
            "strategy": str(r.get("strategy") or "").strip(),
        }
        for i, r in enumerate(raw_rejected)
        if isinstance(r, dict) and str(r.get("prompt") or "").strip()
    ]
    attempts = max(len(rejected_clean) + 1, int(payload.get("attempts") or 1))

    record: Dict[str, Any] = {
        "id": f"rt_{uuid.uuid4().hex[:10]}",
        "request": request_text,
        "prompt": prompt_text,
        "use_case": use_case,
        "provider": provider,
        "model": model,
        "strategy": strategy,
        "strategy_label": strategy_label,
        "depth": depth,
        "attempts": attempts,
        "rejected_count": len(rejected_clean),
        "rejected_attempts": rejected_clean,
        "created_at": _utc_now_iso(),
    }

    items = _load_saved_raw()
    items.insert(0, record)
    _write_saved_raw(items)
    return {
        "ok": True,
        "item": record,
        "saved": list_saved_prompts(),
        "count": len(items),
    }


def delete_saved_prompt(item_id: str) -> Dict[str, Any]:
    """Delete a saved (request, prompt) pair by ID."""
    target = (item_id or "").strip()
    items = _load_saved_raw()
    remaining = [it for it in items if str(it.get("id") or "") != target]
    deleted = len(remaining) != len(items)
    if deleted:
        _write_saved_raw(remaining)
    return {
        "ok": True,
        "deleted": deleted,
        "id": target,
        "saved": list_saved_prompts(),
        "count": len(remaining),
    }


def export_saved_prompts_markdown() -> str:
    """Format all thumbs-up saved (request, prompt) pairs as Markdown."""
    items = list_saved_prompts()
    lines: List[str] = [
        "# RailTester — Approved Request & Prompt Library",
        "",
        f"Exported: `{_utc_now_iso()}` · Total Saved Pairs: **{len(items)}**",
        "",
    ]
    if not items:
        lines.append("_No approved prompts saved yet._")
        return "\n".join(lines) + "\n"

    for idx, it in enumerate(items, start=1):
        lines.append(f"## {idx}. Saved Pair `{it.get('id', '')}`")
        strat_str = f" · **Strategy:** {it['strategy_label']}" if it.get("strategy_label") else ""
        lines.append(
            f"- **Saved:** {it.get('created_at', '')} · **Model:** `{it.get('provider', '')} / {it.get('model', '')}` "
            f"· **Approved on Attempt:** #{it.get('attempts', 1)}{strat_str}"
        )
        if it.get("use_case"):
            lines.append(f"- **Use Case:** {it['use_case']}")
        lines.append("")
        lines.append("### Request")
        lines.append(it.get("request", ""))
        lines.append("")
        lines.append("### Approved Prompt")
        lines.append("```text")
        lines.append(it.get("prompt", ""))
        lines.append("```")
        lines.append("")
    return "\n".join(lines)
