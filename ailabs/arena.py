"""AiLabs Side-by-Side Model Arena Engine.

Sends a single prompt to two chosen provider/model pairs (e.g. local Ollama `llama3.2:3b` vs.
`qwen2.5-coder:7b`, or local Ollama vs. Google Gemini / Claude / OpenAI) and measures response
quality, wall-clock latency, estimated tokens/sec, and word count side-by-side.
"""

from __future__ import annotations

import concurrent.futures
import time
from typing import Any, Dict

from ailabs.providers import call_provider_chat, resolve_provider_and_model


def _run_one_contestant(provider: str, model_or_tier: str, prompt: str, system_prompt: str) -> Dict[str, Any]:
    prov, model = resolve_provider_and_model(provider, model_or_tier)
    sys_txt = (system_prompt or "You are a helpful, accurate, and clear AI engineering assistant.").strip()
    t0 = time.monotonic()
    reply = ""
    thinking = ""
    err = ""
    try:
        res = call_provider_chat(
            messages=[{"role": "user", "content": prompt}],
            system_prompt=sys_txt,
            tool_defs=[],
            provider=prov,
            model=model,
        )
        reply = (res.get("content") or "").strip()
        thinking = res.get("thinking") or ""
    except Exception as exc:  # noqa: BLE001
        err = str(exc)
        reply = f"Error calling {prov} / {model}: {exc}"

    elapsed_ms = max(1, int((time.monotonic() - t0) * 1000))
    words = len(reply.split()) if not err else 0
    est_tokens = max(1, int(words * 1.33)) if words else 0
    tok_per_sec = round(est_tokens / (elapsed_ms / 1000.0), 1) if est_tokens else 0.0
    return {
        "provider": prov,
        "model": model,
        "reply": reply,
        "thinking": thinking,
        "error": err,
        "elapsed_ms": elapsed_ms,
        "words": words,
        "est_tokens": est_tokens,
        "tokens_per_sec": tok_per_sec,
    }


def run_arena_comparison(payload: Dict[str, Any]) -> Dict[str, Any]:
    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("Prompt cannot be empty.")

    system_prompt = str(payload.get("system_prompt") or "").strip()
    lp = str(payload.get("left_provider") or "ollama")
    lm = str(payload.get("left_model") or "flash")
    rp = str(payload.get("right_provider") or "ollama")
    rm = str(payload.get("right_model") or "pro")

    # Run sequentially when both sides hit local CPU Ollama so they don't contend for RAM/CPU;
    # run in parallel when targeting distinct providers (e.g., Ollama vs Gemini/Claude/OpenAI).
    if lp == "ollama" and rp == "ollama":
        left_res = _run_one_contestant(lp, lm, prompt, system_prompt)
        right_res = _run_one_contestant(rp, rm, prompt, system_prompt)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f_left = pool.submit(_run_one_contestant, lp, lm, prompt, system_prompt)
            f_right = pool.submit(_run_one_contestant, rp, rm, prompt, system_prompt)
            left_res = f_left.result()
            right_res = f_right.result()

    return {
        "ok": True,
        "prompt": prompt,
        "left": left_res,
        "right": right_res,
    }
