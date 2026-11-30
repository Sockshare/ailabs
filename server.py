#!/usr/bin/env python3
"""AiLabs — Full-Stack Multi-Provider Agentic Coding IDE & Runtime HTTP Server (Port 8120)."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict
from urllib.parse import parse_qs, urlparse

import sys
from ailabs import __version__
from ailabs.agent_loop import PERSONA_PRESETS, SLASH_COMMANDS, enable_reactive_wakeup_daemon, run_agent_turn
from ailabs.arena import run_arena_comparison
from ailabs.audit_remediator import (
    apply_remediation_patch,
    generate_finding_remediation,
    undo_remediation_patch,
    verify_finding_resolved,
)
from ailabs.audit_runner import list_audit_domains, list_runnable_audits, load_audit_history, run_batch_audit, run_security_audit
from ailabs.brain import (
    APP_DATA_DIR,
    BRAIN_ROOT,
    delete_conversation,
    ensure_conversation_brain,
    export_conversation_markdown,
    list_conversation_artifacts,
    list_conversations,
    load_conversation_metadata,
    read_transcript,
    rename_conversation,
    save_conversation_metadata,
    truncate_transcript_from_step,
)
from ailabs.customizations import (
    delete_workspace_hook,
    delete_workspace_rule,
    discover_all_customizations,
    save_customization_item,
    save_workspace_hook,
)
from ailabs.doc_parser import extract_from_base64
from ailabs.guardrails_lab import list_guardrail_scenarios, run_guardrail_evaluation, run_guardrail_suite
from ailabs.http_tester import test_http_endpoint
from ailabs.knowledge_base import (
    add_knowledge_binary_document,
    add_knowledge_document,
    delete_knowledge_doc,
    index_local_folder,
    list_knowledge_docs,
    search_knowledge_base,
)
from ailabs.mcp_hub import (
    delete_workspace_mcp_server,
    inspect_mcp_server_live,
    invoke_mcp_tool_live,
    save_workspace_mcp_server,
    sync_mcp_servers,
)
from ailabs.providers import (
    delete_ollama_model,
    get_model_house_status,
    get_ollama_loaded_models,
    preload_model,
    stream_pull_ollama_model,
    unload_ollama_model,
    update_model_house_settings,
)
from ailabs.railtester import (
    craft_prompt,
    delete_saved_prompt,
    export_saved_prompts_markdown,
    list_saved_prompts,
    save_approved_prompt,
)
from ailabs.sidecars import (
    create_or_update_sidecar,
    delete_sidecar,
    get_sidecar_logs,
    list_sidecars,
    reconcile_sidecars,
    run_sidecar_job_now,
    start_sidecar_scheduler,
    toggle_sidecar,
)
from ailabs.skill_manager import delete_custom_skill, export_skill_zip, import_skill_package
from ailabs.skillforge_mount import handle_skillforge_delete, handle_skillforge_get, handle_skillforge_post
from ailabs.terminal_runner import kill_terminal_run, run_code_snippet, stream_terminal_command
from ailabs.tools import get_active_subagents, get_background_tasks, get_native_tool_declarations
from ailabs.workflows import delete_workflow, list_workflow_runs, list_workflows, run_workflow_stream, save_workflow

ROOT_DIR = Path(__file__).resolve().parent
STATIC_DIR = ROOT_DIR / "static"


class AiLabsRequestHandler(BaseHTTPRequestHandler):
    server_version = f"AiLabs/{__version__}"

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(raw)

    def _begin_sse(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-store")
        self.send_header("Connection", "close")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

    def _write_sse(self, event_payload: Dict[str, Any]) -> None:
        line = f"data: {json.dumps(event_payload, ensure_ascii=False)}\n\n".encode("utf-8")
        self.wfile.write(line)
        self.wfile.flush()

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        route = parsed.path
        qs = parse_qs(parsed.query)

        if route == "/api/health":
            mh = get_model_house_status()
            self._send_json(
                {
                    "status": "ok",
                    "service": "ailabs",
                    "version": __version__,
                    "active_provider": mh["active_provider"],
                    "providers": list(mh["providers"].keys()),
                    "ollama_connected": mh["ollama"]["connected"],
                    "ollama_models": mh["ollama"]["models"],
                    "native_tools_count": len(get_native_tool_declarations()),
                    "slash_commands": list(SLASH_COMMANDS.keys()),
                    "conversations_count": len(list_conversations()),
                    "skillforge_embedded": True,
                    "guardrails_lab": True,
                    "railtester": True,
                    "streaming_sse": True,
                    "audit_runner": True,
                    "knowledge_base": True,
                    "model_arena": True,
                    "binary_doc_parser": True,
                    "terminal_runner": True,
                    "auto_remediator": True,
                    "workflows": True,
                    "mcp_inspector": True,
                    "scheduled_jobs": True,
                }
            )
            return

        if route == "/api/providers":
            self._send_json(get_model_house_status())
            return

        if route == "/api/providers/loaded":
            self._send_json({"loaded_models": get_ollama_loaded_models()})
            return

        if route == "/api/personas":
            self._send_json({"personas": PERSONA_PRESETS})
            return

        if route == "/api/audits/skills":
            self._send_json(
                {
                    "skills": list_runnable_audits(),
                    "domains": list_audit_domains(),
                    "history": load_audit_history()[:15],
                    "default_target": str(ROOT_DIR / "ailabs"),
                }
            )
            return

        if route == "/api/skills/export":
            try:
                sname = qs.get("name", [""])[0]
                ws = qs.get("workspace", [str(ROOT_DIR)])[0]
                zip_name, zip_bytes = export_skill_zip(sname, workspace_dir=ws)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{zip_name}"')
                self.send_header("Content-Length", str(len(zip_bytes)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(zip_bytes)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
            return

        if route == "/api/knowledge":
            self._send_json(list_knowledge_docs())
            return

        if route == "/api/workflows":
            self._send_json(
                {
                    "workflows": list_workflows(),
                    "history": list_workflow_runs()[:15],
                    "default_target": str(ROOT_DIR / "ailabs"),
                }
            )
            return

        if route == "/api/jobs":
            self._send_json(
                {
                    "jobs": list_sidecars(ROOT_DIR),
                    "default_target": str(ROOT_DIR / "ailabs"),
                    "default_cwd": str(ROOT_DIR),
                }
            )
            return

        if route.startswith("/api/jobs/") and route.endswith("/logs"):
            jid = route[len("/api/jobs/") : -len("/logs")].strip("/")
            self._send_json(get_sidecar_logs(jid))
            return

        if route == "/api/mcp/servers":
            ws = qs.get("workspace", [str(ROOT_DIR)])[0]
            cust = discover_all_customizations(ws)
            self._send_json(
                {
                    "servers": cust.get("mcp_servers") or {},
                    "builtin_preset": {
                        "name": "skillforge-local",
                        "command": sys.executable,
                        "args": [str(ROOT_DIR / "skillforge_mcp_server.py")],
                        "loading": "lazy",
                    },
                }
            )
            return

        if route == "/api/workspace/tree":
            raw_p = qs.get("path", [str(ROOT_DIR)])[0]
            target = Path(os.path.expanduser(raw_p)).resolve()
            if not target.exists():
                target = ROOT_DIR
            if target.is_file():
                target = target.parent
            entries = []
            try:
                for ch in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                    if ch.name in (".git", "__pycache__", "node_modules", ".ailabs_data"):
                        continue
                    entries.append(
                        {
                            "name": ch.name,
                            "path": str(ch),
                            "type": "directory" if ch.is_dir() else "file",
                            "size_bytes": ch.stat().st_size if ch.is_file() else 0,
                        }
                    )
            except PermissionError:
                pass
            self._send_json(
                {
                    "current_path": str(target),
                    "parent_path": str(target.parent if target.parent != target else target),
                    "entries": entries[:200],
                }
            )
            return

        if route == "/api/workspace/file":
            fp = Path(os.path.expanduser(qs.get("path", [""])[0])).resolve()
            if not fp.is_file():
                self._send_json({"error": f"File not found: {fp}"}, status=HTTPStatus.NOT_FOUND)
                return
            txt = fp.read_text(encoding="utf-8", errors="replace")
            self._send_json({"path": str(fp), "content": txt, "lines": len(txt.splitlines())})
            return

        if route == "/api/customizations":
            ws = qs.get("workspace", [str(ROOT_DIR)])[0]
            active_f = qs.get("active_file", [None])[0]
            cust = discover_all_customizations(ws, active_file=active_f)
            mcp_info = sync_mcp_servers(cust["mcp_servers"])
            cust["mcp_sync"] = mcp_info
            cust["sidecars"] = reconcile_sidecars(Path(ws))
            cust["slash_commands"] = SLASH_COMMANDS
            self._send_json(cust)
            return

        if route == "/api/conversations":
            convs = list_conversations()
            if not convs:
                ensure_conversation_brain(title="New Conversation", workspace=str(ROOT_DIR))
                convs = list_conversations()
            self._send_json({"conversations": convs})
            return

        if route.startswith("/api/conversations/") and route.endswith("/export"):
            cid = route[len("/api/conversations/") : -len("/export")].strip("/")
            md_txt = export_conversation_markdown(cid)
            raw_md = md_txt.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="chat-{cid[:8]}.md"')
            self.send_header("Content-Length", str(len(raw_md)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(raw_md)
            return

        if route.startswith("/api/conversations/"):
            cid = route.split("/api/conversations/", 1)[1].strip("/")
            meta = load_conversation_metadata(cid)
            steps = read_transcript(cid, full=False)
            arts = list_conversation_artifacts(cid)
            self._send_json(
                {
                    "metadata": meta,
                    "transcript": steps,
                    "artifacts": arts,
                    "subagents": get_active_subagents(cid),
                    "tasks": get_background_tasks(cid),
                }
            )
            return

        if route == "/api/artifacts/read":
            ap = Path(os.path.expanduser(qs.get("path", [""])[0])).resolve()
            if not str(ap).startswith(str(BRAIN_ROOT.resolve())) or not ap.is_file():
                self._send_json({"error": "Artifact not found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_json({"path": str(ap), "content": ap.read_text(encoding="utf-8", errors="replace")})
            return

        if route == "/api/artifacts/media":
            ap = Path(os.path.expanduser(qs.get("path", [""])[0])).resolve()
            if not str(ap).startswith(str(BRAIN_ROOT.resolve())) or not ap.is_file():
                self._send_json({"error": "Media artifact not found"}, status=HTTPStatus.NOT_FOUND)
                return
            raw = ap.read_bytes()
            mime, _ = mimetypes.guess_type(str(ap))
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime or "image/svg+xml")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if route == "/api/guardrails-lab/scenarios":
            self._send_json(list_guardrail_scenarios())
            return

        if route == "/api/railtester/saved":
            saved = list_saved_prompts()
            self._send_json({"ok": True, "items": saved, "count": len(saved)})
            return

        if route == "/api/railtester/export":
            fmt = (qs.get("format", ["md"])[0] or "md").strip().lower()
            if fmt == "json":
                raw_exp = json.dumps(list_saved_prompts(), indent=2, ensure_ascii=False).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="railtester-prompts.json"')
                self.send_header("Content-Length", str(len(raw_exp)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(raw_exp)
                return
            raw_md = export_saved_prompts_markdown().encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="railtester-prompts.md"')
            self.send_header("Content-Length", str(len(raw_md)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(raw_md)
            return

        if handle_skillforge_get(self, route, qs):
            return

        # Serve dedicated multi-page HTML routes & static assets
        page_routes = {
            "/": "pages/prompt.html",
            "/index.html": "pages/prompt.html",
            "/prompt": "pages/prompt.html",
            "/skills": "pages/skills.html",
            "/audits": "pages/audits.html",
            "/automations": "pages/automations.html",
            "/builder": "pages/builder.html",
            "/arena": "pages/arena.html",
            "/knowledge": "pages/knowledge.html",
            "/guardrails": "pages/guardrails.html",
            "/railtester": "pages/railtester.html",
            "/workspace": "pages/workspace.html",
            "/docs": "pages/docs.html",
            "/settings": "pages/settings.html",
        }
        clean_route = route.rstrip("/") or "/"
        if clean_route in page_routes:
            target_file = STATIC_DIR / page_routes[clean_route]
        elif route.startswith("/static/"):
            rel = route[len("/static/") :]
            target_file = (STATIC_DIR / rel).resolve()
            if not str(target_file).startswith(str(STATIC_DIR.resolve())):
                self._send_json({"error": "Forbidden"}, status=HTTPStatus.FORBIDDEN)
                return
        else:
            self._send_json({"error": f"Unknown route: {route}"}, status=HTTPStatus.NOT_FOUND)
            return

        if not target_file.is_file():
            self._send_json({"error": "Static asset not found"}, status=HTTPStatus.NOT_FOUND)
            return
        data = target_file.read_bytes()
        mime, _ = mimetypes.guess_type(str(target_file))
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        route = parsed.path
        try:
            body = self._read_json()
        except Exception as exc:  # noqa: BLE001
            self._send_json({"error": f"Invalid JSON: {exc}"}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/providers":
            self._send_json(update_model_house_settings(body))
            return

        if route == "/api/providers/preload":
            self._send_json(preload_model(body.get("provider"), body.get("model") or "pro"))
            return

        if route == "/api/ollama/unload":
            self._send_json(unload_ollama_model(str(body.get("model") or "")))
            return

        if route == "/api/ollama/pull-stream":
            self._begin_sse()
            try:
                for ev in stream_pull_ollama_model(str(body.get("model") or "")):
                    self._write_sse(ev)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        if route == "/api/files/extract":
            try:
                self._send_json(
                    extract_from_base64(
                        filename=str(body.get("filename") or "document.txt"),
                        b64_data=str(body.get("base64") or ""),
                    )
                )
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/terminal/run-stream":
            self._begin_sse()
            try:
                for ev in stream_terminal_command(
                    command=str(body.get("command") or ""),
                    cwd=body.get("cwd"),
                    timeout_sec=int(body.get("timeout_sec") or 90),
                ):
                    self._write_sse(ev)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return

        if route == "/api/terminal/kill":
            self._send_json(kill_terminal_run(str(body.get("run_id") or "")))
            return

        if route == "/api/code/run":
            self._send_json(
                run_code_snippet(
                    language=str(body.get("language") or "python"),
                    code=str(body.get("code") or ""),
                    cwd=body.get("cwd"),
                    timeout_sec=int(body.get("timeout_sec") or 20),
                )
            )
            return

        if route == "/api/audits/run":
            try:
                res = run_security_audit(
                    skill_slug=str(body.get("skill_slug") or ""),
                    target_path=body.get("target_path"),
                    verify_determinism=bool(body.get("verify_determinism", True)),
                )
                self._send_json(res)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/audits/batch":
            try:
                res = run_batch_audit(
                    domain=str(body.get("domain") or "ALL"),
                    target_path=body.get("target_path"),
                    skill_slugs=body.get("skill_slugs"),
                )
                self._send_json(res)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/skills/import":
            try:
                res = import_skill_package(
                    workspace_dir=body.get("workspace") or str(ROOT_DIR),
                    scope=str(body.get("scope") or "shared"),
                    filename=str(body.get("filename") or ""),
                    b64_data=body.get("base64"),
                    raw_markdown=body.get("markdown"),
                    raw_url=body.get("url"),
                )
                self._send_json(res)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/http/test":
            try:
                self._send_json(test_http_endpoint(body))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/hooks":
            try:
                ws = body.get("workspace") or str(ROOT_DIR)
                self._send_json(save_workspace_hook(ws, body))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/audits/remediate":
            try:
                self._send_json(generate_finding_remediation(body))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/audits/apply-patch":
            try:
                self._send_json(
                    apply_remediation_patch(
                        file_path=str(body.get("file_path") or ""),
                        patched_content=str(body.get("patched_content") or ""),
                    )
                )
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/audits/undo-patch":
            try:
                self._send_json(undo_remediation_patch(str(body.get("backup_id") or "")))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/audits/verify-fix":
            try:
                self._send_json(
                    verify_finding_resolved(
                        skill_slug=str(body.get("skill_slug") or ""),
                        target_path=str(body.get("target_path") or ""),
                        rule_id=str(body.get("rule_id") or ""),
                        rel_file=str(body.get("rel_file") or ""),
                        orig_line=int(body.get("orig_line") or 0),
                    )
                )
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/workflows":
            try:
                saved = save_workflow(body)
                self._send_json({"ok": True, "workflow": saved, "workflows": list_workflows()})
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/workflows/run-stream":
            self._begin_sse()
            try:
                for ev in run_workflow_stream(body):
                    self._write_sse(ev)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as exc:  # noqa: BLE001
                try:
                    self._write_sse({"type": "error", "error": str(exc)})
                except Exception:
                    pass
            return

        if route == "/api/jobs":
            try:
                ws_p = Path(body.get("workspace") or str(ROOT_DIR))
                jid = str(body.get("id") or body.get("name") or "scheduled-monitor")
                cfg = dict(body.get("config") or {})
                if not cfg:
                    cfg = {
                        "description": str(body.get("description") or "").strip(),
                        "job_type": str(body.get("job_type") or "security_audit"),
                        "interval_seconds": int(body.get("interval_seconds") or 0),
                        "skill_slug": str(body.get("skill_slug") or "secrets-and-credential-scanner"),
                        "target_path": str(body.get("target_path") or str(ROOT_DIR / "ailabs")),
                        "workflow_id": str(body.get("workflow_id") or ""),
                        "shell_cmd": str(body.get("shell_cmd") or ""),
                        "cwd": str(body.get("cwd") or str(ROOT_DIR)),
                        "guardrails_preset": str(body.get("guardrails_preset") or "full"),
                        "guardrails_category": str(body.get("guardrails_category") or "ALL"),
                        "disabled": bool(body.get("disabled", False)),
                    }
                res = create_or_update_sidecar(sidecar_id=jid, config=cfg, workspace_dir=ws_p)
                reconcile_sidecars(ws_p)
                res["ok"] = True
                res["jobs"] = list_sidecars(ws_p)
                self._send_json(res)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route.startswith("/api/jobs/") and route.endswith("/run"):
            jid = route[len("/api/jobs/") : -len("/run")].strip("/")
            try:
                self._send_json(run_sidecar_job_now(jid, ROOT_DIR))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route.startswith("/api/jobs/") and route.endswith("/toggle"):
            jid = route[len("/api/jobs/") : -len("/toggle")].strip("/")
            try:
                self._send_json(toggle_sidecar(jid, body.get("disabled"), ROOT_DIR))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/mcp/servers":
            try:
                ws = body.get("workspace") or str(ROOT_DIR)
                saved = save_workspace_mcp_server(ws, str(body.get("name") or ""), body)
                cust = discover_all_customizations(ws)
                saved["servers"] = cust.get("mcp_servers") or {}
                self._send_json(saved)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/mcp/inspect":
            try:
                ws = body.get("workspace") or str(ROOT_DIR)
                srv_name = str(body.get("server_name") or "").strip()
                srv_cfg = body.get("config")
                if not srv_cfg:
                    cust = discover_all_customizations(ws)
                    srv_cfg = (cust.get("mcp_servers") or {}).get(srv_name)
                if not srv_cfg:
                    self._send_json({"error": f"Unknown MCP server: {srv_name}"}, status=HTTPStatus.NOT_FOUND)
                    return
                self._send_json(inspect_mcp_server_live(srv_name, srv_cfg))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/mcp/call":
            try:
                ws = body.get("workspace") or str(ROOT_DIR)
                srv_name = str(body.get("server_name") or "").strip()
                tool_name = str(body.get("tool_name") or "").strip()
                args = body.get("arguments") or {}
                cust = discover_all_customizations(ws)
                self._send_json(invoke_mcp_tool_live(cust.get("mcp_servers") or {}, srv_name, tool_name, args))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/knowledge/add":
            try:
                if body.get("folder_path"):
                    res = index_local_folder(
                        folder_path=str(body.get("folder_path") or ""),
                        max_files=int(body.get("max_files") or 25),
                        use_ollama_embeddings=bool(body.get("use_ollama_embeddings", True)),
                    )
                elif body.get("base64"):
                    res = add_knowledge_binary_document(
                        filename=str(body.get("name") or body.get("filename") or "upload.pdf"),
                        b64_data=str(body.get("base64") or ""),
                        use_ollama_embeddings=bool(body.get("use_ollama_embeddings", True)),
                    )
                else:
                    res = add_knowledge_document(
                        name=str(body.get("name") or "note.md"),
                        content=str(body.get("content") or ""),
                        source_path=str(body.get("source_path") or ""),
                        use_ollama_embeddings=bool(body.get("use_ollama_embeddings", True)),
                    )
                self._send_json(res)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/knowledge/search":
            self._send_json(
                search_knowledge_base(
                    query=str(body.get("query") or ""),
                    top_k=int(body.get("top_k") or 4),
                    use_ollama_embeddings=bool(body.get("use_ollama_embeddings", True)),
                )
            )
            return

        if route == "/api/arena/run":
            try:
                self._send_json(run_arena_comparison(body))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/workspace/file":
            fp = Path(os.path.expanduser(str(body.get("path") or ""))).resolve()
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(str(body.get("content") or ""), encoding="utf-8")
            self._send_json({"saved": str(fp)})
            return

        if route == "/api/customizations":
            try:
                saved = save_customization_item(
                    workspace_dir=body.get("workspace") or str(ROOT_DIR),
                    scope=body.get("scope") or "shared",
                    item_type=body.get("item_type") or "skill",
                    name=body.get("name") or "custom-skill",
                    content_or_config=body.get("content") or "",
                    description=body.get("description") or "",
                )
                self._send_json(saved)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/sidecars":
            ws_p = Path(body.get("workspace") or str(ROOT_DIR))
            res = create_or_update_sidecar(
                sidecar_id=body.get("id") or "scheduled-check",
                config=body.get("config") or {},
                script_files=body.get("files") or {},
                workspace_dir=ws_p,
            )
            res["sidecars"] = reconcile_sidecars(ws_p)
            self._send_json(res)
            return

        if route == "/api/conversations":
            meta = ensure_conversation_brain(
                title=body.get("title") or "New Conversation",
                workspace=body.get("workspace") or str(ROOT_DIR),
                provider=body.get("provider") or "ollama",
                model=body.get("model") or "pro",
            )
            self._send_json({"conversation": meta, "conversations": list_conversations()})
            return

        if route.startswith("/api/conversations/") and route.endswith("/rename"):
            cid = route[len("/api/conversations/") : -len("/rename")].strip("/")
            meta = rename_conversation(cid, str(body.get("title") or ""))
            self._send_json({"conversation": meta, "conversations": list_conversations()})
            return

        if route.startswith("/api/conversations/") and route.endswith("/rewind"):
            cid = route[len("/api/conversations/") : -len("/rewind")].strip("/")
            step_idx = int(body.get("step_index") or 0)
            self._send_json(truncate_transcript_from_step(cid, step_idx))
            return

        if route == "/api/permissions/grant":
            cid = str(body.get("conversation_id") or "")
            meta = load_conversation_metadata(cid)
            if meta.get("pending_permission"):
                meta.setdefault("permissions_granted", []).append(meta["pending_permission"])
                meta["pending_permission"] = None
                save_conversation_metadata(meta)
            self._send_json({"metadata": meta})
            return

        if route == "/api/web/search":
            from ailabs.tools import live_web_search

            q = str(body.get("query") or "")
            dom = str(body.get("domain") or "")
            self._send_json(live_web_search(q, domain=dom, max_results=int(body.get("max_results") or 5)))
            return

        if route == "/api/guardrails-lab/run":
            self._send_json(run_guardrail_evaluation(body))
            return

        if route == "/api/guardrails-lab/suite":
            self._send_json(run_guardrail_suite(body))
            return

        if route == "/api/railtester/craft":
            try:
                self._send_json(craft_prompt(body))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/railtester/craft-stream":
            self._begin_sse()
            try:
                craft_prompt(body, on_event=self._write_sse)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as exc:  # noqa: BLE001
                try:
                    self._write_sse({"type": "error", "error": str(exc)})
                except Exception:
                    pass
            return

        if route == "/api/railtester/approve":
            try:
                self._send_json(save_approved_prompt(body))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"ok": False, "error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return

        if route == "/api/chat":
            cid = str(body.get("conversation_id") or "").strip()
            if not cid:
                cid = ensure_conversation_brain(workspace=body.get("workspace") or str(ROOT_DIR))["conversation_id"]
            res = run_agent_turn(
                conversation_id=cid,
                user_message=str(body.get("message") or ""),
                active_file=body.get("active_file"),
                cursor_line=body.get("cursor_line"),
                provider=body.get("provider"),
                model=body.get("model"),
                workspace_override=body.get("workspace"),
                internet_access=bool(body.get("internet_access", False)),
                knowledge_base=bool(body.get("knowledge_base", False)),
                persona=str(body.get("persona") or "default"),
                custom_system_prompt=str(body.get("custom_system_prompt") or ""),
                attachments=body.get("attachments") or [],
            )
            self._send_json(res)
            return

        if route == "/api/chat/stream":
            cid = str(body.get("conversation_id") or "").strip()
            if not cid:
                cid = ensure_conversation_brain(workspace=body.get("workspace") or str(ROOT_DIR))["conversation_id"]
            self._begin_sse()
            try:
                self._write_sse({"type": "meta", "conversation_id": cid})
                run_agent_turn(
                    conversation_id=cid,
                    user_message=str(body.get("message") or ""),
                    active_file=body.get("active_file"),
                    cursor_line=body.get("cursor_line"),
                    provider=body.get("provider"),
                    model=body.get("model"),
                    workspace_override=body.get("workspace"),
                    internet_access=bool(body.get("internet_access", False)),
                    knowledge_base=bool(body.get("knowledge_base", False)),
                    persona=str(body.get("persona") or "default"),
                    custom_system_prompt=str(body.get("custom_system_prompt") or ""),
                    attachments=body.get("attachments") or [],
                    on_event=self._write_sse,
                )
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as exc:  # noqa: BLE001
                try:
                    self._write_sse({"type": "error", "error": str(exc)})
                except Exception:
                    pass
            return

        if handle_skillforge_post(self, route, body):
            return

        self._send_json({"error": f"Unknown POST route: {route}"}, status=HTTPStatus.NOT_FOUND)

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        route = parsed.path
        qs = parse_qs(parsed.query)
        if route.startswith("/api/conversations/"):
            cid = route.split("/api/conversations/", 1)[1].strip("/")
            removed = delete_conversation(cid)
            self._send_json(
                {
                    "deleted": removed,
                    "conversation_id": cid,
                    "conversations": list_conversations(),
                }
            )
            return
        if route.startswith("/api/knowledge/"):
            doc_id = route.split("/api/knowledge/", 1)[1].strip("/")
            self._send_json(delete_knowledge_doc(doc_id))
            return
        if route.startswith("/api/workflows/"):
            wid = route.split("/api/workflows/", 1)[1].strip("/")
            self._send_json(delete_workflow(wid))
            return
        if route.startswith("/api/jobs/"):
            jid = route.split("/api/jobs/", 1)[1].strip("/")
            self._send_json(delete_sidecar(jid, ROOT_DIR))
            return
        if route.startswith("/api/mcp/servers/"):
            sname = route.split("/api/mcp/servers/", 1)[1].strip("/")
            ws = qs.get("workspace", [str(ROOT_DIR)])[0]
            res = delete_workspace_mcp_server(ws, sname)
            res["servers"] = discover_all_customizations(ws).get("mcp_servers") or {}
            self._send_json(res)
            return
        if route == "/api/skills/custom":
            try:
                sp = qs.get("path", [""])[0]
                ws = qs.get("workspace", [str(ROOT_DIR)])[0]
                self._send_json(delete_custom_skill(sp, workspace_dir=ws))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/rules":
            try:
                rp = qs.get("path", [""])[0]
                ws = qs.get("workspace", [str(ROOT_DIR)])[0]
                self._send_json(delete_workspace_rule(rp, workspace_dir=ws))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/hooks":
            hname = qs.get("name", [""])[0]
            ws = qs.get("workspace", [str(ROOT_DIR)])[0]
            self._send_json(delete_workspace_hook(ws, hname))
            return
        if route.startswith("/api/railtester/saved/"):
            rid = route.split("/api/railtester/saved/", 1)[1].strip("/")
            self._send_json(delete_saved_prompt(rid))
            return
        if route == "/api/ollama/model":
            mname = qs.get("name", [""])[0]
            self._send_json(delete_ollama_model(mname))
            return
        if handle_skillforge_delete(self, route, qs):
            return
        self._send_json({"error": f"Unknown DELETE route: {route}"}, status=HTTPStatus.NOT_FOUND)


def create_server(host: str = "127.0.0.1", port: int = 8120) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), AiLabsRequestHandler)


def main() -> int:
    ap = argparse.ArgumentParser(description="AiLabs Multi-Provider Agentic Coding IDE Server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8120)
    ns = ap.parse_args()
    os.environ["PATH"] = f"{ROOT_DIR / 'bin'}:{os.environ.get('PATH', '')}"
    enable_reactive_wakeup_daemon(True)
    reconcile_sidecars(ROOT_DIR)
    start_sidecar_scheduler(ROOT_DIR)
    srv = create_server(ns.host, ns.port)
    print(f"AiLabs Agentic IDE listening on http://{ns.host}:{ns.port} (Data Dir: {APP_DATA_DIR})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
