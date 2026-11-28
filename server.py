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

from ailabs import __version__
from ailabs.agent_loop import SLASH_COMMANDS, enable_reactive_wakeup_daemon, run_agent_turn
from ailabs.brain import (
    APP_DATA_DIR,
    BRAIN_ROOT,
    delete_conversation,
    ensure_conversation_brain,
    list_conversation_artifacts,
    list_conversations,
    load_conversation_metadata,
    read_transcript,
    save_conversation_metadata,
)
from ailabs.customizations import discover_all_customizations, save_customization_item
from ailabs.guardrails_lab import list_guardrail_scenarios, run_guardrail_evaluation
from ailabs.mcp_hub import sync_mcp_servers
from ailabs.providers import (
    get_model_house_status,
    get_ollama_loaded_models,
    preload_model,
    update_model_house_settings,
)
from ailabs.sidecars import create_or_update_sidecar, list_sidecars, reconcile_sidecars
from ailabs.skillforge_mount import handle_skillforge_delete, handle_skillforge_get, handle_skillforge_post
from ailabs.tools import get_active_subagents, get_background_tasks, get_native_tool_declarations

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
                }
            )
            return

        if route == "/api/providers":
            self._send_json(get_model_house_status())
            return

        if route == "/api/providers/loaded":
            self._send_json({"loaded_models": get_ollama_loaded_models()})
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
                ensure_conversation_brain(title="Default AiLabs Workspace Session", workspace=str(ROOT_DIR))
                convs = list_conversations()
            self._send_json({"conversations": convs})
            return

        if route.startswith("/api/conversations/"):
            cid = route.split("/api/conversations/", 1)[1].strip("/")
            full = qs.get("full", ["0"])[0] == "1"
            meta = load_conversation_metadata(cid)
            self._send_json(
                {
                    "metadata": meta,
                    "transcript": read_transcript(cid, full=full),
                    "artifacts": list_conversation_artifacts(cid),
                    "subagents": get_active_subagents(cid),
                    "tasks": get_background_tasks(cid),
                }
            )
            return

        if route == "/api/artifacts/read":
            fp = Path(qs.get("path", [""])[0]).resolve()
            if not fp.is_file() or not str(fp).startswith(str(BRAIN_ROOT.resolve())):
                self._send_json({"error": "Artifact not found"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_json({"path": str(fp), "content": fp.read_text(encoding="utf-8", errors="replace")})
            return

        if route == "/api/artifacts/media":
            fp = Path(qs.get("path", [""])[0]).resolve()
            if not fp.is_file() or not str(fp).startswith(str(BRAIN_ROOT.resolve())):
                self._send_json({"error": "Media artifact not found"}, status=HTTPStatus.NOT_FOUND)
                return
            raw = fp.read_bytes()
            mime, _ = mimetypes.guess_type(str(fp))
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime or "image/svg+xml")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if route == "/api/guardrails-lab/scenarios":
            self._send_json(list_guardrail_scenarios())
            return

        if handle_skillforge_get(self, route, qs):
            return

        # Serve dedicated multi-page HTML routes & static assets
        page_routes = {
            "/": "pages/prompt.html",
            "/index.html": "pages/prompt.html",
            "/prompt": "pages/prompt.html",
            "/skills": "pages/skills.html",
            "/builder": "pages/builder.html",
            "/guardrails": "pages/guardrails.html",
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
                title=body.get("title") or "New AiLabs Session",
                workspace=body.get("workspace") or str(ROOT_DIR),
                provider=body.get("provider") or "ollama",
                model=body.get("model") or "pro",
            )
            self._send_json({"conversation": meta, "conversations": list_conversations()})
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
            )
            self._send_json(res)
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
    srv = create_server(ns.host, ns.port)
    print(f"AiLabs Agentic IDE listening on http://{ns.host}:{ns.port} (Data Dir: {APP_DATA_DIR})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
