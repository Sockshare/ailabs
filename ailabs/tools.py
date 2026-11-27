"""AiLabs Complete 22-Tool Native Agentic Tool Suite.

Provides tool schemas + execution handlers for all 22 core tools:
  - Code & Filesystem: `view_file` (text + binary image/pdf/video/audio), `write_to_file`,
    `replace_file_content`, `multi_replace_file_content`, `list_dir`, `find_by_name` (`FullPath`), `grep_search`
  - Async Terminal & Background Tasks: `run_command` (`WaitMsBeforeAsync`, `RunPersistent`,
    `NotificationTimeoutSeconds`), `manage_task` (`list`, `status`, `send_input`, `kill`)
  - Multi-Agent Subagents & Messaging: `define_subagent`, `invoke_subagent` (`Workspace`: `inherit`/`branch`/`share`),
    `manage_subagents`, `send_message`
  - Timers & Cron Schedules: `schedule` (one-shot `TimerCondition` early-cancel + recurring `CronExpression` + `MaxIterations`)
  - UI/Asset Generation: `generate_image` (Google Gemini/Imagen, OpenAI Images, or local SVG UI/asset artifact)
  - Interactive Modals & Permissions: `ask_question`, `ask_permission` (with `escalate_admin`, `unsandboxed`, `execute_url`)
  - Web & MCP: `read_url_content`, `search_web`, `call_mcp_tool`, `list_resources`, `read_resource`
"""

from __future__ import annotations

import ast
import base64
import fnmatch
import html
import json
import mimetypes
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ailabs.brain import (
    APP_DATA_DIR,
    BRAIN_ROOT,
    enqueue_message,
    ensure_conversation_brain,
    load_conversation_metadata,
    register_message_listener,
    save_conversation_metadata,
)
from ailabs.mcp_hub import (
    call_mcp_server_tool,
    list_mcp_server_resources,
    read_mcp_server_resource,
)
from ailabs.providers import get_provider_api_key

_TASKS: Dict[str, Dict[str, Any]] = {}
_PERSISTENT_TERMINALS: Dict[str, Dict[str, str]] = {}
_SESSION_SUBAGENT_DEFS: Dict[str, Dict[str, Dict[str, Any]]] = {}
_ACTIVE_SUBAGENTS: Dict[str, Dict[str, Any]] = {}
_TIMERS: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.Lock()

_BINARY_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".pdf", ".mp4", ".webm", ".mp3", ".wav", ".ogg"}


def _on_message_arrived_check_timers(recipient_id: str, sender_id: str, msg: Dict[str, Any], auto_wakeup: bool) -> None:
    """Cancel active one-shot timers early when `TimerCondition` matches `'any'` or `sender_id`."""
    with _LOCK:
        for tid, trec in list(_TIMERS.items()):
            if trec.get("conversation_id") != recipient_id or not trec.get("active"):
                continue
            if tid == sender_id:
                continue
            cond = trec.get("condition", "never")
            if cond == "any" or cond == sender_id:
                trec["active"] = False
                if tid in _TASKS:
                    _TASKS[tid]["status"] = "cancelled_early"


register_message_listener(_on_message_arrived_check_timers)


def get_background_tasks(conversation_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with _LOCK:
        items = list(_TASKS.values())
    if conversation_id:
        items = [t for t in items if t.get("owner_conversation_id") == conversation_id]
    return [
        {
            "task_id": t["task_id"],
            "command": t["command"],
            "cwd": t["cwd"],
            "status": t["status"],
            "exit_code": t.get("exit_code"),
            "log_uri": t.get("log_uri", ""),
            "started_at": t.get("started_at", ""),
        }
        for t in items
    ]


def get_active_subagents(parent_conversation_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with _LOCK:
        subs = list(_ACTIVE_SUBAGENTS.values())
    if parent_conversation_id:
        subs = [s for s in subs if s.get("parent_id") == parent_conversation_id]
    return subs


def _cron_interval_seconds(expr: str) -> float:
    """Parse common 5-field cron or `@every` expressions into seconds for background scheduling."""
    s = (expr or "").strip()
    if s.startswith("@every "):
        val = s[len("@every ") :].strip()
        if val.endswith("s"):
            return max(1.0, float(val[:-1]))
        if val.endswith("m"):
            return max(1.0, float(val[:-1]) * 60.0)
        if val.endswith("h"):
            return max(1.0, float(val[:-1]) * 3600.0)
    parts = s.split()
    if len(parts) == 5 and parts[0].startswith("*/"):
        try:
            mins = float(parts[0][2:])
            return max(1.0, mins * 60.0)
        except ValueError:
            pass
    return 300.0


def _syntax_lint_feedback(file_path: Path, text: str) -> str:
    if file_path.suffix.lower() == ".py":
        try:
            ast.parse(text)
            return " (Python AST syntax check: PASS)"
        except SyntaxError as exc:
            return f" (Warning — Python SyntaxError on line {exc.lineno}: {exc.msg})"
    return ""


# ============================================================================
# TOOL DECLARATIONS (ALL 22 NATIVE AGENT TOOLS)
# ============================================================================
def get_native_tool_declarations(
    enable_write: bool = True,
    enable_mcp: bool = True,
    enable_subagents: bool = True,
) -> List[Dict[str, Any]]:
    read_tools: List[Dict[str, Any]] = [
        {
            "name": "view_file",
            "description": "View text files (1-indexed `StartLine`/`EndLine` up to 800 lines, `ContentOffset`, `IsSkillFile`) or binary image/pdf/video/audio files.",
            "parameters": {
                "type": "object",
                "required": ["AbsolutePath"],
                "properties": {
                    "AbsolutePath": {"type": "string", "description": "Absolute path to file."},
                    "StartLine": {"type": "integer", "description": "Optional 1-indexed start line."},
                    "EndLine": {"type": "integer", "description": "Optional 1-indexed inclusive end line."},
                    "ContentOffset": {"type": "integer", "description": "Optional byte offset if content was truncated."},
                    "IsSkillFile": {"type": "boolean", "description": "True when reading a SKILL.md to execute its instructions."},
                },
            },
        },
        {
            "name": "list_dir",
            "description": "List immediate files and subdirectories of an absolute directory path with sizes and child counts.",
            "parameters": {
                "type": "object",
                "required": ["DirectoryPath"],
                "properties": {
                    "DirectoryPath": {"type": "string", "description": "Absolute directory path."},
                },
            },
        },
        {
            "name": "find_by_name",
            "description": "Search for files and directories matching a glob pattern (`FullPath`, `Extensions`, `Excludes`, `MaxDepth`, `Type`).",
            "parameters": {
                "type": "object",
                "required": ["SearchDirectory", "Pattern"],
                "properties": {
                    "SearchDirectory": {"type": "string"},
                    "Pattern": {"type": "string"},
                    "Extensions": {"type": "array", "items": {"type": "string"}},
                    "Excludes": {"type": "array", "items": {"type": "string"}},
                    "FullPath": {"type": "boolean"},
                    "MaxDepth": {"type": "integer"},
                    "Type": {"type": "string", "enum": ["file", "directory", "any"]},
                },
            },
        },
        {
            "name": "grep_search",
            "description": "Search exact or regex patterns across a file or directory (capped at 50 matches).",
            "parameters": {
                "type": "object",
                "required": ["SearchPath", "Query"],
                "properties": {
                    "SearchPath": {"type": "string"},
                    "Query": {"type": "string"},
                    "IsRegex": {"type": "boolean"},
                    "CaseInsensitive": {"type": "boolean"},
                    "MatchPerLine": {"type": "boolean"},
                    "Includes": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        {
            "name": "read_url_content",
            "description": "Fetch static text/HTML from an HTTP(S) URL and convert to readable Markdown.",
            "parameters": {
                "type": "object",
                "required": ["Url"],
                "properties": {"Url": {"type": "string"}},
            },
        },
        {
            "name": "search_web",
            "description": "Search public web documentation and technical references for a query.",
            "parameters": {
                "type": "object",
                "required": ["query"],
                "properties": {
                    "query": {"type": "string"},
                    "domain": {"type": "string"},
                },
            },
        },
        {
            "name": "send_message",
            "description": "Send a message to another agent or subagent by conversation ID (never use to talk to the user).",
            "parameters": {
                "type": "object",
                "required": ["Recipient", "Message"],
                "properties": {
                    "Recipient": {"type": "string"},
                    "Message": {"type": "string"},
                },
            },
        },
        {
            "name": "ask_question",
            "description": "Render an interactive multiple-choice modal to clarify requirements or design choices with the user.",
            "parameters": {
                "type": "object",
                "required": ["questions"],
                "properties": {
                    "questions": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["question", "options"],
                            "properties": {
                                "question": {"type": "string"},
                                "options": {"type": "array", "items": {"type": "string"}},
                                "is_multi_select": {"type": "boolean"},
                            },
                        },
                    }
                },
            },
        },
        {
            "name": "ask_permission",
            "description": "Request narrow scoped permission (`command`, `custom`, `escalate_admin`, `execute_url`, `mcp`, `read_file`, `read_url`, `unsandboxed`, `write_file`).",
            "parameters": {
                "type": "object",
                "required": ["Action", "Target"],
                "properties": {
                    "Action": {
                        "type": "string",
                        "enum": ["command", "custom", "escalate_admin", "execute_url", "mcp", "read_file", "read_url", "unsandboxed", "write_file"],
                    },
                    "Target": {"type": "string"},
                    "Reason": {"type": "string"},
                },
            },
        },
    ]

    write_tools: List[Dict[str, Any]] = [
        {
            "name": "write_to_file",
            "description": "Create a new file (or overwrite when Overwrite=true). Supports ArtifactMetadata when writing artifacts.",
            "parameters": {
                "type": "object",
                "required": ["TargetFile", "Overwrite", "CodeContent", "Description"],
                "properties": {
                    "TargetFile": {"type": "string"},
                    "Overwrite": {"type": "boolean"},
                    "CodeContent": {"type": "string"},
                    "Description": {"type": "string"},
                    "ArtifactMetadata": {
                        "type": "object",
                        "properties": {
                            "Summary": {"type": "string"},
                            "UserFacing": {"type": "boolean"},
                            "RequestFeedback": {"type": "boolean"},
                        },
                    },
                },
            },
        },
        {
            "name": "replace_file_content",
            "description": "Replace a single contiguous block of text in an existing file (supports exact range + fuzzy fallback).",
            "parameters": {
                "type": "object",
                "required": ["TargetFile", "TargetContent", "ReplacementContent", "Description"],
                "properties": {
                    "TargetFile": {"type": "string"},
                    "TargetContent": {"type": "string"},
                    "ReplacementContent": {"type": "string"},
                    "StartLine": {"type": "integer"},
                    "EndLine": {"type": "integer"},
                    "AllowMultiple": {"type": "boolean"},
                    "Description": {"type": "string"},
                    "Instruction": {"type": "string"},
                    "TargetLintErrorIds": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        {
            "name": "multi_replace_file_content",
            "description": "Apply multiple non-adjacent edits to an existing file in a single atomic operation.",
            "parameters": {
                "type": "object",
                "required": ["TargetFile", "ReplacementChunks", "Description"],
                "properties": {
                    "TargetFile": {"type": "string"},
                    "Description": {"type": "string"},
                    "TargetLintErrorIds": {"type": "array", "items": {"type": "string"}},
                    "ReplacementChunks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["TargetContent", "ReplacementContent"],
                            "properties": {
                                "TargetContent": {"type": "string"},
                                "ReplacementContent": {"type": "string"},
                                "StartLine": {"type": "integer"},
                                "EndLine": {"type": "integer"},
                                "AllowMultiple": {"type": "boolean"},
                            },
                        },
                    },
                },
            },
        },
        {
            "name": "run_command",
            "description": "Execute a bash command in `Cwd` (never use `cd`). Waits `WaitMsBeforeAsync` ms before backgrounding.",
            "parameters": {
                "type": "object",
                "required": ["CommandLine", "Cwd", "WaitMsBeforeAsync"],
                "properties": {
                    "CommandLine": {"type": "string"},
                    "Cwd": {"type": "string"},
                    "WaitMsBeforeAsync": {"type": "integer"},
                    "NotificationTimeoutSeconds": {"type": "integer"},
                    "RunPersistent": {"type": "boolean"},
                    "RequestedTerminalID": {"type": "string"},
                },
            },
        },
        {
            "name": "manage_task",
            "description": "List, check status, send stdin input to, or kill background tasks and scheduled timers/crons.",
            "parameters": {
                "type": "object",
                "required": ["Action"],
                "properties": {
                    "Action": {"type": "string", "enum": ["list", "status", "send_input", "kill"]},
                    "TaskId": {"type": "string"},
                    "Input": {"type": "string"},
                },
            },
        },
        {
            "name": "schedule",
            "description": "Schedule a one-shot timer (`DurationSeconds` + `TimerCondition`: `never`/`any`/<sender-id>) or recurring cron (`CronExpression` + `MaxIterations`).",
            "parameters": {
                "type": "object",
                "required": ["Prompt"],
                "properties": {
                    "DurationSeconds": {"type": "string"},
                    "TimerCondition": {"type": "string"},
                    "CronExpression": {"type": "string"},
                    "MaxIterations": {"type": "string"},
                    "Prompt": {"type": "string"},
                },
            },
        },
        {
            "name": "generate_image",
            "description": "Generate UI mockups or visual assets from a text prompt and save as an artifact in the conversation brain directory.",
            "parameters": {
                "type": "object",
                "required": ["Prompt", "ImageName"],
                "properties": {
                    "Prompt": {"type": "string"},
                    "ImageName": {"type": "string"},
                    "AspectRatio": {"type": "string", "enum": ["1:1", "2:3", "3:2", "3:4", "4:3", "9:16", "16:9"]},
                    "ImagePaths": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    ]

    subagent_tools: List[Dict[str, Any]] = [
        {
            "name": "define_subagent",
            "description": "Define a specialized subagent type for the current session.",
            "parameters": {
                "type": "object",
                "required": ["name", "description", "system_prompt"],
                "properties": {
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "system_prompt": {"type": "string"},
                    "enable_write_tools": {"type": "boolean"},
                    "enable_mcp_tools": {"type": "boolean"},
                    "enable_subagent_tools": {"type": "boolean"},
                },
            },
        },
        {
            "name": "invoke_subagent",
            "description": "Launch one or more subagents concurrently in the background (`self`, `research`, or custom types).",
            "parameters": {
                "type": "object",
                "required": ["Subagents"],
                "properties": {
                    "Subagents": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["TypeName", "Role", "Prompt"],
                            "properties": {
                                "TypeName": {"type": "string"},
                                "Role": {"type": "string"},
                                "Prompt": {"type": "string"},
                                "Model": {"type": "string", "enum": ["inherit", "flash_lite", "flash", "pro"]},
                                "Workspace": {"type": "string", "enum": ["inherit", "branch", "share"]},
                            },
                        },
                    }
                },
            },
        },
        {
            "name": "manage_subagents",
            "description": "List or terminate active subagents (`list`, `kill`, `kill_all`).",
            "parameters": {
                "type": "object",
                "required": ["Action"],
                "properties": {
                    "Action": {"type": "string", "enum": ["list", "kill", "kill_all"]},
                    "ConversationIds": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
    ]

    mcp_tools: List[Dict[str, Any]] = [
        {
            "name": "call_mcp_tool",
            "description": "Invoke a lazy-loaded MCP tool after reading its schema in `<appDataDir>/mcp/<ServerName>/<ToolName>.json`.",
            "parameters": {
                "type": "object",
                "required": ["ServerName", "ToolName", "Arguments"],
                "properties": {
                    "ServerName": {"type": "string"},
                    "ToolName": {"type": "string"},
                    "Arguments": {"type": "object"},
                },
            },
        },
        {
            "name": "list_resources",
            "description": "List available MCP resources from a configured MCP server.",
            "parameters": {
                "type": "object",
                "required": ["ServerName"],
                "properties": {"ServerName": {"type": "string"}},
            },
        },
        {
            "name": "read_resource",
            "description": "Read a specific resource URI from a configured MCP server.",
            "parameters": {
                "type": "object",
                "required": ["ServerName", "Uri"],
                "properties": {"ServerName": {"type": "string"}, "Uri": {"type": "string"}},
            },
        },
    ]

    out = list(read_tools)
    if enable_write:
        out.extend(write_tools)
    if enable_subagents:
        out.extend(subagent_tools)
    if enable_mcp:
        out.extend(mcp_tools)
    return out


# ============================================================================
# TOOL EXECUTION ENGINE
# ============================================================================
def _apply_single_replacement(
    text: str,
    target: str,
    replacement: str,
    start_line: Optional[int],
    end_line: Optional[int],
    allow_multiple: bool,
) -> str:
    if start_line and end_line:
        lines = text.splitlines(keepends=True)
        s_idx = max(0, int(start_line) - 1)
        e_idx = min(len(lines), int(end_line))
        window = "".join(lines[s_idx:e_idx])
        if target in window:
            cnt = window.count(target)
            if cnt > 1 and not allow_multiple:
                raise ValueError("Multiple occurrences found in line range; set AllowMultiple=true or narrow range.")
            updated_win = window.replace(target, replacement) if allow_multiple else window.replace(target, replacement, 1)
            return "".join(lines[:s_idx]) + updated_win + "".join(lines[e_idx:])

    if target in text:
        cnt = text.count(target)
        if cnt > 1 and not allow_multiple:
            raise ValueError("Multiple occurrences of TargetContent found in file; provide StartLine/EndLine or AllowMultiple=true.")
        return text.replace(target, replacement) if allow_multiple else text.replace(target, replacement, 1)

    target_lines = [ln.rstrip() for ln in target.splitlines()]
    file_lines = text.splitlines()
    t_len = len(target_lines)
    if t_len > 0:
        for i in range(len(file_lines) - t_len + 1):
            if [fl.rstrip() for fl in file_lines[i : i + t_len]] == target_lines:
                new_lines = file_lines[:i] + replacement.splitlines() + file_lines[i + t_len :]
                return "\n".join(new_lines) + ("\n" if text.endswith("\n") else "")

    raise ValueError("TargetContent not found in file. Call `view_file` first to verify exact lines.")


def _generate_svg_mockup(prompt: str, image_name: str, aspect_ratio: str) -> bytes:
    dims = {
        "1:1": (720, 720),
        "16:9": (960, 540),
        "9:16": (540, 960),
        "4:3": (800, 600),
        "3:4": (600, 800),
        "3:2": (900, 600),
        "2:3": (600, 900),
    }
    w, h = dims.get(aspect_ratio or "1:1", (720, 720))
    safe_title = html.escape(image_name.replace("_", " ").title())
    safe_prompt = html.escape(prompt[:180])
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#1e1b4b"/>
    </linearGradient>
    <linearGradient id="accent" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#6366f1"/>
      <stop offset="100%" stop-color="#10b981"/>
    </linearGradient>
  </defs>
  <rect width="{w}" height="{h}" fill="url(#bg)"/>
  <rect x="28" y="28" width="{w - 56}" height="{h - 56}" rx="18" fill="#111827" stroke="#334155" stroke-width="2"/>
  <rect x="28" y="28" width="{w - 56}" height="52" rx="18" fill="#1e293b"/>
  <circle cx="58" cy="54" r="7" fill="#ef4444"/>
  <circle cx="80" cy="54" r="7" fill="#f59e0b"/>
  <circle cx="102" cy="54" r="7" fill="#10b981"/>
  <text x="130" y="59" fill="#f8fafc" font-family="system-ui, sans-serif" font-size="16" font-weight="700">{safe_title}</text>
  <rect x="56" y="108" width="{w - 112}" height="8" rx="4" fill="url(#accent)"/>
  <rect x="56" y="140" width="{int((w - 132) * 0.48)}" height="{max(120, h - 260)}" rx="12" fill="#090d16" stroke="#263248"/>
  <rect x="{76 + int((w - 132) * 0.48)}" y="140" width="{int((w - 132) * 0.48)}" height="{max(120, h - 260)}" rx="12" fill="#090d16" stroke="#263248"/>
  <text x="56" y="{h - 62}" fill="#94a3b8" font-family="system-ui, sans-serif" font-size="13">{safe_prompt}</text>
</svg>"""
    return svg.encode("utf-8")


def execute_native_tool(
    tool_name: str,
    args: Dict[str, Any],
    conversation_id: str,
    workspace_dir: Path,
    mcp_servers: Dict[str, Dict[str, Any]],
    subagent_runner: Optional[Callable[[str, str, str, str, Path], None]] = None,
) -> str:
    """Execute any of the 22 native tools or eager MCP tools and return formatted output."""

    if tool_name.startswith("mcp_"):
        rest = tool_name[len("mcp_") :]
        for srv_name in mcp_servers:
            if rest.startswith(srv_name + "_"):
                actual_tool = rest[len(srv_name) + 1 :]
                res = call_mcp_server_tool(mcp_servers, srv_name, actual_tool, args)
                return json.dumps(res, indent=2)

    # 1. view_file (Text slices + Binary image/pdf/video/audio support)
    if tool_name == "view_file":
        p = Path(str(args.get("AbsolutePath") or "")).expanduser()
        if not p.is_absolute():
            p = (workspace_dir / p).resolve()
        if not p.is_file():
            return f"Error: File not found: {p}"
        if p.suffix.lower() in _BINARY_EXTS:
            raw_b = p.read_bytes()
            mime, _ = mimetypes.guess_type(str(p))
            b64_head = base64.b64encode(raw_b[:8192]).decode("ascii")
            return json.dumps(
                {
                    "binary_file": f"file://{p}",
                    "mime_type": mime or "application/octet-stream",
                    "size_bytes": len(raw_b),
                    "base64_preview": b64_head,
                },
                indent=2,
            )
        raw = p.read_text(encoding="utf-8", errors="replace")
        offset = int(args.get("ContentOffset") or 0)
        if offset > 0:
            raw = raw[offset:]
        lines = raw.splitlines()
        total = len(lines)
        s_line = max(1, int(args.get("StartLine") or 1))
        e_line = min(total, int(args.get("EndLine") or min(total, s_line + 799))) if total > 0 else 1
        if e_line - s_line >= 800:
            e_line = s_line + 799
        sliced = lines[s_line - 1 : e_line]
        numbered = "\n".join(f"{idx}: {ln}" for idx, ln in enumerate(sliced, start=s_line))
        if len(numbered) > 46080:
            numbered = numbered[:46080] + "\n... [Content truncated at 46080 bytes; use ContentOffset]"
        return f"File Path: `file://{p}`\nTotal Lines: {total}\nShowing lines {s_line} to {e_line}\n{numbered}"

    # 2. write_to_file
    if tool_name == "write_to_file":
        p = Path(str(args.get("TargetFile") or "")).expanduser()
        if not p.is_absolute():
            p = (workspace_dir / p).resolve()
        overwrite = bool(args.get("Overwrite", False))
        if p.exists() and not overwrite:
            return f"Error: TargetFile already exists ({p}) and Overwrite is false."
        content_str = str(args.get("CodeContent") or "")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content_str, encoding="utf-8")
        if isinstance(args.get("ArtifactMetadata"), dict):
            meta_p = p.parent / f"{p.name}.metadata.json"
            meta_p.write_text(json.dumps(args["ArtifactMetadata"], indent=2) + "\n", encoding="utf-8")
        return f"Created file file://{p} ({len(content_str)} chars){_syntax_lint_feedback(p, content_str)}."

    # 3. replace_file_content
    if tool_name == "replace_file_content":
        p = Path(str(args.get("TargetFile") or "")).expanduser()
        if not p.is_absolute():
            p = (workspace_dir / p).resolve()
        if not p.is_file():
            return f"Error: File does not exist: {p}"
        if p.suffix.lower() == ".ipynb":
            return "Error: Editing .ipynb directly with replace_file_content is not permitted."
        orig = p.read_text(encoding="utf-8")
        updated = _apply_single_replacement(
            orig,
            str(args.get("TargetContent") or ""),
            str(args.get("ReplacementContent") or ""),
            args.get("StartLine"),
            args.get("EndLine"),
            bool(args.get("AllowMultiple", False)),
        )
        p.write_text(updated, encoding="utf-8")
        return f"Successfully updated file://{p}{_syntax_lint_feedback(p, updated)}."

    # 4. multi_replace_file_content
    if tool_name == "multi_replace_file_content":
        p = Path(str(args.get("TargetFile") or "")).expanduser()
        if not p.is_absolute():
            p = (workspace_dir / p).resolve()
        if not p.is_file():
            return f"Error: File does not exist: {p}"
        if p.suffix.lower() == ".ipynb":
            return "Error: Editing .ipynb directly with multi_replace_file_content is not permitted."
        cur = p.read_text(encoding="utf-8")
        chunks = args.get("ReplacementChunks") or []
        ordered = sorted(chunks, key=lambda c: int(c.get("StartLine") or 0), reverse=True)
        for ch in ordered:
            cur = _apply_single_replacement(
                cur,
                str(ch.get("TargetContent") or ""),
                str(ch.get("ReplacementContent") or ""),
                ch.get("StartLine"),
                ch.get("EndLine"),
                bool(ch.get("AllowMultiple", False)),
            )
        p.write_text(cur, encoding="utf-8")
        return f"Successfully applied {len(chunks)} replacement chunks to file://{p}{_syntax_lint_feedback(p, cur)}."

    # 5. list_dir
    if tool_name == "list_dir":
        d = Path(str(args.get("DirectoryPath") or workspace_dir)).expanduser()
        if not d.is_absolute():
            d = (workspace_dir / d).resolve()
        if not d.is_dir():
            return f"Error: Directory not found: {d}"
        entries = []
        for child in sorted(d.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            if child.is_dir():
                try:
                    cnt = sum(1 for _ in child.iterdir())
                except Exception:
                    cnt = 0
                entries.append({"name": child.name, "type": "directory", "children": cnt})
            else:
                entries.append({"name": child.name, "type": "file", "size_bytes": child.stat().st_size})
        return json.dumps({"directory": str(d), "entries": entries[:200]}, indent=2)

    # 6. find_by_name (with FullPath support)
    if tool_name == "find_by_name":
        sdir = Path(str(args.get("SearchDirectory") or workspace_dir)).expanduser()
        if not sdir.is_absolute():
            sdir = (workspace_dir / sdir).resolve()
        pat = str(args.get("Pattern") or "*")
        exts = {e.lstrip(".").lower() for e in (args.get("Extensions") or [])}
        excludes = list(args.get("Excludes") or [])
        full_path_mode = bool(args.get("FullPath", False))
        max_depth = int(args.get("MaxDepth") or 12)
        tfilter = str(args.get("Type") or "any")
        matches = []
        for root, dirs, files in os.walk(sdir):
            rel_root = Path(root).relative_to(sdir)
            depth = 0 if str(rel_root) == "." else len(rel_root.parts)
            if depth >= max_depth:
                dirs[:] = []
            dirs[:] = [dn for dn in dirs if dn not in (".git", "__pycache__", "node_modules", ".ailabs_data")]
            candidates = []
            if tfilter in ("directory", "any"):
                candidates.extend([(dn, True) for dn in dirs])
            if tfilter in ("file", "any"):
                candidates.extend([(fn, False) for fn in files])
            for cname, is_d in candidates:
                abs_p = (Path(root) / cname).as_posix()
                rel_p = (rel_root / cname).as_posix() if str(rel_root) != "." else cname
                if any(fnmatch.fnmatch(rel_p, ex) or fnmatch.fnmatch(cname, ex) for ex in excludes):
                    continue
                if exts and not is_d and Path(cname).suffix.lstrip(".").lower() not in exts:
                    continue
                target_match_str = abs_p if full_path_mode else cname
                if fnmatch.fnmatch(target_match_str, pat) or fnmatch.fnmatch(target_match_str.lower(), pat.lower()):
                    matches.append({"path": rel_p, "type": "directory" if is_d else "file"})
                    if len(matches) >= 50:
                        break
            if len(matches) >= 50:
                break
        return json.dumps({"search_directory": str(sdir), "matches": matches}, indent=2)

    # 7. grep_search
    if tool_name == "grep_search":
        spath = Path(str(args.get("SearchPath") or workspace_dir)).expanduser()
        if not spath.is_absolute():
            spath = (workspace_dir / spath).resolve()
        query = str(args.get("Query") or "")
        is_re = bool(args.get("IsRegex", False))
        ci = bool(args.get("CaseInsensitive", False))
        per_line = bool(args.get("MatchPerLine", True))
        includes = list(args.get("Includes") or [])
        flags = re.IGNORECASE if ci else 0
        rx = re.compile(query if is_re else re.escape(query), flags)
        results = []
        files_to_check = [spath] if spath.is_file() else [
            Path(r) / fn
            for r, ds, fs in os.walk(spath)
            if not any(sk in Path(r).parts for sk in (".git", "__pycache__", "node_modules", ".ailabs_data"))
            for fn in fs
        ]
        for fp in files_to_check:
            if includes and not any(fnmatch.fnmatch(fp.name, inc) for inc in includes):
                continue
            try:
                txt = fp.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            if not per_line:
                if rx.search(txt):
                    results.append({"File": str(fp)})
            else:
                for lno, line in enumerate(txt.splitlines(), start=1):
                    if rx.search(line):
                        results.append({"File": str(fp), "LineNumber": lno, "LineContent": line[:300]})
                        if len(results) >= 50:
                            break
            if len(results) >= 50:
                break
        return json.dumps({"matches": results}, indent=2)

    # 8. run_command (Sync within WaitMsBeforeAsync + NotificationTimeoutSeconds + Reactive Wakeup)
    if tool_name == "run_command":
        cmd_line = str(args.get("CommandLine") or "")
        cwd_p = Path(str(args.get("Cwd") or workspace_dir)).expanduser()
        if not cwd_p.is_absolute():
            cwd_p = (workspace_dir / cwd_p).resolve()
        wait_ms = max(100, min(10000, int(args.get("WaitMsBeforeAsync", 5000))))
        notif_sec = int(args["NotificationTimeoutSeconds"]) if args.get("NotificationTimeoutSeconds") else None
        run_persist = bool(args.get("RunPersistent", False))
        term_id = str(args.get("RequestedTerminalID") or "").strip()

        env = dict(os.environ)
        env["PAGER"] = "cat"
        env["AILABS_CONVERSATION_ID"] = conversation_id
        if run_persist:
            if not term_id:
                term_id = f"term-{uuid.uuid4().hex[:6]}"
            env.update(_PERSISTENT_TERMINALS.get(term_id, {}))

        task_id = f"{conversation_id}/task-{uuid.uuid4().hex[:6]}"
        tasks_dir = BRAIN_ROOT / conversation_id / ".system_generated" / "tasks"
        tasks_dir.mkdir(parents=True, exist_ok=True)
        log_file = tasks_dir / f"{task_id.split('/')[-1]}.log"

        env_dump_file = None
        wrapped_cmd = cmd_line
        if run_persist:
            fd, env_dump_path = tempfile.mkstemp(prefix="ailabs_env_", suffix=".txt")
            os.close(fd)
            env_dump_file = Path(env_dump_path)
            wrapped_cmd = f"{cmd_line}\n__rc=$?; env -0 > {env_dump_path}; exit $__rc"

        proc = subprocess.Popen(
            ["bash", "-c", wrapped_cmd],
            cwd=str(cwd_p),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        task_rec: Dict[str, Any] = {
            "task_id": task_id,
            "owner_conversation_id": conversation_id,
            "command": cmd_line,
            "cwd": str(cwd_p),
            "process": proc,
            "status": "running",
            "exit_code": None,
            "log_file": log_file,
            "log_uri": f"file://{log_file}",
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "terminal_id": term_id if run_persist else None,
        }
        with _LOCK:
            _TASKS[task_id] = task_rec

        try:
            out, _ = proc.communicate(timeout=wait_ms / 1000.0)
            log_file.write_text(out or "", encoding="utf-8")
            if run_persist and env_dump_file and env_dump_file.is_file():
                raw_env = env_dump_file.read_bytes().split(b"\x00")
                saved_vars = {}
                for item in raw_env:
                    if b"=" in item:
                        k, v = item.decode("utf-8", errors="ignore").split("=", 1)
                        saved_vars[k] = v
                _PERSISTENT_TERMINALS[term_id] = saved_vars
                env_dump_file.unlink(missing_ok=True)
            with _LOCK:
                task_rec["status"] = "completed" if proc.returncode == 0 else "failed"
                task_rec["exit_code"] = proc.returncode
            res_obj: Dict[str, Any] = {"exit_code": proc.returncode, "output": (out or "")[-12000:]}
            if run_persist:
                res_obj["TerminalID"] = term_id
            return json.dumps(res_obj, indent=2)
        except subprocess.TimeoutExpired:
            if notif_sec and notif_sec > 0:
                def _still_running_watchdog() -> None:
                    time.sleep(notif_sec)
                    if proc.poll() is None:
                        enqueue_message(
                            recipient_id=conversation_id,
                            sender_id=task_id,
                            title="Background task still running",
                            content=f'Task id "{task_id}" (`{cmd_line}`) is still running after {notif_sec}s. Logs: file://{log_file}',
                            auto_wakeup=True,
                        )
                threading.Thread(target=_still_running_watchdog, daemon=True).start()

            def _bg_wait() -> None:
                rem_out, _ = proc.communicate()
                log_file.write_text(rem_out or "", encoding="utf-8")
                with _LOCK:
                    if task_rec["status"] != "killed":
                        task_rec["status"] = "completed" if proc.returncode == 0 else "failed"
                    task_rec["exit_code"] = proc.returncode
                enqueue_message(
                    recipient_id=conversation_id,
                    sender_id=task_id,
                    title="Background task finished",
                    content=f'Task id "{task_id}" finished with exit code {proc.returncode}.\nOutput:\n{(rem_out or "")[-3000:]}',
                    auto_wakeup=True,
                )

            threading.Thread(target=_bg_wait, daemon=True).start()
            return f"Command sent to background task id: {task_id}\nTask logs available at: file://{log_file}"

    # 9. manage_task (supports both shell tasks and scheduled timers/crons!)
    if tool_name == "manage_task":
        action = str(args.get("Action") or "list")
        tid = str(args.get("TaskId") or "")
        if action == "list":
            return json.dumps({"tasks": get_background_tasks(conversation_id)}, indent=2)
        with _LOCK:
            t = _TASKS.get(tid)
            tmr = _TIMERS.get(tid)
        if not t and not tmr:
            return json.dumps({"error": f"Task not found: {tid}"})
        if action == "status":
            return json.dumps(
                {
                    "task_id": tid,
                    "status": t["status"] if t else ("running" if tmr and tmr.get("active") else "completed"),
                    "exit_code": t.get("exit_code") if t else None,
                    "log_uri": t.get("log_uri", "") if t else "",
                },
                indent=2,
            )
        if action == "send_input":
            if t and t.get("process") and t["process"].poll() is None and t["process"].stdin:
                t["process"].stdin.write(str(args.get("Input") or "") + "\n")
                t["process"].stdin.flush()
                return json.dumps({"ok": True, "sent_to": tid})
            return json.dumps({"error": "Task is not accepting stdin or is no longer running."})
        if action == "kill":
            if t and t.get("process") and t["process"].poll() is None:
                t["process"].terminate()
            with _LOCK:
                if t:
                    t["status"] = "killed"
                if tmr:
                    tmr["active"] = False
            return json.dumps({"killed": tid})

    # 10. define_subagent
    if tool_name == "define_subagent":
        sname = str(args.get("name") or "custom-subagent").strip()
        with _LOCK:
            _SESSION_SUBAGENT_DEFS.setdefault(conversation_id, {})[sname] = {
                "name": sname,
                "description": str(args.get("description") or ""),
                "system_prompt": str(args.get("system_prompt") or ""),
                "enable_write_tools": bool(args.get("enable_write_tools", False)),
                "enable_mcp_tools": bool(args.get("enable_mcp_tools", False)),
                "enable_subagent_tools": bool(args.get("enable_subagent_tools", False)),
            }
        return json.dumps({"defined_subagent": sname, "status": "ready"}, indent=2)

    # 11. invoke_subagent
    if tool_name == "invoke_subagent":
        specs = args.get("Subagents") or []
        launched = []
        for entry in specs:
            tname = str(entry.get("TypeName") or "research")
            role = str(entry.get("Role") or tname)
            prompt = str(entry.get("Prompt") or "")
            model_tier = str(entry.get("Model") or "inherit")
            ws_mode = str(entry.get("Workspace") or "inherit")

            sub_ws = workspace_dir
            if ws_mode in ("branch", "share") and (workspace_dir / ".git").exists():
                wt_dir = APP_DATA_DIR / "worktrees" / f"sub-{uuid.uuid4().hex[:8]}"
                wt_dir.parent.mkdir(parents=True, exist_ok=True)
                try:
                    subprocess.run(
                        ["git", "worktree", "add", "--detach", str(wt_dir)],
                        cwd=str(workspace_dir),
                        capture_output=True,
                        check=True,
                    )
                    sub_ws = wt_dir
                except Exception:
                    sub_ws = workspace_dir

            sub_meta = ensure_conversation_brain(
                title=f"[Subagent: {role}]",
                workspace=str(sub_ws),
                model=model_tier,
                role=role,
                parent_id=conversation_id,
            )
            sub_cid = sub_meta["conversation_id"]
            rec = {
                "conversationId": sub_cid,
                "parent_id": conversation_id,
                "role": role,
                "type": tname,
                "state": "running",
                "stateDetail": "Executing task",
                "workspace": str(sub_ws),
                "workspace_mode": ws_mode,
                "transcript": sub_meta["transcript_uri"],
            }
            with _LOCK:
                _ACTIVE_SUBAGENTS[sub_cid] = rec

            if subagent_runner:
                threading.Thread(
                    target=subagent_runner,
                    args=(sub_cid, conversation_id, tname, prompt, sub_ws),
                    daemon=True,
                ).start()
            launched.append({"conversationId": sub_cid, "role": role, "type": tname, "workspace": str(sub_ws)})
        return json.dumps({"invoked_subagents": launched}, indent=2)

    # 12. manage_subagents
    if tool_name == "manage_subagents":
        action = str(args.get("Action") or "list")
        if action == "list":
            return json.dumps({"subagents": get_active_subagents(conversation_id)}, indent=2)
        target_ids = set(args.get("ConversationIds") or [])
        killed = []
        with _LOCK:
            for scid, srec in list(_ACTIVE_SUBAGENTS.items()):
                if srec.get("parent_id") != conversation_id:
                    continue
                if action == "kill_all" or scid in target_ids:
                    srec["state"] = "canceling"
                    killed.append(scid)
        return json.dumps({"terminated": killed}, indent=2)

    # 13. send_message
    if tool_name == "send_message":
        recip = str(args.get("Recipient") or "")
        msg_txt = str(args.get("Message") or "")
        delivered = enqueue_message(recipient_id=recip, sender_id=conversation_id, content=msg_txt, auto_wakeup=True)
        return json.dumps({"delivered": delivered}, indent=2)

    # 14. schedule (One-shot timer with TimerCondition conflict/early-cancel + Recurring Cron with MaxIterations)
    if tool_name == "schedule":
        dur = args.get("DurationSeconds")
        cron = args.get("CronExpression")
        if bool(dur) == bool(cron):
            return json.dumps({"error": "Specify exactly one of DurationSeconds or CronExpression."})

        sched_id = f"{conversation_id}/schedule-{uuid.uuid4().hex[:6]}"
        prompt_msg = str(args.get("Prompt") or "Scheduled notification")
        cond = str(args.get("TimerCondition") or "never")

        if dur:
            with _LOCK:
                if cond != "never":
                    for existing in _TIMERS.values():
                        if existing.get("conversation_id") == conversation_id and existing.get("active"):
                            ec = existing.get("condition", "never")
                            if ec != "never" and (ec == "any" or cond == "any" or ec == cond):
                                return json.dumps({"error": f"Conflicting active TimerCondition '{ec}' already exists; cancel it via manage_task first."})
                sec = max(0.2, float(dur))
                rec = {"id": sched_id, "conversation_id": conversation_id, "mode": "timer", "seconds": sec, "condition": cond, "active": True}
                _TIMERS[sched_id] = rec
                _TASKS[sched_id] = {
                    "task_id": sched_id,
                    "owner_conversation_id": conversation_id,
                    "command": f"timer ({sec}s, condition={cond})",
                    "cwd": str(workspace_dir),
                    "process": None,
                    "status": "running",
                    "exit_code": None,
                    "log_uri": "",
                    "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }

            def _fire_once() -> None:
                time.sleep(sec)
                with _LOCK:
                    if not rec.get("active"):
                        return
                    rec["active"] = False
                    if sched_id in _TASKS:
                        _TASKS[sched_id]["status"] = "completed"
                        _TASKS[sched_id]["exit_code"] = 0
                enqueue_message(conversation_id, sched_id, prompt_msg, title="Timer Fired", auto_wakeup=True)

            threading.Thread(target=_fire_once, daemon=True).start()
            return json.dumps({"task_id": sched_id, "mode": "one_shot_timer", "duration_seconds": sec, "timer_condition": cond}, indent=2)

        # Mode 2: Recurring Cron
        interval_s = _cron_interval_seconds(str(cron))
        max_iter = int(args["MaxIterations"]) if args.get("MaxIterations") else None
        rec_c = {"id": sched_id, "conversation_id": conversation_id, "mode": "cron", "cron": cron, "active": True}
        with _LOCK:
            _TIMERS[sched_id] = rec_c
            _TASKS[sched_id] = {
                "task_id": sched_id,
                "owner_conversation_id": conversation_id,
                "command": f"cron ({cron})",
                "cwd": str(workspace_dir),
                "process": None,
                "status": "running",
                "exit_code": None,
                "log_uri": "",
                "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }

        def _cron_loop() -> None:
            fired = 0
            while True:
                time.sleep(interval_s)
                with _LOCK:
                    if not rec_c.get("active"):
                        return
                fired += 1
                enqueue_message(conversation_id, sched_id, prompt_msg, title=f"Cron Trigger #{fired}", auto_wakeup=True)
                if max_iter and fired >= max_iter:
                    with _LOCK:
                        rec_c["active"] = False
                        if sched_id in _TASKS:
                            _TASKS[sched_id]["status"] = "completed"
                    return

        threading.Thread(target=_cron_loop, daemon=True).start()
        return json.dumps({"task_id": sched_id, "mode": "recurring_cron", "cron_expression": cron, "max_iterations": max_iter}, indent=2)

    # 15. generate_image (Cloud API when configured + Local SVG Artifact fallback)
    if tool_name == "generate_image":
        prompt_txt = str(args.get("Prompt") or "Application interface mockup")
        raw_name = re.sub(r"[^a-z0-9_]+", "_", str(args.get("ImageName") or "generated_mockup").lower()).strip("_") or "generated_mockup"
        aspect = str(args.get("AspectRatio") or "1:1")
        conv_dir = BRAIN_ROOT / conversation_id
        conv_dir.mkdir(parents=True, exist_ok=True)

        # Try OpenAI Images API if OPENAI_API_KEY is active
        oai_key = get_provider_api_key("openai")
        if oai_key:
            try:
                req = urllib.request.Request(
                    "https://api.openai.com/v1/images/generations",
                    data=json.dumps({"model": "dall-e-3", "prompt": prompt_txt, "n": 1, "response_format": "b64_json"}).encode("utf-8"),
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {oai_key}"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=35) as resp:
                    img_b64 = (json.loads(resp.read().decode("utf-8")).get("data") or [{}])[0].get("b64_json")
                if img_b64:
                    out_p = conv_dir / f"{raw_name}.png"
                    out_p.write_bytes(base64.b64decode(img_b64))
                    (conv_dir / f"{out_p.name}.metadata.json").write_text(
                        json.dumps({"Summary": prompt_txt, "UserFacing": True, "RequestFeedback": False}, indent=2) + "\n",
                        encoding="utf-8",
                    )
                    return json.dumps({"artifact_path": str(out_p), "uri": f"file://{out_p}", "engine": "openai"}, indent=2)
            except Exception:
                pass

        # Deterministic local SVG mockup artifact (works 100% offline with Ollama!)
        out_svg = conv_dir / f"{raw_name}.svg"
        out_svg.write_bytes(_generate_svg_mockup(prompt_txt, raw_name, aspect))
        (conv_dir / f"{out_svg.name}.metadata.json").write_text(
            json.dumps({"Summary": prompt_txt, "UserFacing": True, "RequestFeedback": False}, indent=2) + "\n",
            encoding="utf-8",
        )
        return json.dumps({"artifact_path": str(out_svg), "uri": f"file://{out_svg}", "engine": "local_svg_artifact"}, indent=2)

    # 16. ask_question
    if tool_name == "ask_question":
        meta = load_conversation_metadata(conversation_id)
        meta["pending_question"] = {"questions": args.get("questions") or []}
        meta["state"] = "waiting_for_input"
        save_conversation_metadata(meta)
        return json.dumps({"status": "QUESTION_MODAL_PRESENTED", "questions": args.get("questions") or []}, indent=2)

    # 17. ask_permission
    if tool_name == "ask_permission":
        meta = load_conversation_metadata(conversation_id)
        req_perm = {
            "action": args.get("Action"),
            "target": args.get("Target"),
            "reason": args.get("Reason", ""),
        }
        meta["pending_permission"] = req_perm
        save_conversation_metadata(meta)
        return json.dumps({"status": "PERMISSION_REQUEST_RECORDED", "request": req_perm}, indent=2)

    # 18. read_url_content
    if tool_name == "read_url_content":
        url = str(args.get("Url") or "")
        fetched = fetch_url_text(url, max_chars=16000)
        return fetched["content"] if fetched.get("ok") else json.dumps(fetched, indent=2)

    # 19. search_web
    if tool_name == "search_web":
        q = str(args.get("query") or "")
        dom = str(args.get("domain") or "")
        return json.dumps(live_web_search(q, domain=dom, max_results=5), indent=2)

    # 20-22. Lazy MCP Tools (`call_mcp_tool`, `list_resources`, `read_resource`)
    if tool_name == "call_mcp_tool":
        res = call_mcp_server_tool(
            mcp_servers,
            str(args.get("ServerName") or ""),
            str(args.get("ToolName") or ""),
            args.get("Arguments") or {},
        )
        return json.dumps(res, indent=2)

    if tool_name == "list_resources":
        res = list_mcp_server_resources(mcp_servers, str(args.get("ServerName") or ""))
        return json.dumps(res, indent=2)

    if tool_name == "read_resource":
        res = read_mcp_server_resource(mcp_servers, str(args.get("ServerName") or ""), str(args.get("Uri") or ""))
        return json.dumps(res, indent=2)

    return json.dumps({"error": f"Unknown tool: {tool_name}"})


def get_session_subagent_def(parent_cid: str, type_name: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        return (_SESSION_SUBAGENT_DEFS.get(parent_cid) or {}).get(type_name)


def mark_subagent_finished(sub_cid: str, state: str = "idle", detail: str = "") -> None:
    with _LOCK:
        if sub_cid in _ACTIVE_SUBAGENTS:
            _ACTIVE_SUBAGENTS[sub_cid]["state"] = state
            _ACTIVE_SUBAGENTS[sub_cid]["stateDetail"] = detail


# ============================================================================
# LIVE INTERNET ACCESS ENGINE (BRAVE WEB + GOOGLE NEWS RSS + BING RSS + WIKI)
# ============================================================================
_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)
_BOT_UA = "AiLabs/1.0 (+https://github.com/Sockshare/ailabs)"


def fetch_url_text(url: str, max_chars: int = 8000, timeout_sec: float = 10.0) -> Dict[str, Any]:
    """Fetch a public web page over HTTP/HTTPS and return clean readable text."""
    clean_url = (url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        return {"ok": False, "url": clean_url, "error": "URL must start with http:// or https://", "content": ""}
    try:
        req = urllib.request.Request(
            clean_url,
            headers={"User-Agent": _BROWSER_UA, "Accept-Language": "en-US,en;q=0.9"},
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            raw_html = resp.read().decode("utf-8", errors="ignore")
        title_m = re.search(r"<title[^>]*>(.*?)</title>", raw_html, flags=re.DOTALL | re.IGNORECASE)
        title = html.unescape(re.sub(r"\s+", " ", title_m.group(1))).strip() if title_m else clean_url
        cleaned = re.sub(r"<(script|style|noscript|svg).*?>.*?</\1>", " ", raw_html, flags=re.DOTALL | re.IGNORECASE)
        cleaned = re.sub(r"<[^>]+>", " ", cleaned)
        cleaned = html.unescape(re.sub(r"\s+", " ", cleaned)).strip()
        return {"ok": True, "url": clean_url, "title": title[:160], "content": cleaned[:max_chars]}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "url": clean_url, "error": str(exc), "content": ""}


def _search_brave_web(full_q: str, max_results: int = 5) -> List[Dict[str, str]]:
    url = f"https://search.brave.com/search?q={urllib.parse.quote_plus(full_q)}&source=web"
    req = urllib.request.Request(url, headers={"User-Agent": _BROWSER_UA, "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        page = resp.read().decode("utf-8", errors="ignore")

    blocks = re.findall(r'data-type="web".*?(?=data-type="web"|</main>)', page, flags=re.DOTALL)
    hits: List[Dict[str, str]] = []
    seen_titles: set = set()
    for b in blocks:
        title_m = re.search(r'class="[^"]*search-snippet-title[^"]*"[^>]*>(.*?)</div>', b, flags=re.DOTALL)
        if not title_m:
            title_m = re.search(r'class="[^"]*title[^"]*"[^>]*>(.*?)</div>', b, flags=re.DOTALL)
        if not title_m:
            continue
        title = html.unescape(re.sub(r"<[^>]+>", "", title_m.group(1))).strip()
        if not title or title.lower() in seen_titles:
            continue

        cite_m = re.search(r'<cite[^>]*class="[^"]*snippet-url[^"]*"[^>]*>(.*?)</cite>', b, flags=re.DOTALL)
        res_url = ""
        if cite_m:
            cite_txt = html.unescape(re.sub(r"<[^>]+>", "", cite_m.group(1)))
            cite_txt = re.sub(r"\s*›\s*", "/", cite_txt).strip()
            cite_txt = re.sub(r"\s+", "", cite_txt)
            if cite_txt.startswith(("http://", "https://")):
                res_url = cite_txt
            elif cite_txt:
                res_url = "https://" + cite_txt.lstrip("/")
        if not res_url:
            href_m = re.search(r'<a[^>]+href="(https?://[^"]+)"', b)
            if href_m:
                res_url = href_m.group(1)

        desc_m = re.search(r'class="[^"]*content desktop-default-regular[^"]*"[^>]*>(.*?)</div>', b, flags=re.DOTALL)
        if not desc_m:
            desc_m = re.search(r'class="[^"]*generic-snippet[^"]*"[^>]*>(.*?)</div>', b, flags=re.DOTALL)
        snippet = ""
        if desc_m:
            snippet = html.unescape(re.sub(r"<[^>]+>", " ", desc_m.group(1)))
            snippet = re.sub(r"\s+", " ", snippet).strip()

        seen_titles.add(title.lower())
        hits.append({"title": title[:180], "url": res_url, "snippet": snippet[:340], "source": "brave"})
        if len(hits) >= max_results:
            break
    return hits


def _search_google_news_rss(full_q: str, max_results: int = 3) -> List[Dict[str, str]]:
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote_plus(full_q)}&hl=en-US&gl=US&ceid=US:en"
    req = urllib.request.Request(url, headers={"User-Agent": _BOT_UA})
    with urllib.request.urlopen(req, timeout=8) as resp:
        root = ET.fromstring(resp.read())
    hits: List[Dict[str, str]] = []
    for item in root.findall(".//item")[:max_results]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        if title:
            hits.append({"title": title[:180], "url": link, "snippet": f"Published: {pub}" if pub else "", "source": "google_news"})
    return hits


def _search_bing_rss(full_q: str, max_results: int = 5) -> List[Dict[str, str]]:
    url = f"https://www.bing.com/search?q={urllib.parse.quote_plus(full_q)}&format=rss"
    req = urllib.request.Request(url, headers={"User-Agent": _BROWSER_UA})
    with urllib.request.urlopen(req, timeout=8) as resp:
        root = ET.fromstring(resp.read())
    hits: List[Dict[str, str]] = []
    for item in root.findall(".//item")[:max_results]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        desc = (item.findtext("description") or "").strip()
        if title:
            hits.append({"title": title[:180], "url": link, "snippet": desc[:320], "source": "bing_rss"})
    return hits


def _search_wikipedia_api(full_q: str, max_results: int = 3) -> List[Dict[str, str]]:
    url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={urllib.parse.quote_plus(full_q)}&utf8=&format=json&srlimit={max_results}"
    req = urllib.request.Request(url, headers={"User-Agent": _BOT_UA})
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    hits: List[Dict[str, str]] = []
    for row in (data.get("query") or {}).get("search") or []:
        title = str(row.get("title") or "").strip()
        snip = html.unescape(re.sub(r"<[^>]+>", "", str(row.get("snippet") or ""))).strip()
        if title:
            wiki_url = f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
            hits.append({"title": title, "url": wiki_url, "snippet": snip[:320], "source": "wikipedia"})
    return hits


def live_web_search(query: str, domain: str = "", max_results: int = 5) -> Dict[str, Any]:
    """Perform live internet search across Brave Web, Google News RSS, Bing RSS, and Wikipedia."""
    q = (query or "").strip()
    dom = (domain or "").strip()
    full_q = f"site:{dom} {q}".strip() if dom else q
    now_local = datetime.now().astimezone()
    now_utc = datetime.now(timezone.utc)

    results: List[Dict[str, str]] = []
    errors: List[str] = []
    engines_used: List[str] = []

    if full_q:
        try:
            brave_hits = _search_brave_web(full_q, max_results=max_results)
            if brave_hits:
                results.extend(brave_hits)
                engines_used.append("brave")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"brave: {exc}")

        wants_news = any(k in full_q.lower() for k in ("news", "today", "latest", "recent", "headline", "2026", "weather", "score", "stock", "price"))
        if wants_news or len(results) < 3:
            try:
                news_hits = _search_google_news_rss(full_q, max_results=2 if results else max_results)
                if news_hits:
                    results.extend(news_hits)
                    engines_used.append("google_news")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"google_news: {exc}")

        if len(results) < 3:
            try:
                bing_hits = _search_bing_rss(full_q, max_results=max_results)
                if bing_hits:
                    results.extend(bing_hits)
                    engines_used.append("bing_rss")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"bing_rss: {exc}")

        if len(results) < 2:
            try:
                wiki_hits = _search_wikipedia_api(full_q, max_results=3)
                if wiki_hits:
                    results.extend(wiki_hits)
                    engines_used.append("wikipedia")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"wikipedia: {exc}")

    # Deduplicate by normalized title
    deduped: List[Dict[str, str]] = []
    seen: set = set()
    for r in results:
        key = r.get("title", "").lower()
        if key and key not in seen:
            seen.add(key)
            deduped.append(r)
        if len(deduped) >= max_results:
            break

    return {
        "query": full_q,
        "current_date": now_local.strftime("%A, %B %d, %Y"),
        "current_time_local": now_local.strftime("%I:%M %p %Z"),
        "retrieved_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "engines_used": engines_used,
        "results": deduped,
        "errors": errors if not deduped else [],
    }

