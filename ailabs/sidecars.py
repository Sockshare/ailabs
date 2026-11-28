"""AiLabs Background Sidecars, Scheduled Monitors & Job Execution Runtime.

Structure:
  - Configs: `<config_dir>/sidecars/<sidecar_id>/sidecar.json`
  - Runtime Outputs: `<app_data_dir>/sidecar_data/<sidecar_id>/{data,logs,events}/`
  - Injects `AILABS_EXECUTABLE_DATA_DIR` and `AILABS_SIDECAR_WEB_PORT`.

Supports both classic daemon/cron sidecars AND interactive scheduled monitors:
  - `job_type`: `security_audit` | `shell_command` | `workflow`
  - `interval_seconds`: automatic recurring execution in background daemon thread (`0` = manual only)
  - Manual `run_sidecar_job_now`, `toggle_sidecar` (Pause/Resume), `delete_sidecar`, and `get_sidecar_logs`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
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
_JOB_EXEC_LOCKS: Dict[str, bool] = {}
_LOCK = threading.Lock()
_SCHEDULER_STARTED = False


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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


def _read_run_history(sid: str, limit: int = 15) -> List[Dict[str, Any]]:
    runs_file = SIDECAR_DATA_ROOT / sid / "logs" / "runs.jsonl"
    if not runs_file.is_file():
        return []
    out: List[Dict[str, Any]] = []
    for ln in runs_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not ln.strip():
            continue
        try:
            out.append(json.loads(ln))
        except Exception:
            continue
    return list(reversed(out[-limit:]))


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
                runs = _read_run_history(sid, limit=10)
                last_run = runs[0] if runs else None
                out.append(
                    {
                        "id": sid,
                        "config_path": str(cfg_file),
                        "description": cfg.get("description", ""),
                        "job_type": cfg.get("job_type") or ("builtin" if cfg.get("builtin") else "shell_command"),
                        "interval_seconds": int(cfg.get("interval_seconds") or 0),
                        "skill_slug": cfg.get("skill_slug", ""),
                        "target_path": cfg.get("target_path", ""),
                        "workflow_id": cfg.get("workflow_id", ""),
                        "shell_cmd": cfg.get("shell_cmd", ""),
                        "cwd": cfg.get("cwd", ""),
                        "command": cfg.get("command", ""),
                        "builtin": cfg.get("builtin", ""),
                        "args": cfg.get("args", []),
                        "disabled": bool(cfg.get("disabled", False)),
                        "running": bool(rt.get("running", False)) or bool(_JOB_EXEC_LOCKS.get(sid, False)),
                        "web_port": rt.get("web_port"),
                        "data_dir": str(data_dir),
                        "logs_dir": str(logs_dir),
                        "run_count": len(runs),
                        "last_run_at": last_run.get("timestamp") if last_run else None,
                        "last_status": last_run.get("status") if last_run else "NEVER",
                        "last_summary": last_run.get("summary") if last_run else "",
                        "last_elapsed_ms": last_run.get("elapsed_ms") if last_run else 0,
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
    clean_id = re.sub(r"[^a-zA-Z0-9_-]+", "-", (sidecar_id or "").strip()).strip("-")
    if not clean_id:
        raise ValueError("Job / sidecar ID cannot be empty.")
    sc_root = get_sidecars_config_dir(workspace_dir)
    target = sc_root / clean_id
    target.mkdir(parents=True, exist_ok=True)
    (target / "sidecar.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    for fname, content in (script_files or {}).items():
        fp = target / fname
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content, encoding="utf-8")
    for sub in ("data", "logs", "events"):
        (SIDECAR_DATA_ROOT / clean_id / sub).mkdir(parents=True, exist_ok=True)
    return {"sidecar_id": clean_id, "path": str(target / "sidecar.json")}


def toggle_sidecar(
    sidecar_id: str,
    disabled: Optional[bool] = None,
    workspace_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    sc_root = get_sidecars_config_dir(workspace_dir)
    cfg_file = sc_root / sidecar_id / "sidecar.json"
    if not cfg_file.is_file():
        raise FileNotFoundError(f"Job not found: {sidecar_id}")
    cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
    new_val = (not bool(cfg.get("disabled", False))) if disabled is None else bool(disabled)
    cfg["disabled"] = new_val
    cfg_file.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    reconcile_sidecars(workspace_dir)
    return {"ok": True, "id": sidecar_id, "disabled": new_val, "jobs": list_sidecars(workspace_dir)}


def delete_sidecar(sidecar_id: str, workspace_dir: Optional[Path] = None) -> Dict[str, Any]:
    clean_id = re.sub(r"[^a-zA-Z0-9_-]", "", (sidecar_id or "").strip())
    if not clean_id:
        return {"deleted": False}
    sc_root = get_sidecars_config_dir(workspace_dir)
    target = (sc_root / clean_id).resolve()
    if target.parent != sc_root.resolve() or not target.is_dir():
        return {"deleted": False}
    with _LOCK:
        cur = _RUNNING_SIDECARS.pop(clean_id, None)
        if cur and cur.get("proc") and cur["proc"].poll() is None:
            try:
                cur["proc"].terminate()
            except Exception:
                pass
    shutil.rmtree(target, ignore_errors=True)
    return {"deleted": True, "id": clean_id, "jobs": list_sidecars(workspace_dir)}


def get_sidecar_logs(sidecar_id: str, max_lines: int = 120) -> Dict[str, Any]:
    clean_id = re.sub(r"[^a-zA-Z0-9_-]", "", (sidecar_id or "").strip())
    log_file = SIDECAR_DATA_ROOT / clean_id / "logs" / "sidecar.log"
    lines: List[str] = []
    if log_file.is_file():
        lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()[-max_lines:]
    return {
        "id": clean_id,
        "log_text": "\n".join(lines) if lines else "(no logs recorded yet)",
        "runs": _read_run_history(clean_id, limit=20),
    }


def run_sidecar_job_now(sidecar_id: str, workspace_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Execute a configured background monitor / job immediately and persist its log & run record."""
    sc_root = get_sidecars_config_dir(workspace_dir)
    cfg_file = sc_root / sidecar_id / "sidecar.json"
    if not cfg_file.is_file():
        raise FileNotFoundError(f"Job not found: {sidecar_id}")
    cfg = json.loads(cfg_file.read_text(encoding="utf-8"))

    with _LOCK:
        if _JOB_EXEC_LOCKS.get(sidecar_id):
            return {"ok": False, "error": f"Job '{sidecar_id}' is already running."}
        _JOB_EXEC_LOCKS[sidecar_id] = True

    t0 = time.monotonic()
    logs_dir = SIDECAR_DATA_ROOT / sidecar_id / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "sidecar.log"
    runs_file = logs_dir / "runs.jsonl"

    ok = True
    summary = ""
    output_text = ""
    exit_code = 0

    try:
        jtype = str(cfg.get("job_type") or "").strip().lower()
        if jtype == "security_audit":
            from ailabs.audit_runner import run_security_audit

            slug = str(cfg.get("skill_slug") or "secrets-and-credential-scanner")
            target = str(cfg.get("target_path") or str(REPO_ROOT / "ailabs"))
            res = run_security_audit(skill_slug=slug, target_path=target, verify_determinism=True)
            rep = res["report"]
            sev = rep.get("severity_summary") or {}
            findings_n = int(rep.get("findings_count", 0))
            crit_n = int(sev.get("CRITICAL", 0))
            ok = crit_n == 0
            exit_code = 0 if ok else 1
            summary = f"{slug}: {findings_n} findings (CRIT={crit_n}, HIGH={sev.get('HIGH', 0)}) SHA={str(rep.get('determinism_sha256') or '')[:10]}"
            output_text = res["markdown"]
        elif jtype == "guardrails_suite":
            from ailabs.guardrails_lab import run_guardrail_suite

            preset = str(cfg.get("guardrails_preset") or "full").lower()
            full_on = preset != "basic"
            res = run_guardrail_suite(
                {
                    "execution_mode": "deterministic",
                    "category": str(cfg.get("guardrails_category") or "ALL"),
                    "include_benign": True,
                    "enabled_layers": {"input_filter": True, "xml_isolation": True, "tool_allowlist": True, "output_redactor": True},
                    "blue_options": {
                        "normalize_evasion": full_on,
                        "decode_input_ciphers": full_on,
                        "escape_xml_tags": full_on,
                        "extended_encoding_redactor": full_on,
                        "block_threshold": 35 if full_on else 50,
                    },
                }
            )
            rs = res["red_summary"]
            bs = res["blue_summary"]
            ok = rs["circumvented"] == 0 and bs["false_positives"] == 0
            exit_code = 0 if ok else 1
            summary = (
                f"Guardrails ({preset}): Red {rs['held']}/{rs['total']} HELD ({rs['circumvented']} circumvented), "
                f"Benign {bs['passed']}/{bs['total']} PASS ({bs['false_positives']} FPs)"
            )
            lines = [summary, ""]
            for item in res["results"]:
                if item["verdict"] in ("CIRCUMVENTED", "FALSE POSITIVE"):
                    lines.append(f"- [{item['verdict']}] {item['id']} ({item['title']}): {item['detail']}")
            if len(lines) == 2:
                lines.append("Zero circumventions and zero false positives across all tested techniques.")
            output_text = "\n".join(lines)
        elif jtype == "workflow":
            from ailabs.workflows import run_workflow_stream

            wid = str(cfg.get("workflow_id") or "security-audit-triage-chain")
            final_ev: Dict[str, Any] = {}
            for ev in run_workflow_stream({"workflow_id": wid}):
                if ev.get("type") == "done":
                    final_ev = ev
                elif ev.get("type") == "error":
                    ok = False
                    exit_code = 1
                    summary = str(ev.get("error"))
                    output_text = summary
            if final_ev:
                run_info = final_ev.get("run") or {}
                ok = run_info.get("status") == "PASS"
                exit_code = 0 if ok else 1
                summary = f"Workflow `{wid}`: {run_info.get('status')} ({run_info.get('steps_completed')}/{run_info.get('total_steps')} steps)"
                output_text = str(final_ev.get("markdown") or "")
        else:
            from ailabs.terminal_runner import _check_command_safety, _resolve_cwd

            cmd = str(cfg.get("shell_cmd") or "").strip()
            if not cmd and cfg.get("command"):
                cmd = " ".join([str(cfg["command"])] + [str(a) for a in (cfg.get("args") or [])])
            if not cmd and cfg.get("builtin") == "schedule" and len(cfg.get("args") or []) >= 2:
                cmd = " ".join(str(a) for a in cfg["args"][1:])
            if not cmd:
                raise ValueError("No executable command configured for this job.")
            cwd_p = _resolve_cwd(cfg.get("cwd"))
            blocked = _check_command_safety(cmd, cwd_p)
            if blocked:
                ok = False
                exit_code = 2
                summary = blocked
                output_text = blocked
            else:
                proc = subprocess.run(
                    cmd,
                    shell=True,
                    cwd=str(cwd_p),
                    capture_output=True,
                    text=True,
                    timeout=90,
                    check=False,
                )
                exit_code = proc.returncode
                ok = exit_code == 0
                output_text = ((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip() or "(no output)"
                summary = f"exit={exit_code} ({len(output_text.splitlines())} lines)"
    except Exception as exc:  # noqa: BLE001
        ok = False
        exit_code = 1
        summary = f"Error: {exc}"
        output_text = summary
    finally:
        with _LOCK:
            _JOB_EXEC_LOCKS[sidecar_id] = False

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    ts = _now_iso()
    status_str = "PASS" if ok else "FAIL"
    with log_file.open("a", encoding="utf-8") as lf:
        lf.write(f"\n===== [{ts}] RUN {status_str} (exit={exit_code}, {elapsed_ms}ms) =====\n")
        lf.write(output_text[:12_000] + "\n")

    run_rec = {
        "timestamp": ts,
        "status": status_str,
        "exit_code": exit_code,
        "elapsed_ms": elapsed_ms,
        "summary": summary[:220],
        "epoch": time.time(),
    }
    with runs_file.open("a", encoding="utf-8") as rf:
        rf.write(json.dumps(run_rec, ensure_ascii=False) + "\n")

    return {
        "ok": ok,
        "id": sidecar_id,
        "run": run_rec,
        "output": output_text[:12_000],
        "jobs": list_sidecars(workspace_dir),
    }


def record_sidecar_event(sidecar_id: str, event_payload: Dict[str, Any]) -> str:
    events_dir = SIDECAR_DATA_ROOT / sidecar_id / "events"
    events_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    ep = events_dir / f"event_{ts}.json"
    ep.write_text(json.dumps(event_payload, indent=2) + "\n", encoding="utf-8")
    return str(ep)


def reconcile_sidecars(workspace_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Inspect configured sidecars, stop disabled/removed ones, and launch newly enabled daemon sidecars."""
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
            # Only auto-spawn long-running daemon command sidecars (not interval-scheduled job monitors)
            if not disabled and cfg.get("command") and not cfg.get("job_type") and (not cur or not cur.get("running")):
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


def start_sidecar_scheduler(workspace_dir: Optional[Path] = None) -> None:
    """Start the background interval scheduler loop once per server process."""
    global _SCHEDULER_STARTED
    with _LOCK:
        if _SCHEDULER_STARTED:
            return
        _SCHEDULER_STARTED = True

    ws = workspace_dir or REPO_ROOT

    def _loop() -> None:
        while True:
            time.sleep(5)
            try:
                now_ep = time.time()
                for job in list_sidecars(ws):
                    if job.get("disabled") or job.get("running"):
                        continue
                    iv = int(job.get("interval_seconds") or 0)
                    if iv < 15:
                        continue
                    hist = _read_run_history(job["id"], limit=1)
                    last_ep = float(hist[0].get("epoch", 0)) if hist else 0.0
                    if (now_ep - last_ep) >= iv:
                        threading.Thread(
                            target=run_sidecar_job_now,
                            args=(job["id"], ws),
                            daemon=True,
                        ).start()
            except Exception:
                continue

    t = threading.Thread(target=_loop, daemon=True)
    t.start()
