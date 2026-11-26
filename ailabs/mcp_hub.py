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
