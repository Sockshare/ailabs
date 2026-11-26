"""AiLabs Background Sidecars Manager & Built-In Cron/Interval Scheduler.

Structure:
  - Configs: `<config_dir>/sidecars/<sidecar_id>/sidecar.json`
  - Runtime Outputs: `<app_data_dir>/sidecar_data/<sidecar_id>/{data,logs,events}/`
  - Injects `AILABS_EXECUTABLE_DATA_DIR` and `AILABS_SIDECAR_WEB_PORT`.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ailabs.brain import APP_DATA_DIR, REPO_ROOT
from ailabs.customizations import GLOBAL_CONFIG_DIR

SIDECAR_DATA_ROOT = APP_DATA_DIR / "sidecar_data"
_RUNNING_SIDECARS: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.Lock()


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def get_sidecars_config_dir(workspace_dir: Optional[Path] = None) -> Path:
    ws = workspace_dir or REPO_ROOT
    proj_sc = ws / ".ailabs" / "sidecars"
    if proj_sc.is_dir():
        return proj_sc
    GLOBAL_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    sc = GLOBAL_CONFIG_DIR / "sidecars"
    sc.mkdir(parents=True, exist_ok=True)
    return sc


def list_sidecars(workspace_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    sc_root = get_sidecars_config_dir(workspace_dir)
    out: List[Dict[str, Any]] = []
    if not sc_root.is_dir():
        return out
    for child in sorted(sc_root.iterdir()):
        cfg_file = child / "sidecar.json"
        if child.is_dir() and cfg_file.is_file():
            try:
                cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
                sid = child.name
                rt = _RUNNING_SIDECARS.get(sid, {})
                data_dir = SIDECAR_DATA_ROOT / sid / "data"
                logs_dir = SIDECAR_DATA_ROOT / sid / "logs"
                events_dir = SIDECAR_DATA_ROOT / sid / "events"
                for d in (data_dir, logs_dir, events_dir):
                    d.mkdir(parents=True, exist_ok=True)
                out.append(
                    {
                        "id": sid,
                        "config_path": str(cfg_file),
                        "description": cfg.get("description", ""),
                        "command": cfg.get("command", ""),
                        "builtin": cfg.get("builtin", ""),
                        "args": cfg.get("args", []),
                        "disabled": bool(cfg.get("disabled", False)),
                        "running": bool(rt.get("running", False)),
                        "web_port": rt.get("web_port"),
                        "data_dir": str(data_dir),
                        "logs_dir": str(logs_dir),
                    }
                )
            except Exception:
                continue
    return out


def create_or_update_sidecar(
    sidecar_id: str,
    config: Dict[str, Any],
    script_files: Optional[Dict[str, str]] = None,
    workspace_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    sc_root = get_sidecars_config_dir(workspace_dir)
    target = sc_root / sidecar_id
    target.mkdir(parents=True, exist_ok=True)
    (target / "sidecar.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    for fname, content in (script_files or {}).items():
        fp = target / fname
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content, encoding="utf-8")
    for sub in ("data", "logs", "events"):
        (SIDECAR_DATA_ROOT / sidecar_id / sub).mkdir(parents=True, exist_ok=True)
    return {"sidecar_id": sidecar_id, "path": str(target / "sidecar.json")}


def record_sidecar_event(sidecar_id: str, event_payload: Dict[str, Any]) -> str:
    events_dir = SIDECAR_DATA_ROOT / sidecar_id / "events"
    events_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    ep = events_dir / f"event_{ts}.json"
    ep.write_text(json.dumps(event_payload, indent=2) + "\n", encoding="utf-8")
    return str(ep)


def reconcile_sidecars(workspace_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Inspect configured sidecars, stop disabled/removed ones, and launch newly enabled command sidecars."""
    sc_root = get_sidecars_config_dir(workspace_dir)
    if not sc_root.is_dir():
        return []
    for child in sorted(sc_root.iterdir()):
        cfg_file = child / "sidecar.json"
        if not (child.is_dir() and cfg_file.is_file()):
            continue
        sid = child.name
        try:
            cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
        except Exception:
            continue
        disabled = bool(cfg.get("disabled", False))
        with _LOCK:
            cur = _RUNNING_SIDECARS.get(sid)
            if disabled and cur and cur.get("proc") and cur["proc"].poll() is None:
                cur["proc"].terminate()
                cur["running"] = False
                continue
            if not disabled and cfg.get("command") and (not cur or not cur.get("running")):
                port = _find_free_port()
                data_dir = SIDECAR_DATA_ROOT / sid / "data"
                logs_dir = SIDECAR_DATA_ROOT / sid / "logs"
                data_dir.mkdir(parents=True, exist_ok=True)
                logs_dir.mkdir(parents=True, exist_ok=True)
                env = dict(os.environ)
                env.update(cfg.get("env") or {})
                env["AILABS_EXECUTABLE_DATA_DIR"] = str(data_dir)
                env["AILABS_SIDECAR_WEB_PORT"] = str(port)
                log_f = (logs_dir / "sidecar.log").open("a", encoding="utf-8")
                proc = subprocess.Popen(
                    [cfg["command"]] + list(cfg.get("args") or []),
                    cwd=str(child),
                    env=env,
                    stdout=log_f,
                    stderr=subprocess.STDOUT,
                )
                _RUNNING_SIDECARS[sid] = {"running": True, "proc": proc, "web_port": port}
    return list_sidecars(workspace_dir)

