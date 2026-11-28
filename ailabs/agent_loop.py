"""AiLabs Full ReAct Agentic Loop, System Prompt Composer, Slash Commands & Subagent Runner."""

from __future__ import annotations

import json
import os
import platform
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ailabs.brain import (
    APP_DATA_DIR,
    BRAIN_ROOT,
    append_transcript_step,
    auto_title_conversation_if_default,
    build_llm_messages_with_compaction,
    drain_inbox_messages,
    enqueue_message,
    ensure_conversation_brain,
    list_conversation_artifacts,
    load_conversation_metadata,
    save_conversation_metadata,
    utc_now_iso,
)
from ailabs.customizations import discover_all_customizations, run_lifecycle_hooks
from ailabs.knowledge_base import format_knowledge_context, search_knowledge_base
from ailabs.mcp_hub import sync_mcp_servers
from ailabs.providers import call_provider_chat, resolve_provider_and_model
from ailabs.sidecars import list_sidecars
from ailabs.tools import (
    execute_native_tool,
    fetch_url_text,
    get_native_tool_declarations,
    get_session_subagent_def,
    live_web_search,
    mark_subagent_finished,
)

SLASH_COMMANDS: Dict[str, str] = {
    "/plan": "Create a structured step-by-step implementation_plan.md artifact in the conversation artifact directory before making code edits, and highlight key architectural decisions.",
    "/goal": "Execute thoroughly in autonomous goal mode: verify all edge cases, run tests via `run_command`, and do not stop until the objective is verified end-to-end.",
    "/schedule": "Use the `schedule` tool (or configure a recurring sidecar in `sidecars/`) to set up the requested timer or cron workflow.",
    "/grill-me": "Interview me interactively using `ask_question` to resolve any underspecified design trade-offs before writing code.",
    "/learn": "Synthesize the lesson or convention we solved into a reusable `SKILL.md` or `.ailabs/rules/` rule so future sessions inherit it automatically.",
    "/owl": "Apply deep multi-perspective architectural analysis, threat/failure-mode modeling, and rigorous empirical verification.",
    "/teamwork-preview": "Decompose the project into parallel tracks and spawn specialized subagents via `invoke_subagent` (`research` / `self` / custom) to collaborate.",
    "/browser": "Inspect web documentation or live local HTTP endpoints using `read_url_content` and `search_web`.",
}

PERSONA_PRESETS: Dict[str, Dict[str, str]] = {
    "default": {
        "label": "Default Assistant",
        "prompt": "",
    },
    "code_reviewer": {
        "label": "Senior Code Reviewer",
        "prompt": "Act as a strict senior staff engineer performing a code review. Highlight correctness bugs, edge cases, security weaknesses, and concrete fixes concisely.",
    },
    "appsec_auditor": {
        "label": "AppSec & Blue Team",
        "prompt": "Act as a defensive Application Security and Blue Team analyst. Map findings to OWASP/CWE controls and recommend pragmatic engineering mitigations.",
    },
    "architect": {
        "label": "Systems Architect",
        "prompt": "Act as a principal systems architect. Emphasize clean boundaries, failure modes, latency/scalability trade-offs, and clear structure.",
    },
    "concise": {
        "label": "Ultra-Concise",
        "prompt": "Be maximally concise and direct. Answer in crisp bullet points or minimal code without filler.",
    },
}


def compose_agent_system_prompt(
    conversation_id: str,
    workspace_dir: Path,
    customizations: Dict[str, Any],
    mcp_sync: Dict[str, Any],
    extra_role_prompt: str = "",
) -> str:
    """Compose the complete XML-structured Agentic IDE System Prompt with Progressive Disclosure."""
    artifact_dir = BRAIN_ROOT / conversation_id
    now_local = datetime.now().astimezone()
    now_utc = datetime.now(timezone.utc)
    live_dt = f"{now_local.strftime('%A, %B %d, %Y %I:%M %p %Z')} ({now_utc.strftime('%Y-%m-%dT%H:%M:%SZ')})"

    # 1. Rules (`always_on` in full; `model_decision` progressive summary)
    always_rules = [r for r in customizations["rules"] if r.get("trigger") != "model_decision"]
    on_demand_rules = [r for r in customizations["rules"] if r.get("trigger") == "model_decision"]
    rules_block = ""
    if always_rules or on_demand_rules:
        parts = ["<rules>"]
        for r in always_rules:
            parts.append(f"## Rule: {r['name']} ({r['scope']})\n{r['content']}")
        if on_demand_rules:
            parts.append("## On-Demand Rules (Read via `view_file` when relevant):")
            for r in on_demand_rules:
                parts.append(f"- {r['name']} ({r['path']}): {r['description']}")
        parts.append("</rules>")
        rules_block = "\n".join(parts)

    # 2. MCP Servers (Eager + Lazy schema paths)
    mcp_lines = [
        "<mcp_servers>",
        f"Each MCP server has a schema directory `{mcp_sync['schema_root']}/<serverName>` containing `<toolName>.json`.",
        "Call eager tools (`mcp_<serverName>_<toolName>`) directly; for lazy tools, read `<toolName>.json` with `view_file` then invoke `call_mcp_tool`.",
    ]
    for srv_name, srv_tools in mcp_sync["servers"].items():
        mcp_lines.append(f"# {srv_name}\nEager: {', '.join(srv_tools['eager']) or '(none)'}\nLazy: {', '.join(srv_tools['lazy']) or '(none)'}")
    mcp_lines.append("</mcp_servers>")

    # 3. Progressive-Disclosure Skills (`name` + `description` + exact `SKILL.md` path ONLY!)
    skill_lines = [
        "<skills>",
        "When a skill is relevant to the user's request, read its `SKILL.md` instructions first using `view_file` (`IsSkillFile=true`).",
        "Available skills:",
    ]
    for s in customizations["skills"]:
        skill_lines.append(f"- {s['name']} ({s['path']}): {s['description']}")
    skill_lines.append("</skills>")

    # 4. Plugins & Subagents
    plugin_lines = ["<plugins>"] + [
        f"- {p['name']} (file://{p['path']}): {p['description']} [skills: {', '.join(p['skills'])}]"
        for p in customizations["plugins"]
    ] + ["</plugins>"]

    sub_lines = [
        "<subagents>",
        "Available subagents via `invoke_subagent`:",
        "- self: Inherits the parent agent's full toolset, customizations, and model.",
        "- research: Read-only research subagent for exploring codebases, logs, and web docs without cluttering main context.",
    ]
    for ca in customizations["agents"]:
        sub_lines.append(f"- {ca['name']}: {ca.get('description', '')}")
    sub_lines.append("</subagents>")

    slash_lines = ["<slash_commands>"] + [f"- {k}: {v}" for k, v in SLASH_COMMANDS.items()] + ["</slash_commands>"]

    sections = [
        "<identity>\nYou are AiLabs, a powerful agentic AI coding assistant and autonomous software engineering partner.\n"
        "You pair-program with the USER to build, debug, refactor, verify, and orchestrate software systems.\n"
        + (f"\nRole Specialization:\n{extra_role_prompt}\n" if extra_role_prompt else "")
        + "</identity>",
        f"<user_information>\nOS: {platform.system().lower()}\nCurrent Date & Time: {live_dt}\nActive Workspace: {workspace_dir}\n"
        f"App Data Directory: {APP_DATA_DIR}\nConversation ID: {conversation_id}\n</user_information>",
        rules_block,
        "\n".join(mcp_lines),
        "\n".join(skill_lines),
        "\n".join(plugin_lines),
        "\n".join(sub_lines),
        "<agent_api>\nCLI tool `./bin/agentapi` supports: `get-conversation-metadata <id>`, `new-conversation [--model=pro|flash|flash_lite] <prompt>`, and `send-message <recipient_id> <content>`.\n</agent_api>",
        f"<conversation_transcript>\nTranscripts are stored in `{artifact_dir / '.system_generated/logs/transcript.jsonl'}` and `transcript_full.jsonl`.\n</conversation_transcript>",
        f"<artifacts>\nWrite structured markdown reports, plans, Mermaid diagrams, and diffs to `{artifact_dir}` (scratch scripts go in `{artifact_dir / 'scratch'}`).\n</artifacts>",
        "\n".join(slash_lines),
        "<communication_style>\n- Keep responses concise and well-structured in GitHub-flavored Markdown.\n"
        "- Format all file and symbol references as clickable `file://` links (e.g. [server.py](file:///abs/path/server.py#L10-L20)).\n</communication_style>",
    ]
    return "\n\n".join(s for s in sections if s)


def _expand_slash_command(user_text: str) -> str:
    stripped = user_text.strip()
    for cmd, instruction in SLASH_COMMANDS.items():
        if stripped == cmd or stripped.startswith(cmd + " "):
            remainder = stripped[len(cmd) :].strip()
            return f"[Slash Command `{cmd}` Activated: {instruction}]\n\n{remainder or 'Proceed with this mode.'}"
    return user_text


def _run_subagent_background(
    sub_cid: str,
    parent_cid: str,
    type_name: str,
    prompt: str,
    sub_ws: Path,
) -> None:
    """Execute an invoked subagent in its own conversation context and report back to `parent_cid`."""
    try:
        parent_meta = load_conversation_metadata(parent_cid)
        sub_meta = load_conversation_metadata(sub_cid)
        prov, mod = resolve_provider_and_model(
            parent_meta.get("provider"),
            sub_meta.get("model", "inherit"),
            parent_provider=parent_meta.get("provider"),
            parent_model=parent_meta.get("model"),
        )
        sub_meta["provider"] = prov
        sub_meta["model"] = mod
        save_conversation_metadata(sub_meta)

        enable_write = type_name == "self"
        enable_mcp = type_name == "self"
        enable_subs = type_name == "self"
        role_prompt = "You are a read-only research subagent. Gather exact facts, file paths, and line numbers and summarize concisely."

        # Check session-defined subagents AND discovered file-based custom agents (shared/personal/builtin)
        custom_def = get_session_subagent_def(parent_cid, type_name)
        if not custom_def:
            discovered = discover_all_customizations(sub_ws)
            custom_def = next((a for a in discovered["agents"] if a.get("name") == type_name), None)

        if custom_def:
            enable_write = bool(custom_def.get("enable_write_tools", False))
            enable_mcp = bool(custom_def.get("enable_mcp_tools", False))
            enable_subs = bool(custom_def.get("enable_subagent_tools", False))
            role_prompt = str(custom_def.get("system_prompt", ""))

        res = run_agent_turn(
            conversation_id=sub_cid,
            user_message=prompt,
            provider=prov,
            model=mod,
            enable_write_tools=enable_write,
            enable_mcp_tools=enable_mcp,
            enable_subagent_tools=enable_subs,
            extra_role_prompt=role_prompt,
            max_steps=6,
        )
        mark_subagent_finished(sub_cid, state="idle", detail="Completed")
        enqueue_message(
            recipient_id=parent_cid,
            sender_id=sub_cid,
            title=f"Subagent ({type_name}) completed",
            content=res.get("assistant_reply", "Subagent completed task."),
            auto_wakeup=True,
        )
    except Exception as exc:  # noqa: BLE001
        mark_subagent_finished(sub_cid, state="errored", detail=str(exc))
        enqueue_message(
            recipient_id=parent_cid,
            sender_id=sub_cid,
            title=f"Subagent ({type_name}) error",
            content=f"Subagent encountered an error: {exc}",
            auto_wakeup=True,
        )


# Reactive Wakeup Engine (resumes idle conversations automatically when enabled in server mode)
_AUTO_WAKEUP_ENABLED = False


def enable_reactive_wakeup_daemon(enabled: bool = True) -> None:
    global _AUTO_WAKEUP_ENABLED
    _AUTO_WAKEUP_ENABLED = enabled


def _reactive_wakeup_listener(recipient_id: str, sender_id: str, msg: Dict[str, Any], auto_wakeup: bool) -> None:
    if not _AUTO_WAKEUP_ENABLED or not auto_wakeup:
        return
    meta = load_conversation_metadata(recipient_id)
    if meta.get("state") != "idle":
        return

    import threading as _th

    def _resume() -> None:
        run_agent_turn(
            conversation_id=recipient_id,
            user_message="[Reactive wakeup: process newly arrived background task / subagent / scheduled messages in context.]",
            max_steps=6,
        )

    _th.Thread(target=_resume, daemon=True).start()


from ailabs.brain import register_message_listener as _reg_listener  # noqa: E402
_reg_listener(_reactive_wakeup_listener)


def _format_web_grounding_block(search_payload: Dict[str, Any], fetched_pages: List[Dict[str, Any]]) -> str:
    """Build a compact, citation-ready live internet block for local & cloud LLMs."""
    lines = [
        "<LIVE_INTERNET_SEARCH_RESULTS>",
        f"Current Date: {search_payload.get('current_date', '')} ({search_payload.get('current_time_local', '')} / {search_payload.get('retrieved_at_utc', '')})",
        f"Query: {search_payload.get('query', '')}",
    ]
    hits = search_payload.get("results") or []
    if hits:
        lines.append("Top Live Web Results:")
        for idx, h in enumerate(hits[:5], start=1):
            lines.append(f"{idx}. [{h.get('title', 'Result')}]({h.get('url', '')}) — {h.get('snippet', '')}")
    else:
        lines.append("No web snippets returned (network may be offline); use the Current Date above.")
    for pg in fetched_pages:
        if pg.get("ok") and pg.get("content"):
            lines.append(f"\nFetched Page [{pg.get('title', pg['url'])}]({pg['url']}):\n{pg['content'][:1600]}")
    lines.append("</LIVE_INTERNET_SEARCH_RESULTS>")
    return "\n".join(lines)


def run_agent_turn(
    conversation_id: str,
    user_message: str,
    active_file: Optional[str] = None,
    cursor_line: Optional[int] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    workspace_override: Optional[str] = None,
    enable_write_tools: bool = True,
    enable_mcp_tools: bool = True,
    enable_subagent_tools: bool = True,
    extra_role_prompt: str = "",
    max_steps: int = 10,
    internet_access: bool = False,
    knowledge_base: bool = False,
    persona: str = "default",
    custom_system_prompt: str = "",
    attachments: Optional[List[Dict[str, Any]]] = None,
    on_event: Optional[Any] = None,
) -> Dict[str, Any]:
    """Execute a complete multi-step ReAct agent turn across Ollama, Gemini, Claude, or OpenAI with optional SSE streaming."""
    def _emit(ev: Dict[str, Any]) -> None:
        if on_event is not None:
            try:
                on_event(ev)
            except Exception:
                pass

    meta = ensure_conversation_brain(conversation_id)
    if workspace_override:
        meta["workspace"] = str(Path(workspace_override).expanduser().resolve())
    prov, resolved_model = resolve_provider_and_model(provider or meta.get("provider"), model or meta.get("model") or "pro")
    meta["provider"] = prov
    meta["model"] = resolved_model
    meta["state"] = "running"
    meta["pending_question"] = None
    save_conversation_metadata(meta)

    # Auto-title fresh conversations from the user's first prompt
    auto_title = auto_title_conversation_if_default(conversation_id, user_message)

    ws_dir = Path(meta["workspace"]).resolve()
    ws_dir.mkdir(parents=True, exist_ok=True)

    # 1. Drain any reactive wakeup messages (from subagents, timers, or background tasks)
    inbox_msgs = drain_inbox_messages(conversation_id)
    for im in inbox_msgs:
        append_transcript_step(
            conversation_id=conversation_id,
            source=im["sender"],
            step_type="SYSTEM_WAKEUP",
            content=f"[{im['timestamp']}] From {im['sender']} ({im.get('title','update')}):\n{im['content']}",
        )

    # 2. Process attached text files & vision images
    text_attach_blocks: List[str] = []
    turn_images: List[Dict[str, str]] = []
    for att in attachments or []:
        aname = str(att.get("name") or "file").strip()
        mime = str(att.get("mime_type") or "").strip().lower()
        if mime.startswith("image/") and att.get("data_base64"):
            b64_raw = str(att["data_base64"])
            if "," in b64_raw and b64_raw.startswith("data:"):
                b64_raw = b64_raw.split(",", 1)[1]
            turn_images.append({"name": aname, "mime_type": mime, "data_base64": b64_raw})
        elif att.get("content_text"):
            snippet = str(att["content_text"])[:16000]
            text_attach_blocks.append(f"--- File: {aname} ---\n{snippet}")

    attach_wrapper = ""
    if text_attach_blocks:
        attach_wrapper = "<ATTACHED_FILES>\n" + "\n\n".join(text_attach_blocks) + "\n</ATTACHED_FILES>"
    if turn_images:
        img_names = ", ".join(im["name"] for im in turn_images)
        attach_wrapper = (attach_wrapper + f"\n[Attached image(s): {img_names}]").strip()

    # Record `<USER_REQUEST>` + `<ADDITIONAL_METADATA>` into transcript
    now_local = datetime.now().astimezone()
    expanded_req = _expand_slash_command(user_message)
    add_meta_lines = [
        f"The current date and time is: {now_local.strftime('%A, %B %d, %Y %I:%M %p %Z')} (UTC: {utc_now_iso()})."
    ]
    if active_file:
        add_meta_lines.append(f"Open file in editor: {active_file}" + (f" (cursor line {cursor_line})" if cursor_line else ""))
    formatted_user_turn = (
        f"<USER_REQUEST>\n{expanded_req}\n</USER_REQUEST>\n"
        + (f"{attach_wrapper}\n" if attach_wrapper else "")
        + "<ADDITIONAL_METADATA>\n"
        + "\n".join(add_meta_lines)
        + "\n</ADDITIONAL_METADATA>"
    )
    append_transcript_step(
        conversation_id=conversation_id,
        source="USER_EXPLICIT",
        step_type="USER_INPUT",
        content=formatted_user_turn,
    )

    # 3. Discover workspace customizations & compose role/persona system prompt
    customizations = discover_all_customizations(ws_dir, active_file=active_file)
    mcp_sync = sync_mcp_servers(customizations["mcp_servers"]) if enable_mcp_tools else {"schema_root": "", "eager_tool_defs": [], "servers": {}}
    persona_prompt = (PERSONA_PRESETS.get((persona or "default").lower()) or {}).get("prompt") or ""
    combined_role = "\n".join(p for p in (persona_prompt, custom_system_prompt.strip(), extra_role_prompt.strip()) if p)
    sys_prompt = compose_agent_system_prompt(conversation_id, ws_dir, customizations, mcp_sync, extra_role_prompt=combined_role)

    tool_defs = get_native_tool_declarations(
        enable_write=enable_write_tools,
        enable_mcp=enable_mcp_tools,
        enable_subagents=enable_subagent_tools,
    ) + mcp_sync["eager_tool_defs"]

    executed_steps: List[Dict[str, Any]] = []
    final_reply = ""
    final_thinking = ""
    grounding_blocks: List[str] = []

    # 3a. Optional Local RAG Knowledge Base retrieval
    raw_stripped = user_message.strip()
    if knowledge_base and raw_stripped:
        _emit({"type": "status", "text": "Searching local RAG Knowledge Base..."})
        kb_res = search_knowledge_base(raw_stripped, top_k=4)
        kb_block = format_knowledge_context(kb_res)
        if kb_block:
            grounding_blocks.append(kb_block)
            kb_step = append_transcript_step(
                conversation_id=conversation_id,
                source="SYSTEM",
                step_type="PLANNER_RESPONSE",
                content="",
                tool_calls=[{"id": "kb_search_0", "name": "knowledge_base_search", "arguments": {"query": raw_stripped}}],
                tool_results=[
                    {
                        "id": "kb_search_0",
                        "name": "knowledge_base_search",
                        "arguments": {"query": raw_stripped},
                        "output": json.dumps(kb_res, indent=2),
                    }
                ],
            )
            executed_steps.append(kb_step)

    # 3b. Pre-flight Live Internet Access (when 🌐 Internet Access button is ON or /browser is used)
    wants_web = bool(internet_access) or raw_stripped.startswith("/browser") or raw_stripped.startswith("/web ")
    if wants_web and raw_stripped:
        _emit({"type": "status", "text": "Searching live web..."})
        clean_q = re.sub(r"^/(browser|web)\s*", "", raw_stripped).strip()
        pasted_urls = re.findall(r"https?://[^\s<>)\"']+", clean_q)[:2]
        search_q = re.sub(r"https?://[^\s<>)\"']+", "", clean_q).strip() or (pasted_urls[0] if pasted_urls else clean_q)

        web_tool_calls: List[Dict[str, Any]] = []
        web_tool_results: List[Dict[str, Any]] = []
        search_payload = live_web_search(search_q, max_results=5)
        web_tool_calls.append({"id": "web_search_0", "name": "search_web", "arguments": {"query": search_q}})
        web_tool_results.append(
            {
                "id": "web_search_0",
                "name": "search_web",
                "arguments": {"query": search_q},
                "output": json.dumps(search_payload, indent=2),
            }
        )
        fetched_pages: List[Dict[str, Any]] = []
        for u_idx, p_url in enumerate(pasted_urls):
            pg = fetch_url_text(p_url, max_chars=2500)
            fetched_pages.append(pg)
            web_tool_calls.append({"id": f"web_read_{u_idx}", "name": "read_url_content", "arguments": {"Url": p_url}})
            web_tool_results.append(
                {
                    "id": f"web_read_{u_idx}",
                    "name": "read_url_content",
                    "arguments": {"Url": p_url},
                    "output": pg.get("content") or json.dumps(pg, indent=2),
                }
            )

        web_step = append_transcript_step(
            conversation_id=conversation_id,
            source="SYSTEM",
            step_type="PLANNER_RESPONSE",
            content="",
            tool_calls=web_tool_calls,
            tool_results=web_tool_results,
        )
        executed_steps.append(web_step)
        grounding_blocks.append(_format_web_grounding_block(search_payload, fetched_pages))

    combined_grounding = "\n\n".join(grounding_blocks)

    for _step in range(max_steps):
        llm_messages = build_llm_messages_with_compaction(conversation_id)
        # Attach grounding blocks & image attachments onto the latest user turn in-memory
        if combined_grounding or turn_images:
            for idx in range(len(llm_messages) - 1, -1, -1):
                if llm_messages[idx].get("role") == "user":
                    llm_messages[idx] = dict(llm_messages[idx])
                    if combined_grounding:
                        llm_messages[idx]["content"] = f"{llm_messages[idx].get('content', '')}\n\n{combined_grounding}"
                    if turn_images and _step == 0:
                        llm_messages[idx]["images"] = turn_images
                    break

        streamed_any_token = False

        def _on_tok(tok: str) -> None:
            nonlocal streamed_any_token
            streamed_any_token = True
            _emit({"type": "token", "text": tok})

        _emit({"type": "status", "text": f"Generating with {prov} / {resolved_model}..."})
        try:
            llm_resp = call_provider_chat(
                messages=llm_messages,
                system_prompt=sys_prompt,
                tool_defs=tool_defs,
                provider=prov,
                model=resolved_model,
                on_token=_on_tok if on_event is not None else None,
            )
        except Exception as llm_exc:  # noqa: BLE001
            final_reply = (
                f"> [!WARNING]\n"
                f"> **Model Connection Notice (`{prov}` / `{resolved_model}`):** {llm_exc}\n\n"
                f"Configure an API key in **Settings** (Google Gemini, Claude, OpenAI) "
                f"or select an installed local **Ollama** model (`http://127.0.0.1:11434`)."
            )
            append_transcript_step(
                conversation_id=conversation_id,
                source="MODEL",
                step_type="PLANNER_RESPONSE",
                status="ERROR",
                content=final_reply,
            )
            if not streamed_any_token:
                _emit({"type": "token", "text": final_reply})
            break

        thinking = llm_resp.get("thinking") or ""
        content = llm_resp.get("content") or ""
        tcalls = llm_resp.get("tool_calls") or []
        final_thinking = thinking or final_thinking

        if not tcalls:
            final_reply = content
            append_transcript_step(
                conversation_id=conversation_id,
                source="MODEL",
                step_type="PLANNER_RESPONSE",
                content=content,
                thinking=thinking,
            )
            if on_event is not None and not streamed_any_token and content:
                _emit({"type": "token", "text": content})
            break

        # Execute every tool call with PreToolUse & PostToolUse lifecycle hooks!
        tool_results_out: List[Dict[str, Any]] = []
        import difflib

        paused_for_modal = False
        for tc in tcalls:
            tname = tc["name"]
            targs = tc.get("arguments") or {}
            tc_id = tc.get("id") or "call_1"
            _emit({"type": "status", "text": f"Running tool: {tname}..."})
            _emit({"type": "tool_start", "id": tc_id, "name": tname, "arguments": targs})

            target_edit_path: Optional[Path] = None
            before_edit_txt: Optional[str] = None
            if tname in ("write_to_file", "replace_file_content", "multi_replace_file_content"):
                raw_tf = str(targs.get("TargetFile") or "").strip()
                if raw_tf:
                    cand_p = Path(raw_tf)
                    if not cand_p.is_absolute():
                        cand_p = (ws_dir / cand_p).resolve()
                    target_edit_path = cand_p
                    before_edit_txt = cand_p.read_text(encoding="utf-8", errors="replace") if cand_p.is_file() else ""

            pre_hook = run_lifecycle_hooks(
                "PreToolUse",
                tname,
                targs,
                ws_dir,
                discovered_hooks=customizations["hooks"],
            )
            if not pre_hook["allowed"]:
                out_str = json.dumps(
                    {
                        "blocked": True,
                        "blocked_by": pre_hook["blocked_by"],
                        "reason": pre_hook["reason"],
                    },
                    indent=2,
                )
            else:
                try:
                    out_str = execute_native_tool(
                        tool_name=tname,
                        args=targs,
                        conversation_id=conversation_id,
                        workspace_dir=ws_dir,
                        mcp_servers=customizations["mcp_servers"],
                        subagent_runner=_run_subagent_background,
                    )
                except Exception as t_exc:  # noqa: BLE001
                    out_str = f"Tool execution error in `{tname}`: {t_exc}"

                run_lifecycle_hooks(
                    "PostToolUse",
                    tname,
                    {"args": targs, "output_preview": out_str[:500]},
                    ws_dir,
                    discovered_hooks=customizations["hooks"],
                )

            diff_str = ""
            if target_edit_path is not None and before_edit_txt is not None and target_edit_path.is_file():
                after_edit_txt = target_edit_path.read_text(encoding="utf-8", errors="replace")
                if after_edit_txt != before_edit_txt:
                    diff_lines = list(
                        difflib.unified_diff(
                            before_edit_txt.splitlines(),
                            after_edit_txt.splitlines(),
                            fromfile=f"a/{target_edit_path.name}",
                            tofile=f"b/{target_edit_path.name}",
                            lineterm="",
                            n=2,
                        )
                    )
                    diff_str = "\n".join(diff_lines[:140])

            tr_entry: Dict[str, Any] = {
                "id": tc_id,
                "name": tname,
                "arguments": targs,
                "output": out_str,
            }
            if diff_str:
                tr_entry["diff"] = diff_str
                tr_entry["file_path"] = str(target_edit_path)

            tool_results_out.append(tr_entry)
            _emit(
                {
                    "type": "tool_result",
                    "id": tc_id,
                    "name": tname,
                    "output_preview": out_str[:1600],
                    "diff": diff_str,
                    "file_path": str(target_edit_path) if target_edit_path else "",
                    "blocked": not pre_hook["allowed"],
                }
            )
            if tname in ("ask_question", "ask_permission"):
                paused_for_modal = True

        step_rec = append_transcript_step(
            conversation_id=conversation_id,
            source="MODEL",
            step_type="PLANNER_RESPONSE",
            content=content,
            thinking=thinking,
            tool_calls=tcalls,
            tool_results=tool_results_out,
        )
        executed_steps.append(step_rec)

        if paused_for_modal:
            final_reply = content or "Waiting for your selection in the interactive prompt."
            if on_event is not None and not streamed_any_token:
                _emit({"type": "token", "text": final_reply})
            break
    else:
        final_reply = final_reply or "Reached maximum tool-call steps for this turn; reply 'continue' to proceed."

    refreshed_meta = load_conversation_metadata(conversation_id)
    if refreshed_meta.get("state") == "running":
        refreshed_meta["state"] = "idle"
        save_conversation_metadata(refreshed_meta)

    result = {
        "conversation_id": conversation_id,
        "title": auto_title or refreshed_meta.get("title"),
        "provider": prov,
        "model": resolved_model,
        "thinking": final_thinking,
        "assistant_reply": final_reply,
        "tool_steps": executed_steps,
        "artifacts": list_conversation_artifacts(conversation_id),
        "pending_question": refreshed_meta.get("pending_question"),
        "pending_permission": refreshed_meta.get("pending_permission"),
        "customizations_active": {
            "rules_count": len(customizations["rules"]),
            "skills_count": len(customizations["skills"]),
            "agents_count": len(customizations["agents"]),
            "plugins_count": len(customizations["plugins"]),
            "hooks_count": len(customizations["hooks"]),
            "mcp_servers_count": len(customizations["mcp_servers"]),
        },
        "sidecars": list_sidecars(ws_dir),
    }
    _emit({"type": "done", "result": result})
    return result
