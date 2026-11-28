"""AiLabs Persistent Brain, Artifacts, JSONL Conversation Transcripts & Context Compaction.

Layout under `<app_data_dir>/brain/<conversation_id>/`:
  - `<artifact>.md` (+ `<artifact>.metadata.json`) — structured user-facing or internal artifacts
  - `scratch/` — temporary scripts & test data files
  - `.system_generated/logs/transcript_full.jsonl` — complete untruncated chronological step record
  - `.system_generated/logs/transcript.jsonl` — token-efficient truncated 1-to-1 mirror (`is_truncated: true`)
  - `metadata.json` — conversation title, workspace, model/provider, parent/subagent lineage, inbox queue
"""

from __future__ import annotations

import json
import os
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_DATA_DIR = Path(os.environ.get("AILABS_APP_DATA_DIR") or (REPO_ROOT / ".ailabs_data")).resolve()
BRAIN_ROOT = APP_DATA_DIR / "brain"

TRUNCATE_CHAR_LIMIT = 2400


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_conversation_brain(
    conversation_id: Optional[str] = None,
    title: str = "New AiLabs Session",
    workspace: Optional[str] = None,
    provider: str = "ollama",
    model: str = "pro",
    role: str = "primary",
    parent_id: Optional[str] = None,
) -> Dict[str, Any]:
    cid = (conversation_id or str(uuid.uuid4())).strip()
    conv_dir = BRAIN_ROOT / cid
    logs_dir = conv_dir / ".system_generated" / "logs"
    scratch_dir = conv_dir / "scratch"
    logs_dir.mkdir(parents=True, exist_ok=True)
    scratch_dir.mkdir(parents=True, exist_ok=True)

    meta_path = conv_dir / "metadata.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if workspace:
            meta["workspace"] = workspace
        return meta

    meta = {
        "conversation_id": cid,
        "title": title,
        "created_at": utc_now_iso(),
        "updated_at": utc_now_iso(),
        "workspace": workspace or str(REPO_ROOT),
        "provider": provider,
        "model": model,
        "role": role,
        "parent_id": parent_id,
        "state": "idle",
        "state_detail": "",
        "step_count": 0,
        "inbox": [],
        "pending_question": None,
        "pending_permission": None,
        "permissions_granted": [],
        "transcript_uri": f"file://{logs_dir / 'transcript.jsonl'}",
        "artifact_dir": str(conv_dir),
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    (logs_dir / "transcript.jsonl").touch(exist_ok=True)
    (logs_dir / "transcript_full.jsonl").touch(exist_ok=True)
    return meta


def load_conversation_metadata(conversation_id: str) -> Dict[str, Any]:
    meta_path = BRAIN_ROOT / conversation_id / "metadata.json"
    if not meta_path.is_file():
        return ensure_conversation_brain(conversation_id)
    return json.loads(meta_path.read_text(encoding="utf-8"))


def save_conversation_metadata(meta: Dict[str, Any]) -> None:
    cid = meta["conversation_id"]
    meta["updated_at"] = utc_now_iso()
    conv_dir = BRAIN_ROOT / cid
    conv_dir.mkdir(parents=True, exist_ok=True)
    (conv_dir / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def list_conversations() -> List[Dict[str, Any]]:
    if not BRAIN_ROOT.is_dir():
        return []
    items: List[Dict[str, Any]] = []
    for child in BRAIN_ROOT.iterdir():
        mp = child / "metadata.json"
        if child.is_dir() and mp.is_file():
            try:
                items.append(json.loads(mp.read_text(encoding="utf-8")))
            except Exception:
                continue
    items.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    return items


def delete_conversation(conversation_id: str) -> bool:
    """Safely delete a conversation brain directory (transcripts, metadata, artifacts)."""
    cid = (conversation_id or "").strip()
    if not cid or "/" in cid or "\\" in cid or cid in (".", ".."):
        return False
    root_resolved = BRAIN_ROOT.resolve()
    conv_dir = (BRAIN_ROOT / cid).resolve()
    if conv_dir.parent != root_resolved or not conv_dir.is_dir():
        return False
    shutil.rmtree(conv_dir, ignore_errors=False)
    return True


def rename_conversation(conversation_id: str, new_title: str) -> Dict[str, Any]:
    """Rename a conversation cleanly."""
    clean = " ".join((new_title or "").strip().split())[:100]
    meta = load_conversation_metadata(conversation_id)
    if clean:
        meta["title"] = clean
        save_conversation_metadata(meta)
    return meta


def auto_title_conversation_if_default(conversation_id: str, user_message: str) -> str:
    """Automatically title a new conversation from its first user prompt when using a default placeholder title."""
    meta = load_conversation_metadata(conversation_id)
    cur = (meta.get("title") or "").strip()
    is_default = (
        not cur
        or cur in ("New AiLabs Session", "Default AiLabs Workspace Session", "New Conversation")
        or cur.startswith("New Chat")
        or cur.startswith("Chat ")
        or cur.startswith("Session ")
    )
    if not is_default:
        return cur
    first_line = next((ln.strip() for ln in (user_message or "").splitlines() if ln.strip()), "")
    if not first_line:
        return cur
    cleaned = first_line[:54] + ("..." if len(first_line) > 54 else "")
    meta["title"] = cleaned
    save_conversation_metadata(meta)
    return cleaned


def truncate_transcript_from_step(conversation_id: str, step_index: int) -> Dict[str, Any]:
    """Rewind a conversation transcript before `step_index` (for Edit & Resend or Regenerate)."""
    cutoff = max(0, int(step_index))
    logs_dir = BRAIN_ROOT / conversation_id / ".system_generated" / "logs"
    for fname in ("transcript.jsonl", "transcript_full.jsonl"):
        fpath = logs_dir / fname
        if not fpath.is_file():
            continue
        kept: List[str] = []
        for raw in fpath.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not raw.strip():
                continue
            try:
                obj = json.loads(raw)
                if int(obj.get("step_index", 0)) < cutoff:
                    kept.append(raw)
            except Exception:
                continue
        fpath.write_text(("\n".join(kept) + ("\n" if kept else "")), encoding="utf-8")

    meta = load_conversation_metadata(conversation_id)
    meta["step_count"] = cutoff
    meta["pending_question"] = None
    meta["pending_permission"] = None
    save_conversation_metadata(meta)
    return {"conversation_id": conversation_id, "step_count": cutoff}


def export_conversation_markdown(conversation_id: str) -> str:
    """Render a conversation transcript as a clean portable Markdown document."""
    import re as _re

    meta = load_conversation_metadata(conversation_id)
    steps = read_transcript(conversation_id, full=True)
    lines = [
        f"# {meta.get('title') or conversation_id}",
        "",
        f"- **Conversation ID:** `{conversation_id}`",
        f"- **Provider / Model:** `{meta.get('provider', 'ollama')}` / `{meta.get('model', 'pro')}`",
        f"- **Updated:** {meta.get('updated_at', '')}",
        "",
        "---",
        "",
    ]
    for st in steps:
        stype = st.get("type")
        if stype == "USER_INPUT":
            raw = st.get("content") or ""
            m = _re.search(r"<USER_REQUEST>\n(.*?)\n</USER_REQUEST>", raw, flags=_re.DOTALL)
            clean = (m.group(1) if m else raw).strip()
            lines.extend([f"## User ({st.get('timestamp', '')})", "", clean, ""])
        elif stype == "PLANNER_RESPONSE":
            lines.append(f"## Assistant ({st.get('timestamp', '')})")
            lines.append("")
            for tr in st.get("tool_results") or []:
                lines.append(f"- Tool `{tr.get('name')}` called")
            if st.get("content"):
                lines.extend(["", st["content"].strip(), ""])
    return "\n".join(lines).strip() + "\n"


def append_transcript_step(
    conversation_id: str,
    source: str,
    step_type: str,
    content: str,
    status: str = "DONE",
    thinking: str = "",
    tool_calls: Optional[List[Dict[str, Any]]] = None,
    tool_results: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    meta = load_conversation_metadata(conversation_id)
    step_idx = int(meta.get("step_count", 0))
    meta["step_count"] = step_idx + 1
    save_conversation_metadata(meta)

    logs_dir = BRAIN_ROOT / conversation_id / ".system_generated" / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    full_entry: Dict[str, Any] = {
        "step_index": step_idx,
        "timestamp": utc_now_iso(),
        "source": source,
        "type": step_type,
        "status": status,
        "content": content,
    }
    if thinking:
        full_entry["thinking"] = thinking
    if tool_calls:
        full_entry["tool_calls"] = tool_calls
    if tool_results:
        full_entry["tool_results"] = tool_results

    with (logs_dir / "transcript_full.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(full_entry, ensure_ascii=False) + "\n")

    compact_entry = dict(full_entry)
    was_truncated = False
    if len(content) > TRUNCATE_CHAR_LIMIT:
        compact_entry["content"] = content[:TRUNCATE_CHAR_LIMIT] + f"\n... [truncated {len(content) - TRUNCATE_CHAR_LIMIT} chars]"
        was_truncated = True
    if thinking and len(thinking) > TRUNCATE_CHAR_LIMIT:
        compact_entry["thinking"] = thinking[:TRUNCATE_CHAR_LIMIT] + "... [truncated]"
        was_truncated = True
    if tool_results:
        compact_results = []
        for tr in tool_results:
            tr_copy = dict(tr)
            out_str = str(tr_copy.get("output") or "")
            if len(out_str) > TRUNCATE_CHAR_LIMIT:
                tr_copy["output"] = out_str[:TRUNCATE_CHAR_LIMIT] + f"\n... [truncated {len(out_str) - TRUNCATE_CHAR_LIMIT} chars]"
                was_truncated = True
            compact_results.append(tr_copy)
        compact_entry["tool_results"] = compact_results
    if was_truncated:
        compact_entry["is_truncated"] = True

    with (logs_dir / "transcript.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(compact_entry, ensure_ascii=False) + "\n")

    return full_entry


def read_transcript(conversation_id: str, full: bool = False) -> List[Dict[str, Any]]:
    fname = "transcript_full.jsonl" if full else "transcript.jsonl"
    p = BRAIN_ROOT / conversation_id / ".system_generated" / "logs" / fname
    if not p.is_file():
        return []
    steps: List[Dict[str, Any]] = []
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.strip():
            try:
                steps.append(json.loads(line))
            except Exception:
                continue
    return steps


def list_conversation_artifacts(conversation_id: str) -> List[Dict[str, Any]]:
    conv_dir = BRAIN_ROOT / conversation_id
    if not conv_dir.is_dir():
        return []
    artifacts: List[Dict[str, Any]] = []
    for p in sorted(conv_dir.iterdir()):
        if not p.is_file():
            continue
        if p.name == "metadata.json" or p.name.endswith(".metadata.json"):
            continue
        meta_file = conv_dir / f"{p.name}.metadata.json"
        ameta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.is_file() else {}
        artifacts.append(
            {
                "name": p.name,
                "path": str(p),
                "uri": f"file://{p}",
                "size_bytes": p.stat().st_size,
                "updated_at": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "summary": ameta.get("Summary", ""),
                "user_facing": ameta.get("UserFacing", True),
                "request_feedback": ameta.get("RequestFeedback", False),
            }
        )
    return artifacts


_MESSAGE_LISTENERS: List[Any] = []


def register_message_listener(callback: Any) -> None:
    if callback not in _MESSAGE_LISTENERS:
        _MESSAGE_LISTENERS.append(callback)


def enqueue_message(
    recipient_id: str,
    sender_id: str,
    content: str,
    priority: str = "HIGH",
    title: str = "",
    auto_wakeup: bool = False,
) -> Dict[str, Any]:
    meta = load_conversation_metadata(recipient_id)
    msg = {
        "id": str(uuid.uuid4())[:8],
        "timestamp": utc_now_iso(),
        "sender": sender_id,
        "title": title,
        "priority": priority,
        "content": content,
    }
    meta.setdefault("inbox", []).append(msg)
    save_conversation_metadata(meta)
    for listener in list(_MESSAGE_LISTENERS):
        try:
            listener(recipient_id, sender_id, msg, auto_wakeup)
        except Exception:
            pass
    return msg


def drain_inbox_messages(conversation_id: str) -> List[Dict[str, Any]]:
    meta = load_conversation_metadata(conversation_id)
    msgs = list(meta.get("inbox") or [])
    if msgs:
        meta["inbox"] = []
        save_conversation_metadata(meta)
    return msgs


def build_llm_messages_with_compaction(
    conversation_id: str,
    max_context_chars: int = 36000,
) -> List[Dict[str, Any]]:
    """Reconstruct LLM message history from `transcript.jsonl`, automatically compacting
    older steps into `<CONTEXT_SUMMARY>` when character budget exceeds `max_context_chars`.
    """
    steps = read_transcript(conversation_id, full=False)
    raw_msgs: List[Dict[str, Any]] = []
    for st in steps:
        stype = st.get("type")
        if stype == "USER_INPUT":
            raw_msgs.append({"role": "user", "content": st.get("content", "")})
        elif stype == "SYSTEM_WAKEUP":
            raw_msgs.append({"role": "user", "content": f"<SYSTEM_MESSAGE>\n{st.get('content', '')}\n</SYSTEM_MESSAGE>"})
        elif stype == "PLANNER_RESPONSE":
            tcs = st.get("tool_calls") or []
            raw_msgs.append(
                {
                    "role": "assistant",
                    "content": st.get("content", ""),
                    "tool_calls": tcs,
                }
            )
            for tr in st.get("tool_results") or []:
                raw_msgs.append(
                    {
                        "role": "tool",
                        "tool_call_id": tr.get("id", ""),
                        "name": tr.get("name", "tool"),
                        "content": str(tr.get("output", "")),
                    }
                )

    total_chars = sum(len(json.dumps(m)) for m in raw_msgs)
    if total_chars <= max_context_chars or len(raw_msgs) <= 6:
        return raw_msgs

    # Keep the last 6 messages intact; summarize all preceding turns into <CONTEXT_SUMMARY>
    older = raw_msgs[:-6]
    recent = raw_msgs[-6:]
    user_reqs = [m["content"][:220] for m in older if m["role"] == "user" and "<SYSTEM_MESSAGE>" not in m["content"]]
    tools_used = [
        tc["name"]
        for m in older
        if m["role"] == "assistant"
        for tc in (m.get("tool_calls") or [])
    ]
    summary_block = (
        "<CONTEXT_SUMMARY>\n"
        "Earlier conversation turns were compacted to fit within the active model's context window:\n"
        f"- Past User Requests ({len(user_reqs)}): " + " | ".join(user_reqs[-8:]) + "\n"
        f"- Tools Executed ({len(tools_used)}): {', '.join(tools_used[-15:])}\n"
        f"- Full untruncated history remains inspectable at: {BRAIN_ROOT / conversation_id / '.system_generated/logs/transcript.jsonl'}\n"
        "</CONTEXT_SUMMARY>"
    )
    return [{"role": "user", "content": summary_block}] + recent
