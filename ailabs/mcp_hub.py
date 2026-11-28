"""AiLabs Eager + Lazy Model Context Protocol (MCP JSON-RPC 2.0) Client Hub.

Supports:
  - Connecting to stdio (`command` + `args` + `env`) and HTTP (`url`) MCP servers configured in `mcp_config.json`.
  - Eager tools: registered natively as `mcp_<serverName>_<toolName>`.
  - Lazy tools: schemas persisted on disk under `<appDataDir>/mcp/<serverName>/<toolName>.json`
    so 100+ enterprise MCP tools never bloat the model context window; invoked on demand via `call_mcp_tool`.
  - Resources: `list_resources` & `read_resource`.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

from ailabs.brain import APP_DATA_DIR

MCP_SCHEMA_DIR = APP_DATA_DIR / "mcp"


def _rpc_stdio_exchange(srv_cfg: Dict[str, Any], requests: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    cmd = [srv_cfg["command"]] + list(srv_cfg.get("args") or [])
    env = dict(os.environ)
    for k, v in (srv_cfg.get("env") or {}).items():
        env[str(k)] = str(v)
    cwd = srv_cfg.get("cwd") or None
    stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"
    proc = subprocess.run(
        cmd,
        input=stdin_payload,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=12,
    )
    responses: List[Dict[str, Any]] = []
    for line in (proc.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                responses.append(json.loads(line))
            except Exception:
                continue
    return responses


def _rpc_http_call(url: str, req_obj: Dict[str, Any]) -> Dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(req_obj).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def sync_mcp_servers(mcp_servers: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Introspect configured MCP servers, write lazy tool schemas to `<appDataDir>/mcp/<server>/<tool>.json`,
    and return eager native tool declarations + system-prompt summary block.
    """
    MCP_SCHEMA_DIR.mkdir(parents=True, exist_ok=True)
    eager_tools: List[Dict[str, Any]] = []
    server_summaries: Dict[str, Dict[str, List[str]]] = {}

    for srv_name, cfg in sorted(mcp_servers.items()):
        mode = str(cfg.get("loading", "lazy")).lower()  # 'lazy' (default for context efficiency) or 'eager'
        eager_set = set(cfg.get("eager_tools") or [])
        tools_found: List[Dict[str, Any]] = []

        try:
            if cfg.get("url"):
                _rpc_http_call(cfg["url"], {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
                res = _rpc_http_call(cfg["url"], {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
                tools_found = (res.get("result") or {}).get("tools") or []
            elif cfg.get("command"):
                resps = _rpc_stdio_exchange(
                    cfg,
                    [
                        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                    ],
                )
                for r in resps:
                    if r.get("id") == 2:
                        tools_found = (r.get("result") or {}).get("tools") or []
        except Exception:
            tools_found = cfg.get("static_tools") or []

        srv_dir = MCP_SCHEMA_DIR / srv_name
        srv_dir.mkdir(parents=True, exist_ok=True)
        if cfg.get("instructions"):
            (srv_dir / "instructions.md").write_text(str(cfg["instructions"]), encoding="utf-8")

        eager_names: List[str] = []
        lazy_names: List[str] = []
        for t in tools_found:
            tname = t.get("name", "")
            if not tname:
                continue
            schema_file = srv_dir / f"{tname}.json"
            schema_file.write_text(json.dumps(t, indent=2) + "\n", encoding="utf-8")

            if mode == "eager" or tname in eager_set:
                eager_names.append(tname)
                eager_tools.append(
                    {
                        "name": f"mcp_{srv_name}_{tname}",
                        "description": f"[MCP {srv_name}] {t.get('description', '')}",
                        "parameters": t.get("inputSchema") or {"type": "object", "properties": {}},
                    }
                )
            else:
                lazy_names.append(tname)

        server_summaries[srv_name] = {"eager": eager_names, "lazy": lazy_names}

    return {
        "schema_root": str(MCP_SCHEMA_DIR),
        "eager_tool_defs": eager_tools,
        "servers": server_summaries,
    }


def call_mcp_server_tool(
    mcp_servers: Dict[str, Dict[str, Any]],
    server_name: str,
    tool_name: str,
    arguments: Dict[str, Any],
) -> Dict[str, Any]:
    cfg = mcp_servers.get(server_name)
    if not cfg:
        return {"error": f"Unknown MCP server: {server_name}"}
    call_req = {
        "jsonrpc": "2.0",
        "id": 10,
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": arguments or {}},
    }
    if cfg.get("url"):
        return _rpc_http_call(cfg["url"], call_req)
    if cfg.get("command"):
        resps = _rpc_stdio_exchange(
            cfg,
            [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, call_req],
        )
        for r in resps:
            if r.get("id") == 10:
                return r
        return {"result": resps[-1] if resps else {}}
    return {"error": f"MCP server '{server_name}' has neither `command` nor `url` configured."}


def list_mcp_server_resources(mcp_servers: Dict[str, Dict[str, Any]], server_name: str) -> Dict[str, Any]:
    cfg = mcp_servers.get(server_name)
    if not cfg:
        return {"error": f"Unknown MCP server: {server_name}"}
    req = {"jsonrpc": "2.0", "id": 20, "method": "resources/list", "params": {}}
    if cfg.get("url"):
        return _rpc_http_call(cfg["url"], req)
    if cfg.get("command"):
        resps = _rpc_stdio_exchange(cfg, [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, req])
        return next((r for r in resps if r.get("id") == 20), {})
    return {"resources": []}


def read_mcp_server_resource(mcp_servers: Dict[str, Dict[str, Any]], server_name: str, uri: str) -> Dict[str, Any]:
    cfg = mcp_servers.get(server_name)
    if not cfg:
        return {"error": f"Unknown MCP server: {server_name}"}
    req = {"jsonrpc": "2.0", "id": 21, "method": "resources/read", "params": {"uri": uri}}
    if cfg.get("url"):
        return _rpc_http_call(cfg["url"], req)
    if cfg.get("command"):
        resps = _rpc_stdio_exchange(cfg, [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, req])
        return next((r for r in resps if r.get("id") == 21), {})
    return {"contents": []}


# ============================================================================
# LIVE MCP SERVER MANAGER & INTERACTIVE TOOL INSPECTOR / TESTER
# ============================================================================

def _workspace_mcp_file(workspace_dir: str | Path) -> Path:
    return Path(workspace_dir).resolve() / ".ailabs" / "mcp_config.json"


def save_workspace_mcp_server(
    workspace_dir: str | Path,
    server_name: str,
    server_config: Dict[str, Any],
) -> Dict[str, Any]:
    import re

    clean_name = re.sub(r"[^a-zA-Z0-9_-]+", "-", (server_name or "").strip()).strip("-")
    if not clean_name:
        raise ValueError("Server name is required.")
    if not server_config.get("command") and not server_config.get("url"):
        raise ValueError("MCP server requires either a stdio `command` or an HTTP `url`.")

    cfg_path = _workspace_mcp_file(workspace_dir)
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    data: Dict[str, Any] = {"mcpServers": {}}
    if cfg_path.is_file():
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
                data.setdefault("mcpServers", {})
        except Exception:
            data = {"mcpServers": {}}

    clean_entry: Dict[str, Any] = {}
    if server_config.get("command"):
        clean_entry["command"] = str(server_config["command"]).strip()
        args = server_config.get("args") or []
        if isinstance(args, str):
            import shlex
            args = shlex.split(args)
        clean_entry["args"] = [str(a) for a in args]
    if server_config.get("url"):
        clean_entry["url"] = str(server_config["url"]).strip()
    if server_config.get("cwd"):
        clean_entry["cwd"] = str(server_config["cwd"]).strip()
    if isinstance(server_config.get("env"), dict) and server_config["env"]:
        clean_entry["env"] = {str(k): str(v) for k, v in server_config["env"].items()}
    clean_entry["loading"] = str(server_config.get("loading") or "lazy").lower()

    data["mcpServers"][clean_name] = clean_entry
    cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "server_name": clean_name, "config": clean_entry, "path": str(cfg_path)}


def delete_workspace_mcp_server(workspace_dir: str | Path, server_name: str) -> Dict[str, Any]:
    cfg_path = _workspace_mcp_file(workspace_dir)
    if not cfg_path.is_file():
        return {"deleted": False, "server_name": server_name}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception:
        return {"deleted": False, "server_name": server_name}
    srvs = data.get("mcpServers") or {}
    removed = server_name in srvs
    if removed:
        del srvs[server_name]
        data["mcpServers"] = srvs
        cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return {"deleted": removed, "server_name": server_name}


def inspect_mcp_server_live(server_name: str, srv_cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Ping a configured MCP server live, run `initialize` + `tools/list` + `resources/list`, and return full schemas."""
    import time

    t0 = time.monotonic()
    tools_found: List[Dict[str, Any]] = []
    resources_found: List[Dict[str, Any]] = []
    server_info: Dict[str, Any] = {}
    err_msg = ""

    try:
        if srv_cfg.get("url"):
            init_r = _rpc_http_call(srv_cfg["url"], {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            server_info = (init_r.get("result") or {}).get("serverInfo") or {}
            tl_r = _rpc_http_call(srv_cfg["url"], {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
            tools_found = (tl_r.get("result") or {}).get("tools") or []
            try:
                rl_r = _rpc_http_call(srv_cfg["url"], {"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}})
                resources_found = (rl_r.get("result") or {}).get("resources") or []
            except Exception:
                pass
        elif srv_cfg.get("command"):
            resps = _rpc_stdio_exchange(
                srv_cfg,
                [
                    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                    {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                    {"jsonrpc": "2.0", "id": 3, "method": "resources/list", "params": {}},
                ],
            )
            if not resps:
                err_msg = "MCP server returned no JSON-RPC responses on stdout."
            for r in resps:
                if r.get("id") == 1:
                    server_info = (r.get("result") or {}).get("serverInfo") or {}
                elif r.get("id") == 2:
                    tools_found = (r.get("result") or {}).get("tools") or []
                elif r.get("id") == 3:
                    resources_found = (r.get("result") or {}).get("resources") or []
        else:
            err_msg = "Server has neither `command` nor `url` configured."
    except Exception as exc:  # noqa: BLE001
        err_msg = str(exc)

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    online = (not err_msg) and (len(tools_found) > 0 or bool(server_info))
    return {
        "ok": online,
        "online": online,
        "server_name": server_name,
        "server_info": server_info,
        "latency_ms": elapsed_ms,
        "tools_count": len(tools_found),
        "tools": tools_found,
        "resources": resources_found,
        "error": err_msg,
    }


def invoke_mcp_tool_live(
    mcp_servers: Dict[str, Dict[str, Any]],
    server_name: str,
    tool_name: str,
    arguments: Dict[str, Any],
) -> Dict[str, Any]:
    """Execute an MCP `tools/call` live and return timing + formatted JSON response."""
    import time

    t0 = time.monotonic()
    try:
        raw = call_mcp_server_tool(mcp_servers, server_name, tool_name, arguments or {})
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        has_err = bool(raw.get("error"))
        return {
            "ok": not has_err,
            "server_name": server_name,
            "tool_name": tool_name,
            "elapsed_ms": elapsed_ms,
            "response": raw,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "server_name": server_name,
            "tool_name": tool_name,
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
            "error": str(exc),
        }

