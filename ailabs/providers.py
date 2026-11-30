"""AiLabs Unified 4-Provider Model House — Ollama, Google Gemini, Anthropic Claude & OpenAI.

Supports:
  1. Local Ollama (`/api/tags` live model discovery + `/api/chat` native `tools` & `thinking`)
  2. Google Gemini API (`v1beta/models/{model}:generateContent` native `functionDeclarations` & `functionCall`)
  3. Anthropic Claude API (`v1/messages` native `tools` `input_schema` & `tool_use` / `thinking`)
  4. OpenAI API (`v1/chat/completions` native `tools` `function` & `tool_calls`)
  5. Model Tier Routing (`pro`, `flash`, `flash_lite`, `inherit`) across any combination of providers.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent

# Volatile in-memory API key store (never persisted to git or transcripts)
_SESSION_KEYS: Dict[str, str] = {}

PROVIDER_CATALOG: Dict[str, Dict[str, Any]] = {
    "ollama": {
        "id": "ollama",
        "label": "Ollama (Local Self-Hosted Models)",
        "default_base_url": "http://127.0.0.1:11434",
        "requires_api_key": False,
        "env_vars": ("OLLAMA_HOST",),
        "default_tiers": {
            "pro": "qwen2.5-coder:7b",
            "flash": "llama3.2:3b",
            "flash_lite": "llama3.2:3b",
        },
        "suggested_models": [
            "qwen2.5-coder:32b",
            "qwen2.5-coder:7b",
            "qwen3:32b",
            "llama3.2:3b",
            "deepseek-r1:32b",
            "devstral:24b",
        ],
    },
    "google": {
        "id": "google",
        "label": "Google API Models (Gemini)",
        "default_base_url": "https://generativelanguage.googleapis.com/v1beta",
        "requires_api_key": True,
        "env_vars": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "default_tiers": {
            "pro": "gemini-2.5-pro",
            "flash": "gemini-2.5-flash",
            "flash_lite": "gemini-2.5-flash-lite",
        },
        "suggested_models": [
            "gemini-2.5-pro",
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
        ],
    },
    "claude": {
        "id": "claude",
        "label": "Anthropic Claude API",
        "default_base_url": "https://api.anthropic.com/v1",
        "requires_api_key": True,
        "env_vars": ("ANTHROPIC_API_KEY",),
        "default_tiers": {
            "pro": "claude-sonnet-4-20250514",
            "flash": "claude-3-7-sonnet-latest",
            "flash_lite": "claude-3-5-haiku-latest",
        },
        "suggested_models": [
            "claude-opus-4-20250514",
            "claude-sonnet-4-20250514",
            "claude-3-7-sonnet-latest",
            "claude-3-5-haiku-latest",
        ],
    },
    "openai": {
        "id": "openai",
        "label": "OpenAI API",
        "default_base_url": "https://api.openai.com/v1",
        "requires_api_key": True,
        "env_vars": ("OPENAI_API_KEY",),
        "default_tiers": {
            "pro": "gpt-4.1",
            "flash": "gpt-4o-mini",
            "flash_lite": "gpt-4o-mini",
        },
        "suggested_models": [
            "gpt-4.1",
            "gpt-4o",
            "o3-mini",
            "gpt-4o-mini",
        ],
    },
}

# Active runtime configuration (modifiable live via UI or API)
_ACTIVE_SETTINGS: Dict[str, Any] = {
    "active_provider": "ollama",
    "ollama_base_url": "http://127.0.0.1:11434",
    "num_ctx": 4096,
    "temperature": 0.0,
    "provider_tiers": {
        p: dict(meta["default_tiers"]) for p, meta in PROVIDER_CATALOG.items()
    },
}


def _read_env_or_dotenv(var_names: Tuple[str, ...]) -> str:
    for name in var_names:
        v = (os.environ.get(name) or "").strip()
        if v:
            return v
    env_file = REPO_ROOT / ".env"
    if env_file.is_file():
        for raw in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, val = line.split("=", 1)
            if k.strip() in var_names:
                cleaned = val.strip().strip('"').strip("'")
                if cleaned:
                    return cleaned
    return ""


def set_provider_api_key(provider: str, api_key: str) -> None:
    p = provider.strip().lower()
    if api_key.strip():
        _SESSION_KEYS[p] = api_key.strip()


def get_provider_api_key(provider: str) -> str:
    p = provider.strip().lower()
    if _SESSION_KEYS.get(p):
        return _SESSION_KEYS[p]
    meta = PROVIDER_CATALOG.get(p)
    if not meta:
        return ""
    return _read_env_or_dotenv(meta["env_vars"])


def discover_ollama_models(base_url: Optional[str] = None) -> Dict[str, Any]:
    url = (base_url or _ACTIVE_SETTINGS["ollama_base_url"] or "http://127.0.0.1:11434").rstrip("/")
    try:
        req = urllib.request.Request(f"{url}/api/tags", headers={"User-Agent": "AiLabs/1.0"})
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        chat_models: List[str] = []
        details: List[Dict[str, Any]] = []
        for m in data.get("models", []):
            name = (m.get("name") or "").strip()
            if not name:
                continue
            caps = m.get("capabilities") or []
            det = m.get("details") or {}
            embed_only = ("embed" in name.lower()) or ("embedding" in caps and "completion" not in caps)
            details.append(
                {
                    "name": name,
                    "parameter_size": det.get("parameter_size", ""),
                    "quantization": det.get("quantization_level", ""),
                    "capabilities": caps,
                    "embedding_only": embed_only,
                }
            )
            if not embed_only:
                chat_models.append(name)

        def _prio(n: str) -> Tuple[int, str]:
            low = n.lower()
            if "coder" in low or "qwen" in low or "deepseek" in low:
                return (0, low)
            if "llama3" in low or "devstral" in low:
                return (1, low)
            return (2, low)

        chat_models.sort(key=_prio)
        if chat_models:
            pro_pick = chat_models[0]
            flash_pick = next((m for m in chat_models if "3b" in m or "mini" in m), chat_models[0])
            # Auto-align default ollama tiers if currently pointing at uninstalled tag
            cur_tiers = _ACTIVE_SETTINGS["provider_tiers"]["ollama"]
            if cur_tiers["pro"] not in chat_models:
                cur_tiers["pro"] = pro_pick
            if cur_tiers["flash"] not in chat_models:
                cur_tiers["flash"] = flash_pick
            if cur_tiers["flash_lite"] not in chat_models:
                cur_tiers["flash_lite"] = flash_pick

        return {
            "connected": True,
            "endpoint": url,
            "models": chat_models,
            "details": details,
            "recommended_pro": chat_models[0] if chat_models else "qwen2.5-coder:7b",
            "recommended_flash": chat_models[1] if len(chat_models) > 1 else (chat_models[0] if chat_models else "llama3.2:3b"),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "connected": False,
            "endpoint": url,
            "models": [],
            "details": [],
            "error": str(exc),
        }


def get_model_house_status() -> Dict[str, Any]:
    ollama = discover_ollama_models()
    providers_out: Dict[str, Any] = {}
    for pid, meta in PROVIDER_CATALOG.items():
        has_key = True if not meta["requires_api_key"] else bool(get_provider_api_key(pid))
        models = ollama["models"] if (pid == "ollama" and ollama["models"]) else meta["suggested_models"]
        providers_out[pid] = {
            "id": pid,
            "label": meta["label"],
            "requires_api_key": meta["requires_api_key"],
            "configured": ollama["connected"] if pid == "ollama" else has_key,
            "has_api_key": has_key,
            "available_models": models,
            "tiers": _ACTIVE_SETTINGS["provider_tiers"][pid],
        }
    return {
        "active_provider": _ACTIVE_SETTINGS["active_provider"],
        "ollama": ollama,
        "num_ctx": _ACTIVE_SETTINGS["num_ctx"],
        "temperature": _ACTIVE_SETTINGS["temperature"],
        "providers": providers_out,
    }


def update_model_house_settings(payload: Dict[str, Any]) -> Dict[str, Any]:
    if payload.get("active_provider") in PROVIDER_CATALOG:
        _ACTIVE_SETTINGS["active_provider"] = payload["active_provider"]
    if payload.get("ollama_base_url"):
        _ACTIVE_SETTINGS["ollama_base_url"] = str(payload["ollama_base_url"]).rstrip("/")
    if payload.get("num_ctx"):
        _ACTIVE_SETTINGS["num_ctx"] = max(2048, int(payload["num_ctx"]))
    if "temperature" in payload and payload["temperature"] is not None:
        _ACTIVE_SETTINGS["temperature"] = float(payload["temperature"])

    if isinstance(payload.get("api_keys"), dict):
        for prov, k in payload["api_keys"].items():
            if k:
                set_provider_api_key(prov, str(k))

    if payload.get("provider") and payload.get("api_key"):
        set_provider_api_key(str(payload["provider"]), str(payload["api_key"]))

    if isinstance(payload.get("tiers"), dict):
        target_p = payload.get("provider") or _ACTIVE_SETTINGS["active_provider"]
        if target_p in _ACTIVE_SETTINGS["provider_tiers"]:
            for tname in ("pro", "flash", "flash_lite"):
                if payload["tiers"].get(tname):
                    _ACTIVE_SETTINGS["provider_tiers"][target_p][tname] = str(payload["tiers"][tname]).strip()

    return get_model_house_status()


def resolve_provider_and_model(
    provider_override: Optional[str] = None,
    tier_or_model: str = "pro",
    parent_provider: Optional[str] = None,
    parent_model: Optional[str] = None,
) -> Tuple[str, str]:
    prov = (provider_override or parent_provider or _ACTIVE_SETTINGS["active_provider"] or "ollama").lower()
    if prov not in PROVIDER_CATALOG:
        prov = "ollama"
    tiers = _ACTIVE_SETTINGS["provider_tiers"][prov]
    if tier_or_model == "inherit" and parent_model:
        return prov, parent_model
    if tier_or_model in ("pro", "flash", "flash_lite"):
        return prov, tiers[tier_or_model]
    if tier_or_model:
        return prov, tier_or_model
    return prov, tiers["pro"]


def get_ollama_loaded_models(base_url: Optional[str] = None) -> List[Dict[str, Any]]:
    """Query Ollama `/api/ps` to see which models are currently loaded in RAM/VRAM."""
    url = (base_url or _ACTIVE_SETTINGS["ollama_base_url"] or "http://127.0.0.1:11434").rstrip("/")
    try:
        req = urllib.request.Request(f"{url}/api/ps", headers={"User-Agent": "AiLabs/1.0"})
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        loaded: List[Dict[str, Any]] = []
        for m in data.get("models", []):
            name = (m.get("name") or m.get("model") or "").strip()
            if not name:
                continue
            size_bytes = int(m.get("size") or 0)
            vram_bytes = int(m.get("size_vram") or 0)
            loaded.append(
                {
                    "name": name,
                    "size_mb": round(size_bytes / (1024 * 1024), 1),
                    "size_vram_mb": round(vram_bytes / (1024 * 1024), 1),
                    "expires_at": m.get("expires_at") or "",
                }
            )
        return loaded
    except Exception:  # noqa: BLE001
        return []


def preload_model(provider: Optional[str] = None, tier_or_model: str = "pro") -> Dict[str, Any]:
    """Warm-load a local Ollama model into RAM (or validate cloud API key readiness)."""
    prov, model = resolve_provider_and_model(provider, tier_or_model)
    t0 = time.monotonic()

    if prov != "ollama":
        has_key = bool(get_provider_api_key(prov))
        return {
            "ok": has_key,
            "loaded": has_key,
            "already_loaded": has_key,
            "provider": prov,
            "model": model,
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
            "message": f"{prov.upper()} / {model} ready" if has_key else f"Configure API key for {prov.upper()} in Settings",
        }

    url = (_ACTIVE_SETTINGS["ollama_base_url"] or "http://127.0.0.1:11434").rstrip("/")
    loaded_before = get_ollama_loaded_models(url)
    existing = next((m for m in loaded_before if m["name"] == model or m["name"].split(":")[0] == model), None)
    if existing:
        return {
            "ok": True,
            "loaded": True,
            "already_loaded": True,
            "provider": "ollama",
            "model": model,
            "size_mb": existing["size_mb"],
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
            "loaded_models": loaded_before,
            "message": f"{model} already warm in memory ({existing['size_mb']} MB)",
        }

    try:
        payload = {
            "model": model,
            "prompt": "",
            "stream": False,
            "keep_alive": "30m",
            "options": {"num_ctx": int(_ACTIVE_SETTINGS.get("num_ctx") or 4096)},
        }
        req = urllib.request.Request(
            f"{url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "AiLabs/1.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            resp.read()
        loaded_after = get_ollama_loaded_models(url)
        now_item = next((m for m in loaded_after if m["name"] == model or m["name"].split(":")[0] == model), None)
        size_mb = now_item["size_mb"] if now_item else 0.0
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        return {
            "ok": True,
            "loaded": True,
            "already_loaded": False,
            "provider": "ollama",
            "model": model,
            "size_mb": size_mb,
            "elapsed_ms": elapsed_ms,
            "loaded_models": loaded_after,
            "message": f"{model} loaded into memory ({size_mb} MB) in {(elapsed_ms / 1000):.1f}s" if size_mb else f"{model} loaded in {(elapsed_ms / 1000):.1f}s",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "loaded": False,
            "already_loaded": False,
            "provider": "ollama",
            "model": model,
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
            "error": str(exc),
            "message": f"Failed to load {model}: {exc}",
        }


def unload_ollama_model(model_name: str, base_url: Optional[str] = None) -> Dict[str, Any]:
    """Immediately unload an Ollama model from RAM/VRAM (`keep_alive: 0`)."""
    name = (model_name or "").strip()
    if not name:
        return {"ok": False, "error": "Model name is required."}
    url = (base_url or _ACTIVE_SETTINGS["ollama_base_url"] or "http://127.0.0.1:11434").rstrip("/")
    try:
        req = urllib.request.Request(
            f"{url}/api/generate",
            data=json.dumps({"model": name, "prompt": "", "keep_alive": 0, "stream": False}).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "AiLabs/1.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
        return {"ok": True, "unloaded": name, "loaded_models": get_ollama_loaded_models(url)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "loaded_models": get_ollama_loaded_models(url)}


def delete_ollama_model(model_name: str, base_url: Optional[str] = None) -> Dict[str, Any]:
    """Delete an installed local Ollama model via `DELETE /api/delete`."""
    name = (model_name or "").strip()
    if not name:
        return {"ok": False, "error": "Model name is required."}
    url = (base_url or _ACTIVE_SETTINGS["ollama_base_url"] or "http://127.0.0.1:11434").rstrip("/")
    try:
        req = urllib.request.Request(
            f"{url}/api/delete",
            data=json.dumps({"name": name}).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "AiLabs/1.0"},
            method="DELETE",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            resp.read()
        return {"ok": True, "deleted": name, "ollama": discover_ollama_models(url)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def stream_pull_ollama_model(model_name: str, base_url: Optional[str] = None):
    """Yield live progress dicts while pulling a model from Ollama registry (`/api/pull`)."""
    name = (model_name or "").strip()
    if not name:
        yield {"type": "error", "error": "Model name is required."}
        return
    url = (base_url or _ACTIVE_SETTINGS["ollama_base_url"] or "http://127.0.0.1:11434").rstrip("/")
    try:
        req = urllib.request.Request(
            f"{url}/api/pull",
            data=json.dumps({"name": name, "stream": True}).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "AiLabs/1.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=600) as resp:
            while True:
                raw_line = resp.readline()
                if not raw_line:
                    break
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                total = int(ev.get("total") or 0)
                completed = int(ev.get("completed") or 0)
                pct = round((completed / total) * 100.0, 1) if total > 0 else None
                yield {
                    "type": "progress",
                    "status": ev.get("status") or "",
                    "completed": completed,
                    "total": total,
                    "percent": pct,
                }
        yield {"type": "done", "model": name, "ollama": discover_ollama_models(url)}
    except Exception as exc:  # noqa: BLE001
        yield {"type": "error", "error": str(exc)}


# ============================================================================
# SCHEMA TRANSLATORS & UNIFIED CHAT + TOOL-CALLING CLIENT FOR ALL 4 PROVIDERS
# ============================================================================
def _to_openai_tools(tool_defs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t.get("description", ""),
                "parameters": t.get("parameters", {"type": "object", "properties": {}}),
            },
        }
        for t in tool_defs
    ]


def _clean_gemini_schema(schema: Any) -> Any:
    """Strip JSON-Schema keywords unsupported by Gemini's OpenAPI subset (`$schema`, `additionalProperties`, `default`)."""
    if isinstance(schema, dict):
        out = {}
        for k, v in schema.items():
            if k in ("$schema", "$id", "additionalProperties", "default"):
                continue
            out[k] = _clean_gemini_schema(v)
        return out
    if isinstance(schema, list):
        return [_clean_gemini_schema(x) for x in schema]
    return schema


def _is_large_ollama_model(resolved_model: str) -> bool:
    m_low = resolved_model.lower()
    return any(tag in m_low for tag in ("24b", "27b", "32b", "70b", "72b", "120b"))


def _compact_tool_schema_for_small_ollama(tool_def: Dict[str, Any]) -> Dict[str, Any]:
    """Shorten multi-paragraph descriptions to first sentence for <14B local CPU prefill speed."""
    desc = (tool_def.get("description") or "").strip().split("\n")[0][:140]
    params = tool_def.get("parameters") or {"type": "object", "properties": {}}
    props = {}
    for pk, pv in (params.get("properties") or {}).items():
        if pk in ("toolSummary", "toolAction", "TargetLintErrorIds", "ArtifactMetadata"):
            continue
        p_copy = dict(pv)
        if "description" in p_copy:
            p_copy["description"] = str(p_copy["description"]).split(".")[0][:90]
        props[pk] = p_copy
    req = [r for r in (params.get("required") or []) if r in props]
    return {
        "name": tool_def["name"],
        "description": desc,
        "parameters": {"type": "object", "properties": props, "required": req},
    }


def _extract_clean_user_text(raw_content: str, include_web_results: bool = False) -> str:
    """Strip <USER_REQUEST>/<ADDITIONAL_METADATA> wrappers while preserving RAG, attachments, and optional live web blocks."""
    m = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", raw_content, flags=re.DOTALL)
    req_txt = (m.group(1) if m else raw_content).strip()
    extras: List[str] = []
    if include_web_results:
        for pat in (
            r"<LIVE_INTERNET_SEARCH_RESULTS>.*?</LIVE_INTERNET_SEARCH_RESULTS>",
            r"<LOCAL_KNOWLEDGE_BASE_RESULTS>.*?</LOCAL_KNOWLEDGE_BASE_RESULTS>",
            r"<ATTACHED_FILES>.*?</ATTACHED_FILES>",
        ):
            bm = re.search(pat, raw_content, flags=re.DOTALL)
            if bm:
                extras.append(bm.group(0))
    return (req_txt + ("\n\n" + "\n\n".join(extras) if extras else "")).strip()


def _live_datetime_line() -> str:
    now_local = datetime.now().astimezone()
    now_utc = datetime.now(timezone.utc)
    return (
        f"Current date and time: {now_local.strftime('%A, %B %d, %Y')} "
        f"({now_local.strftime('%I:%M %p %Z')} / {now_utc.strftime('%Y-%m-%d %H:%M UTC')})."
    )


def _match_relevant_skill_lines(system_prompt: str, latest_user: str, max_hits: int = 2) -> List[str]:
    """Progressive disclosure for <14B CPU Ollama: attach only skills explicitly matched by the user's turn."""
    if not latest_user:
        return []
    m = re.search(r"<skills>(.*?)</skills>", system_prompt, flags=re.DOTALL)
    if not m:
        return []
    q_low = latest_user.lower()
    matched: List[str] = []
    for raw in m.group(1).splitlines():
        s = raw.strip()
        if not s.startswith("- "):
            continue
        # Format: `- skill-name (/abs/path/SKILL.md): description`
        name_m = re.match(r"-\s+([a-zA-Z0-9._-]+)\s+\(([^)]+)\):", s)
        if not name_m:
            continue
        slug = name_m.group(1).lower()
        slug_words = [w for w in slug.split("-") if len(w) >= 4]
        if slug in q_low or (len(slug_words) >= 2 and all(w in q_low for w in slug_words[:2])):
            matched.append(s[:240])
            if len(matched) >= max_hits:
                break
    return matched


def _extract_persona_note(system_prompt: str) -> str:
    m = re.search(r"Role Specialization:\s*\n([^\n<]+)", system_prompt)
    return m.group(1).strip() if m else ""


def _compact_system_prompt_for_small_ollama(
    system_prompt: str,
    has_tools: bool = True,
    has_web_context: bool = False,
    matched_skills: Optional[List[str]] = None,
) -> str:
    """Keep system prompt ultra-concise for <14B local CPU models while always providing live date/time & persona."""
    dt_line = _live_datetime_line()
    persona = _extract_persona_note(system_prompt)
    persona_line = f"\nRole & Persona: {persona}" if persona else ""
    if has_web_context and not has_tools:
        return (
            "You are AiLabs, an agentic AI coding assistant with live grounding enabled.\n"
            f"{dt_line}{persona_line}\n"
            "Answer directly and accurately using the provided <LIVE_INTERNET_SEARCH_RESULTS>, "
            "<LOCAL_KNOWLEDGE_BASE_RESULTS>, or <ATTACHED_FILES>. Cite sources clearly."
        )
    if not has_tools:
        return (
            "You are AiLabs, an agentic AI coding assistant. Answer concisely and helpfully.\n"
            f"{dt_line}{persona_line}"
        )
    lines = [dt_line]
    if persona:
        lines.append(f"Role & Persona: {persona}")
    keep_tags = ("Workspace:", "Artifact Directory Path:")
    for raw in system_prompt.splitlines():
        s = raw.strip()
        if any(s.startswith(k) for k in keep_tags) and len(s) < 220:
            lines.append(s)
    if matched_skills:
        lines.append("Matched Skills (read via view_file with IsSkillFile=true):")
        lines.extend(matched_skills)
    header = (
        "You are AiLabs, an agentic AI coding assistant. Use tools directly with exact parameter names "
        "and answer concisely with markdown file:// links."
    )
    return header + "\n" + "\n".join(lines[:10])


def _select_ollama_tools_for_turn(
    tool_defs: List[Dict[str, Any]],
    messages: List[Dict[str, Any]],
    resolved_model: str,
    matched_skills: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """For 24B+ GPU Ollama models, expose all 22 tools simultaneously.
    For compact <14B local CPU models (3B/7B):
      - Purely conversational prompts OR pre-grounded Internet Access turns receive 0 tool schemas so
        CPU prefill finishes in a few seconds instead of burning minutes on unused JSON schemas.
      - Actionable workspace/code/tool prompts receive only the compact, intent-matched tool subset.
    """
    if _is_large_ollama_model(resolved_model):
        return tool_defs

    raw_user_msgs = [str(m.get("content") or "") for m in messages if m.get("role") == "user"]
    latest_raw = raw_user_msgs[-1] if raw_user_msgs else ""
    latest_user = _extract_clean_user_text(latest_raw, include_web_results=False).lower()
    has_prefetched_web = "<LIVE_INTERNET_SEARCH_RESULTS>" in latest_raw
    has_recent_tool_turn = bool(messages and messages[-1].get("role") == "tool")

    # Detect specific workspace/code tool intents from the user's request
    keep: set = set()
    if matched_skills:
        keep.add("view_file")
    if any(k in latest_user for k in ("list_dir", "list ", "ls ", "directory", "folder", "files in", "what files", "show files", "workspace", "repo", "project")):
        keep.update({"list_dir", "view_file"})
    if any(k in latest_user for k in ("view_file", "read ", "open ", "inspect", "show me", "cat ", "skill", "line ", ".py", ".js", ".html", ".css", ".json", ".md", ".sh")):
        keep.update({"view_file", "list_dir"})
    if not has_prefetched_web and "/" in latest_user and not ("http://" in latest_user or "https://" in latest_user):
        keep.update({"view_file", "list_dir"})
    if any(k in latest_user for k in ("find_by_name", "grep", "locate ", "where is", "find all", "find file")):
        keep.update({"find_by_name", "grep_search", "view_file"})
    if any(k in latest_user for k in ("write_to_file", "replace_file", "edit ", "create ", "modify ", "fix ", "refactor", "update ", "save ", "artifact", "patch", "implement", "build ")):
        keep.update({"view_file", "replace_file_content", "write_to_file"})
    if any(k in latest_user for k in ("run_command", "run ", "execute ", "command", "bash", "shell", "terminal", "pytest", "unittest", "git ", "npm ", "python3 ", "curl ")) or re.search(r"\btests?\b", latest_user):
        keep.update({"run_command", "manage_task"})
    if any(k in latest_user for k in ("subagent", "parallel", "teamwork", "researcher", "delegate", "/teamwork")):
        keep.update({"define_subagent", "invoke_subagent", "manage_subagents", "send_message"})
    if any(k in latest_user for k in ("timer", "cron", "schedule", "remind", "background", "kill task", "/schedule")):
        keep.update({"schedule", "manage_task"})
    if any(k in latest_user for k in ("generate_image", "image", "mockup", "icon", "logo", "svg", "diagram")):
        keep.add("generate_image")
    if not has_prefetched_web and any(k in latest_user for k in ("read_url", "http://", "https://", "website", "web search", "browse", "/browser")):
        keep.update({"read_url_content", "search_web"})
    if any(k in latest_user for k in ("mcp", "resource")):
        keep.update({"call_mcp_tool", "list_resources", "read_resource"})
    if any(k in latest_user for k in ("ask_question", "interview", "grill", "permission", "/grill")):
        keep.update({"ask_question", "ask_permission"})
    if any(latest_user.startswith(cmd) for cmd in ("/plan", "/goal", "/owl", "/learn")):
        keep.update({"list_dir", "view_file", "grep_search", "write_to_file"})

    # If we are immediately following a tool result in a ReAct loop, keep only the tools already used
    if has_recent_tool_turn and not keep and not has_prefetched_web:
        for m in messages[-4:]:
            if m.get("role") == "tool" and m.get("name"):
                keep.add(m["name"])

    if not keep:
        return []

    picked = [t for t in tool_defs if t["name"] in keep or t["name"].startswith("mcp_")]
    return [_compact_tool_schema_for_small_ollama(t) for t in picked]


def call_provider_chat(
    messages: List[Dict[str, Any]],
    system_prompt: str,
    tool_defs: List[Dict[str, Any]],
    provider: Optional[str] = None,
    model: Optional[str] = None,
    timeout_sec: float = 300.0,
    on_token: Optional[Any] = None,
    temperature: Optional[float] = None,
    preserve_system_prompt: bool = False,
) -> Dict[str, Any]:
    """Unified multi-provider chat + tool-calling + vision + streaming invocation."""
    prov, resolved_model = resolve_provider_and_model(provider, model or "pro")
    temp = float(_ACTIVE_SETTINGS.get("temperature", 0.0)) if temperature is None else float(temperature)
    num_ctx = int(_ACTIVE_SETTINGS.get("num_ctx", 4096))

    # ------------------------------------------------------------------------
    # 1. OLLAMA (`/api/chat` with native `tools`, vision `images`, & live token streaming)
    # ------------------------------------------------------------------------
    if prov == "ollama":
        base_url = _ACTIVE_SETTINGS["ollama_base_url"].rstrip("/")
        is_large = _is_large_ollama_model(resolved_model)
        latest_user_txt = ""
        has_images = any(bool(m.get("images")) for m in messages[-3:])
        for mm in reversed(messages):
            if mm.get("role") == "user":
                latest_user_txt = _extract_clean_user_text(str(mm.get("content") or ""), include_web_results=False)
                break
        matched_skills = [] if is_large else _match_relevant_skill_lines(system_prompt, latest_user_txt)
        selected_tools = (
            []
            if has_images
            else (_select_ollama_tools_for_turn(tool_defs, messages, resolved_model, matched_skills=matched_skills) if tool_defs else [])
        )
        has_grounding_ctx = any(
            any(tok in str(m.get("content") or "") for tok in ("<LIVE_INTERNET_SEARCH_RESULTS>", "<LOCAL_KNOWLEDGE_BASE_RESULTS>", "<ATTACHED_FILES>"))
            for m in messages[-3:]
        )
        eff_sys = (
            system_prompt
            if (is_large or preserve_system_prompt)
            else _compact_system_prompt_for_small_ollama(
                system_prompt,
                has_tools=bool(selected_tools),
                has_web_context=has_grounding_ctx,
                matched_skills=matched_skills,
            )
        )
        ollama_msgs: List[Dict[str, Any]] = [{"role": "system", "content": eff_sys}]
        src_messages = messages if (is_large or selected_tools) else messages[-8:]
        last_user_idx = max((i for i, mm in enumerate(src_messages) if mm.get("role") == "user"), default=-1)
        for idx, m in enumerate(src_messages):
            role = m["role"]
            img_b64s = [img["data_base64"] for img in (m.get("images") or []) if img.get("data_base64")]
            if not is_large and not selected_tools:
                if role == "tool":
                    continue
                if role == "user":
                    keep_ctx = (idx == last_user_idx)
                    u_msg: Dict[str, Any] = {"role": "user", "content": _extract_clean_user_text(str(m.get("content") or ""), include_web_results=keep_ctx)}
                    if img_b64s:
                        u_msg["images"] = img_b64s
                    ollama_msgs.append(u_msg)
                elif role == "assistant":
                    txt = str(m.get("content") or "").strip()
                    if txt and "Model Connection Notice" not in txt:
                        ollama_msgs.append({"role": "assistant", "content": txt})
                continue

            if role == "user" and not is_large:
                keep_ctx = (idx == last_user_idx)
                u_msg2: Dict[str, Any] = {"role": "user", "content": _extract_clean_user_text(str(m.get("content") or ""), include_web_results=keep_ctx)}
                if img_b64s:
                    u_msg2["images"] = img_b64s
                ollama_msgs.append(u_msg2)
            elif role == "assistant" and m.get("tool_calls"):
                tc_formatted = [
                    {"function": {"name": tc["name"], "arguments": tc.get("arguments") or {}}}
                    for tc in m["tool_calls"]
                ]
                ollama_msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": tc_formatted})
            elif role == "tool":
                ollama_msgs.append({"role": "tool", "content": str(m.get("content") or "")})
            else:
                gen_msg: Dict[str, Any] = {"role": role, "content": str(m.get("content") or "")}
                if role == "user" and img_b64s:
                    gen_msg["images"] = img_b64s
                ollama_msgs.append(gen_msg)

        # True token-by-token streaming when `on_token` is supplied and no tool schemas are active
        use_stream = bool(on_token is not None and not selected_tools)
        payload: Dict[str, Any] = {
            "model": resolved_model,
            "messages": ollama_msgs,
            "stream": use_stream,
            "keep_alive": "30m",
            "options": {"temperature": temp, "num_ctx": num_ctx, "num_predict": 768},
        }
        if selected_tools:
            payload["tools"] = _to_openai_tools(selected_tools)

        req = urllib.request.Request(
            f"{base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        if use_stream:
            chunks_acc: List[str] = []
            think_acc: List[str] = []
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                while True:
                    raw_ln = resp.readline()
                    if not raw_ln:
                        break
                    s_ln = raw_ln.decode("utf-8", errors="ignore").strip()
                    if not s_ln:
                        continue
                    try:
                        ev = json.loads(s_ln)
                    except Exception:
                        continue
                    ev_msg = ev.get("message") or {}
                    tok = ev_msg.get("content") or ""
                    th = ev_msg.get("thinking") or ""
                    if th:
                        think_acc.append(th)
                    if tok:
                        chunks_acc.append(tok)
                        try:
                            on_token(tok)
                        except Exception:
                            break
                    if ev.get("done"):
                        break
            raw_content = "".join(chunks_acc)
            thinking = "".join(think_acc).strip()
            think_match = re.search(r"<think>(.*?)</think>", raw_content, flags=re.DOTALL)
            if think_match:
                thinking = (thinking + "\n" + think_match.group(1).strip()).strip()
                raw_content = re.sub(r"<think>.*?</think>", "", raw_content, flags=re.DOTALL).strip()
            return {
                "provider": "ollama",
                "model": resolved_model,
                "thinking": thinking,
                "content": raw_content,
                "tool_calls": [],
            }

        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as http_err:
            err_body = http_err.read().decode("utf-8", errors="ignore")
            # Models that do not support native `tools` in Ollama return HTTP 400 ("does not support tools")
            if http_err.code == 400 and "tool" in err_body.lower() and "tools" in payload:
                payload.pop("tools", None)
                req2 = urllib.request.Request(
                    f"{base_url}/api/chat",
                    data=json.dumps(payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req2, timeout=timeout_sec) as resp2:
                    body = json.loads(resp2.read().decode("utf-8"))
            else:
                raise RuntimeError(f"Ollama HTTP {http_err.code}: {err_body}") from http_err

        msg = body.get("message") or {}
        raw_content = msg.get("content") or ""
        thinking = msg.get("thinking") or ""
        # Extract <think>...</think> blocks if emitted inline by reasoning models (e.g. deepseek-r1 / qwen3)
        think_match = re.search(r"<think>(.*?)</think>", raw_content, flags=re.DOTALL)
        if think_match:
            thinking = (thinking + "\n" + think_match.group(1).strip()).strip()
            raw_content = re.sub(r"<think>.*?</think>", "", raw_content, flags=re.DOTALL).strip()

        parsed_calls: List[Dict[str, Any]] = []
        for idx, tc in enumerate(msg.get("tool_calls") or []):
            fn = tc.get("function") or {}
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}
            if fn.get("name"):
                parsed_calls.append(
                    {
                        "id": f"call_{uuid.uuid4().hex[:8]}_{idx}",
                        "name": fn["name"],
                        "arguments": args,
                    }
                )

        # Fallback for Ollama models (e.g., llama3.2, mistral, deepseek) that wrap JSON tool calls in ```json ... ```
        if not parsed_calls and tool_defs and raw_content:
            valid_names = {t["name"] for t in tool_defs}
            candidate_str = raw_content.strip()
            fenced = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", candidate_str, flags=re.DOTALL)
            if fenced:
                candidate_str = fenced.group(1).strip()
            if candidate_str.startswith("{") or candidate_str.startswith("["):
                try:
                    decoded = json.loads(candidate_str)
                    items = decoded if isinstance(decoded, list) else [decoded]
                    for idx, item in enumerate(items):
                        if isinstance(item, dict) and item.get("name") in valid_names:
                            c_args = item.get("arguments") if "arguments" in item else item.get("parameters", {})
                            if isinstance(c_args, str):
                                try:
                                    c_args = json.loads(c_args)
                                except Exception:
                                    c_args = {}
                            parsed_calls.append(
                                {
                                    "id": f"call_{uuid.uuid4().hex[:8]}_{idx}",
                                    "name": item["name"],
                                    "arguments": c_args if isinstance(c_args, dict) else {},
                                }
                            )
                    if parsed_calls:
                        raw_content = ""
                except Exception:
                    pass

        return {
            "provider": "ollama",
            "model": resolved_model,
            "thinking": thinking,
            "content": raw_content,
            "tool_calls": parsed_calls,
        }

    # ------------------------------------------------------------------------
    # 2. GOOGLE API MODELS — GEMINI (`generateContent` + `functionDeclarations`)
    # ------------------------------------------------------------------------
    if prov == "google":
        api_key = get_provider_api_key("google")
        if not api_key:
            raise ValueError("Google Gemini API key not set. Paste GEMINI_API_KEY in Model House or set it in .env.")
        base_url = PROVIDER_CATALOG["google"]["default_base_url"]
        contents: List[Dict[str, Any]] = []
        for m in messages:
            role = m["role"]
            if role == "user":
                u_parts: List[Dict[str, Any]] = [{"text": str(m.get("content") or "")}]
                for img in m.get("images") or []:
                    if img.get("data_base64"):
                        u_parts.append({"inlineData": {"mimeType": img.get("mime_type") or "image/png", "data": img["data_base64"]}})
                contents.append({"role": "user", "parts": u_parts})
            elif role == "assistant":
                parts: List[Dict[str, Any]] = []
                if m.get("content"):
                    parts.append({"text": str(m["content"])})
                for tc in m.get("tool_calls") or []:
                    parts.append({"functionCall": {"name": tc["name"], "args": tc.get("arguments") or {}}})
                if parts:
                    contents.append({"role": "model", "parts": parts})
            elif role == "tool":
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "functionResponse": {
                                    "name": m.get("name") or "tool",
                                    "response": {"result": str(m.get("content") or "")},
                                }
                            }
                        ],
                    }
                )

        g_body: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": temp},
        }
        if tool_defs:
            g_body["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": t["name"],
                            "description": t.get("description", ""),
                            "parameters": _clean_gemini_schema(t.get("parameters", {"type": "object", "properties": {}})),
                        }
                        for t in tool_defs
                    ]
                }
            ]

        req = urllib.request.Request(
            f"{base_url}/models/{resolved_model}:generateContent?key={api_key}",
            data=json.dumps(g_body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            g_res = json.loads(resp.read().decode("utf-8"))

        cands = g_res.get("candidates") or []
        parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
        text_chunks: List[str] = []
        think_chunks: List[str] = []
        g_calls: List[Dict[str, Any]] = []
        for idx, p in enumerate(parts):
            if p.get("thought") and p.get("text"):
                think_chunks.append(p["text"])
            elif "text" in p:
                text_chunks.append(p["text"])
            if "functionCall" in p:
                fc = p["functionCall"]
                g_calls.append(
                    {
                        "id": f"gcall_{uuid.uuid4().hex[:8]}_{idx}",
                        "name": fc["name"],
                        "arguments": fc.get("args") or {},
                    }
                )
        return {
            "provider": "google",
            "model": resolved_model,
            "thinking": "\n".join(think_chunks).strip(),
            "content": "\n".join(text_chunks).strip(),
            "tool_calls": g_calls,
        }

    # ------------------------------------------------------------------------
    # 3. ANTHROPIC CLAUDE API (`/v1/messages` + `tool_use` / `tool_result`)
    # ------------------------------------------------------------------------
    if prov == "claude":
        api_key = get_provider_api_key("claude")
        if not api_key:
            raise ValueError("Anthropic API key not set. Paste ANTHROPIC_API_KEY in Model House or set it in .env.")
        base_url = PROVIDER_CATALOG["claude"]["default_base_url"]
        c_msgs: List[Dict[str, Any]] = []
        for m in messages:
            role = m["role"]
            if role == "user":
                u_imgs = [img for img in (m.get("images") or []) if img.get("data_base64")]
                if u_imgs:
                    c_blocks: List[Dict[str, Any]] = [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": img.get("mime_type") or "image/png",
                                "data": img["data_base64"],
                            },
                        }
                        for img in u_imgs
                    ]
                    c_blocks.append({"type": "text", "text": str(m.get("content") or "")})
                    c_msgs.append({"role": "user", "content": c_blocks})
                else:
                    c_msgs.append({"role": "user", "content": str(m.get("content") or "")})
            elif role == "assistant":
                blocks: List[Dict[str, Any]] = []
                if m.get("content"):
                    blocks.append({"type": "text", "text": str(m["content"])})
                for tc in m.get("tool_calls") or []:
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": tc.get("id") or f"toolu_{uuid.uuid4().hex[:10]}",
                            "name": tc["name"],
                            "input": tc.get("arguments") or {},
                        }
                    )
                if blocks:
                    c_msgs.append({"role": "assistant", "content": blocks})
            elif role == "tool":
                c_msgs.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": m.get("tool_call_id") or "toolu_default",
                                "content": str(m.get("content") or ""),
                            }
                        ],
                    }
                )

        c_body: Dict[str, Any] = {
            "model": resolved_model,
            "max_tokens": 4096,
            "temperature": temp,
            "system": system_prompt,
            "messages": c_msgs,
        }
        if tool_defs:
            c_body["tools"] = [
                {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "input_schema": t.get("parameters", {"type": "object", "properties": {}}),
                }
                for t in tool_defs
            ]

        req = urllib.request.Request(
            f"{base_url}/messages",
            data=json.dumps(c_body).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            c_res = json.loads(resp.read().decode("utf-8"))

        text_out: List[str] = []
        think_out: List[str] = []
        c_calls: List[Dict[str, Any]] = []
        for blk in c_res.get("content") or []:
            btype = blk.get("type")
            if btype == "thinking":
                think_out.append(blk.get("thinking", ""))
            elif btype == "text":
                text_out.append(blk.get("text", ""))
            elif btype == "tool_use":
                c_calls.append(
                    {
                        "id": blk.get("id") or f"toolu_{uuid.uuid4().hex[:8]}",
                        "name": blk["name"],
                        "arguments": blk.get("input") or {},
                    }
                )
        return {
            "provider": "claude",
            "model": resolved_model,
            "thinking": "\n".join(think_out).strip(),
            "content": "\n".join(text_out).strip(),
            "tool_calls": c_calls,
        }

    # ------------------------------------------------------------------------
    # 4. OPENAI API (`/v1/chat/completions` + `tools` / `tool_calls`)
    # ------------------------------------------------------------------------
    api_key = get_provider_api_key("openai")
    if not api_key:
        raise ValueError("OpenAI API key not set. Paste OPENAI_API_KEY in Model House or set it in .env.")
    base_url = PROVIDER_CATALOG["openai"]["default_base_url"]
    o_msgs: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for m in messages:
        role = m["role"]
        if role == "assistant" and m.get("tool_calls"):
            o_msgs.append(
                {
                    "role": "assistant",
                    "content": m.get("content") or None,
                    "tool_calls": [
                        {
                            "id": tc.get("id") or f"call_{uuid.uuid4().hex[:8]}",
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": json.dumps(tc.get("arguments") or {}),
                            },
                        }
                        for tc in m["tool_calls"]
                    ],
                }
            )
        elif role == "tool":
            o_msgs.append(
                {
                    "role": "tool",
                    "tool_call_id": m.get("tool_call_id") or "call_default",
                    "content": str(m.get("content") or ""),
                }
            )
        else:
            u_imgs = [img for img in (m.get("images") or []) if img.get("data_base64")] if role == "user" else []
            if u_imgs:
                o_parts: List[Dict[str, Any]] = [{"type": "text", "text": str(m.get("content") or "")}]
                for img in u_imgs:
                    mime = img.get("mime_type") or "image/png"
                    o_parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{img['data_base64']}"}})
                o_msgs.append({"role": "user", "content": o_parts})
            else:
                o_msgs.append({"role": role, "content": str(m.get("content") or "")})

    o_body: Dict[str, Any] = {
        "model": resolved_model,
        "messages": o_msgs,
    }
    if not resolved_model.startswith("o"):
        o_body["temperature"] = temp
    if tool_defs:
        o_body["tools"] = _to_openai_tools(tool_defs)

    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(o_body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        o_res = json.loads(resp.read().decode("utf-8"))

    choice = ((o_res.get("choices") or [{}])[0]).get("message") or {}
    o_calls: List[Dict[str, Any]] = []
    for tc in choice.get("tool_calls") or []:
        fn = tc.get("function") or {}
        raw_args = fn.get("arguments") or "{}"
        try:
            parsed_a = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
        except Exception:
            parsed_a = {}
        o_calls.append(
            {
                "id": tc.get("id") or f"call_{uuid.uuid4().hex[:8]}",
                "name": fn.get("name", ""),
                "arguments": parsed_a,
            }
        )
    return {
        "provider": "openai",
        "model": resolved_model,
        "thinking": choice.get("reasoning_content") or "",
        "content": choice.get("content") or "",
        "tool_calls": o_calls,
    }
