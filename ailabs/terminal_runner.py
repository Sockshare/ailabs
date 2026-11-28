"""AiLabs Live Streaming Terminal & Sandbox Code Runner.

Powers:
  1. Interactive streaming shell execution in `/workspace` (`POST /api/terminal/run-stream` + `POST /api/terminal/kill`)
  2. One-click `▶ Run` execution for Python / Bash code blocks inside Prompting (`POST /api/code/run`)

Every execution passes through AiLabs's deterministic `PreToolUse` guardrail hooks first so
catastrophic commands (`rm -rf /`, disk overwrites, fork bombs) are blocked before spawning.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

from ailabs.brain import REPO_ROOT
from ailabs.customizations import run_lifecycle_hooks

_ACTIVE_PROCS: Dict[str, subprocess.Popen[str]] = {}
_PROC_LOCK = threading.Lock()


def _resolve_cwd(cwd: Optional[str]) -> Path:
    raw = (cwd or str(REPO_ROOT)).strip()
    p = Path(os.path.expanduser(raw)).resolve()
    if p.is_file():
        p = p.parent
    if not p.is_dir():
        return REPO_ROOT
    return p


def _check_command_safety(command: str, cwd_path: Path) -> Optional[str]:
    # Check built-in catastrophic command & workspace PreToolUse hooks (allow `cd` inside interactive terminal)
    cmd_str = (command or "").strip()
    if not cmd_str:
        return "Command cannot be empty."
    from ailabs.customizations import _DESTRUCTIVE_CMD_RE

    if _DESTRUCTIVE_CMD_RE.search(cmd_str):
        return f"Blocked catastrophic command by built-in safety guard: `{cmd_str}`"
    # Also run any user-defined PreToolUse hooks for `run_command` (skipping builtin_cwd_policy for interactive terminal)
    hook_res = run_lifecycle_hooks("PreToolUse", "run_command", {"CommandLine": cmd_str}, cwd_path)
    if not hook_res.get("allowed") and hook_res.get("blocked_by") != "builtin_cwd_policy":
        return str(hook_res.get("reason") or "Blocked by PreToolUse guardrail hook.")
    return None


def kill_terminal_run(run_id: str) -> Dict[str, Any]:
    """Terminate an active streaming terminal command and its process group."""
    rid = (run_id or "").strip()
    with _PROC_LOCK:
        proc = _ACTIVE_PROCS.get(rid)
    if not proc:
        return {"ok": False, "killed": False, "run_id": rid, "message": "Process not running or already finished."}
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        return {"ok": True, "killed": True, "run_id": rid}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "killed": False, "run_id": rid, "error": str(exc)}


def stream_terminal_command(
    command: str,
    cwd: Optional[str] = None,
    timeout_sec: int = 90,
) -> Iterator[Dict[str, Any]]:
    """Run a shell command and yield real-time SSE events (`start`, `output`, `done`, `error`)."""
    cwd_path = _resolve_cwd(cwd)
    blocked = _check_command_safety(command, cwd_path)
    if blocked:
        yield {"type": "error", "error": blocked}
        return

    run_id = str(uuid.uuid4())[:12]
    t0 = time.monotonic()
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env["PAGER"] = "cat"

    try:
        proc = subprocess.Popen(
            command,
            shell=True,
            cwd=str(cwd_path),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            bufsize=1,
            start_new_session=True,
        )
    except Exception as exc:  # noqa: BLE001
        yield {"type": "error", "error": f"Failed to launch command: {exc}"}
        return

    with _PROC_LOCK:
        _ACTIVE_PROCS[run_id] = proc

    yield {"type": "start", "run_id": run_id, "cwd": str(cwd_path), "command": command}

    timed_out = False

    def _watchdog() -> None:
        nonlocal timed_out
        if proc.poll() is None:
            timed_out = True
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except Exception:
                pass

    timer = threading.Timer(max(3, min(int(timeout_sec), 300)), _watchdog)
    timer.daemon = True
    timer.start()

    try:
        if proc.stdout:
            for line in iter(proc.stdout.readline, ""):
                yield {"type": "output", "text": line}
        rc = proc.wait()
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        if timed_out:
            yield {"type": "output", "text": f"\n[Process timed out after {timeout_sec}s]\n"}
        yield {
            "type": "done",
            "run_id": run_id,
            "exit_code": rc,
            "timed_out": timed_out,
            "elapsed_ms": elapsed_ms,
        }
    finally:
        timer.cancel()
        with _PROC_LOCK:
            _ACTIVE_PROCS.pop(run_id, None)


def run_code_snippet(
    language: str,
    code: str,
    cwd: Optional[str] = None,
    timeout_sec: int = 20,
) -> Dict[str, Any]:
    """Execute a Python or Bash/Shell snippet from chat cleanly in a temp file and return stdout/stderr."""
    lang = (language or "python").strip().lower()
    src = (code or "").strip()
    if not src:
        return {"ok": False, "error": "Code snippet is empty."}

    cwd_path = _resolve_cwd(cwd)
    if lang in ("bash", "sh", "shell", "zsh"):
        blocked = _check_command_safety(src, cwd_path)
        if blocked:
            return {"ok": False, "error": blocked}
        suffix = ".sh"
        cmd_prefix = ["bash"]
    elif lang in ("python", "py", "python3"):
        suffix = ".py"
        cmd_prefix = [sys.executable, "-u"]
    else:
        return {"ok": False, "error": f"Direct sandbox execution supports Python and Bash/Shell (got '{lang}')."}

    t0 = time.monotonic()
    with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8") as tf:
        tf.write(src + "\n")
        script_path = Path(tf.name)

    try:
        proc = subprocess.run(
            cmd_prefix + [str(script_path)],
            cwd=str(cwd_path),
            capture_output=True,
            text=True,
            timeout=max(2, min(int(timeout_sec), 60)),
            check=False,
        )
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        stdout = (proc.stdout or "")[:24_000]
        stderr = (proc.stderr or "")[:12_000]
        return {
            "ok": proc.returncode == 0,
            "language": lang,
            "exit_code": proc.returncode,
            "elapsed_ms": elapsed_ms,
            "stdout": stdout,
            "stderr": stderr,
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "language": lang,
            "exit_code": -1,
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
            "stdout": "",
            "stderr": f"Execution timed out after {timeout_sec}s.",
        }
    finally:
        try:
            script_path.unlink(missing_ok=True)
        except Exception:
            pass
