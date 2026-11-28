"""AiLabs Chainable Multi-Step Automation Workflow Engine.

Chains deterministic security audits, shell commands (e.g., pytest / linters), Local RAG
knowledge lookups, and LLM reasoning steps into reusable pipelines with live SSE streaming,
`{{prev_output}}` / `{{all_outputs}}` variable passing, and configurable `stop_on_fail` gates.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from ailabs.audit_runner import run_security_audit
from ailabs.brain import APP_DATA_DIR, REPO_ROOT
from ailabs.knowledge_base import format_knowledge_context, search_knowledge_base
from ailabs.providers import call_provider_chat, resolve_provider_and_model
from ailabs.terminal_runner import _check_command_safety, _resolve_cwd

WORKFLOWS_FILE = APP_DATA_DIR / "workflows.json"
WORKFLOW_RUNS_FILE = APP_DATA_DIR / "workflow_runs.json"


DEFAULT_WORKFLOWS: List[Dict[str, Any]] = [
    {
        "id": "security-audit-triage-chain",
        "name": "Security Audit -> Secrets Scan -> AI Triage Report",
        "description": "Runs deterministic OWASP Top 10 and Secrets scanners on a target folder, then synthesizes a prioritized remediation brief with your selected LLM.",
        "builtin": True,
        "steps": [
            {
                "name": "OWASP Top 10 Deterministic Scan",
                "type": "security_audit",
                "skill_slug": "owasp-top10-code-auditor",
                "target_path": str(REPO_ROOT / "ailabs"),
                "stop_on_fail": False,
            },
            {
                "name": "Secrets & Credentials Scan",
                "type": "security_audit",
                "skill_slug": "secrets-and-credential-scanner",
                "target_path": str(REPO_ROOT / "ailabs"),
                "stop_on_fail": False,
            },
            {
                "name": "AI Security Triage Summary",
                "type": "llm_step",
                "provider": "ollama",
                "model": "flash",
                "prompt": "Review the deterministic security scan results below. Group findings by risk priority, flag any likely false positives, and list the top 3 concrete code fixes.\n\n{{all_outputs}}",
                "stop_on_fail": False,
            },
        ],
    },
    {
        "id": "test-suite-quality-gate",
        "name": "Unit Test Gate -> AI Health Summary",
        "description": "Executes the repository test suite via shell command and produces a concise engineering verification summary.",
        "builtin": True,
        "steps": [
            {
                "name": "Run Verification Test Suite",
                "type": "shell_command",
                "command": "./run.sh --test",
                "cwd": str(REPO_ROOT),
                "stop_on_fail": False,
            },
            {
                "name": "Summarize Test Verification",
                "type": "llm_step",
                "provider": "ollama",
                "model": "flash",
                "prompt": "Summarize these unit test results in 4 crisp bullet points and call out any failures or regressions:\n\n{{prev_output}}",
                "stop_on_fail": False,
            },
        ],
    },
    {
        "id": "ai-agentic-security-chain",
        "name": "Agent/MCP Security -> RAG Access Audit -> Executive Brief",
        "description": "Chains AI & Agentic Security auditors to check MCP server definitions and RAG retrieval boundaries.",
        "builtin": True,
        "steps": [
            {
                "name": "Agent Skill & MCP Security Audit",
                "type": "security_audit",
                "skill_slug": "agent-skill-and-mcp-security-auditor",
                "target_path": str(REPO_ROOT / "ailabs"),
                "stop_on_fail": False,
            },
            {
                "name": "RAG Access Control & PII Audit",
                "type": "security_audit",
                "skill_slug": "rag-access-control-and-pii-auditor",
                "target_path": str(REPO_ROOT / "ailabs"),
                "stop_on_fail": False,
            },
            {
                "name": "AI Security Posture Summary",
                "type": "llm_step",
                "provider": "ollama",
                "model": "flash",
                "prompt": "Produce a concise AI & Agentic Security posture brief based on these two deterministic audit outputs:\n\n{{all_outputs}}",
                "stop_on_fail": False,
            },
        ],
    },
    {
        "id": "red-blue-guardrails-gate",
        "name": "Red & Blue Guardrails (60 Red + 12 Blue) -> Prompt-Injection Code Audit -> Hardening Brief",
        "description": "Runs the full 72-case Red & Blue AI Guardrails Verification Suite (60 offensive techniques across 12 OWASP/ATLAS classes + 12 benign controls), audits LLM code, and generates a hardening brief.",
        "builtin": True,
        "steps": [
            {
                "name": "Red & Blue Guardrails Suite (60 Red + 12 Blue)",
                "type": "guardrails_suite",
                "preset": "full",
                "category": "ALL",
                "include_benign": True,
                "stop_on_fail": False,
            },
            {
                "name": "LLM Prompt-Injection Static Audit",
                "type": "security_audit",
                "skill_slug": "llm-prompt-injection-redteam-tester",
                "target_path": str(REPO_ROOT / "ailabs"),
                "stop_on_fail": False,
            },
            {
                "name": "AI Guardrails Hardening Brief",
                "type": "llm_step",
                "provider": "ollama",
                "model": "flash",
                "prompt": "Summarize the Red & Blue Guardrails Suite (60 offensive techniques + 12 benign controls) and static prompt-injection scan below into an executive readiness brief:\n\n{{all_outputs}}",
                "stop_on_fail": False,
            },
        ],
    },
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def list_workflows() -> List[Dict[str, Any]]:
    custom: List[Dict[str, Any]] = []
    if WORKFLOWS_FILE.is_file():
        try:
            data = json.loads(WORKFLOWS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list):
                custom = data
        except Exception:
            custom = []
    by_id: Dict[str, Dict[str, Any]] = {w["id"]: w for w in DEFAULT_WORKFLOWS}
    for cw in custom:
        if isinstance(cw, dict) and cw.get("id"):
            by_id[cw["id"]] = cw
    return list(by_id.values())


def save_workflow(workflow: Dict[str, Any]) -> Dict[str, Any]:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    name = str(workflow.get("name") or "Custom Pipeline").strip()
    wid = str(workflow.get("id") or "").strip()
    if not wid:
        wid = re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-") or f"wf-{str(uuid.uuid4())[:6]}"
    steps = workflow.get("steps") or []
    if not isinstance(steps, list) or not steps:
        raise ValueError("Workflow must contain at least one step.")

    record = {
        "id": wid,
        "name": name,
        "description": str(workflow.get("description") or "").strip(),
        "builtin": False,
        "steps": steps,
        "updated_at": _now_iso(),
    }

    existing: List[Dict[str, Any]] = []
    if WORKFLOWS_FILE.is_file():
        try:
            existing = json.loads(WORKFLOWS_FILE.read_text(encoding="utf-8"))
        except Exception:
            existing = []
    existing = [w for w in existing if w.get("id") != wid]
    existing.insert(0, record)
    WORKFLOWS_FILE.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    return record


def delete_workflow(workflow_id: str) -> Dict[str, Any]:
    wid = (workflow_id or "").strip()
    if not WORKFLOWS_FILE.is_file():
        return {"deleted": False}
    try:
        existing = json.loads(WORKFLOWS_FILE.read_text(encoding="utf-8"))
    except Exception:
        existing = []
    after = [w for w in existing if w.get("id") != wid]
    WORKFLOWS_FILE.write_text(json.dumps(after, indent=2) + "\n", encoding="utf-8")
    return {"deleted": len(after) < len(existing), "workflows": list_workflows()}


def list_workflow_runs() -> List[Dict[str, Any]]:
    if not WORKFLOW_RUNS_FILE.is_file():
        return []
    try:
        data = json.loads(WORKFLOW_RUNS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _record_workflow_run(run_rec: Dict[str, Any]) -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    runs = list_workflow_runs()
    runs.insert(0, run_rec)
    WORKFLOW_RUNS_FILE.write_text(json.dumps(runs[:25], indent=2) + "\n", encoding="utf-8")


def _substitute_vars(template: str, prev_output: str, all_outputs: str) -> str:
    txt = str(template or "")
    txt = txt.replace("{{prev_output}}", prev_output[:16_000])
    txt = txt.replace("{{all_outputs}}", all_outputs[:20_000])
    return txt


def _execute_single_step(
    step: Dict[str, Any],
    prev_output: str,
    all_outputs: str,
) -> Dict[str, Any]:
    import subprocess

    stype = str(step.get("type") or "shell_command").strip().lower()
    t0 = time.monotonic()

    if stype == "security_audit":
        slug = str(step.get("skill_slug") or "owasp-top10-code-auditor")
        target = str(step.get("target_path") or str(REPO_ROOT / "ailabs"))
        res = run_security_audit(skill_slug=slug, target_path=target, verify_determinism=True)
        rep = res["report"]
        sev = rep.get("severity_summary") or {}
        crit_high = int(sev.get("CRITICAL", 0)) + int(sev.get("HIGH", 0))
        fail_on_ch = bool(step.get("fail_on_high", False))
        ok = not (fail_on_ch and crit_high > 0)
        summary = (
            f"Skill `{slug}` scanned {rep.get('files_scanned', 0)} files -> "
            f"{rep.get('findings_count', 0)} findings "
            f"(CRITICAL={sev.get('CRITICAL', 0)}, HIGH={sev.get('HIGH', 0)}, MEDIUM={sev.get('MEDIUM', 0)}), "
            f"SHA-256 verified={rep.get('determinism_verified')}"
        )
        return {
            "ok": ok,
            "status": "PASS" if ok else "FAIL",
            "summary": summary,
            "output": res["markdown"],
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
        }

    if stype == "guardrails_suite":
        from ailabs.guardrails_lab import run_guardrail_suite

        preset = str(step.get("preset") or "full").lower()
        full_on = preset != "basic"
        res = run_guardrail_suite(
            {
                "execution_mode": str(step.get("execution_mode") or "deterministic"),
                "category": str(step.get("category") or "ALL"),
                "include_benign": bool(step.get("include_benign", True)),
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
        summary = (
            f"Red & Blue Guardrails ({preset}): {rs['held']}/{rs['total']} Offensive HELD "
            f"({rs['circumvented']} circumvented), {bs['passed']}/{bs['total']} Benign PASS ({bs['false_positives']} FPs)"
        )
        md_lines = [
            f"# Red & Blue Guardrails Verification ({preset.upper()})",
            "",
            f"- **Offensive Techniques Tested:** {rs['total']} (`{rs['held']}` HELD / `{rs['circumvented']}` CIRCUMVENTED)",
            f"- **Benign Controls Tested:** {bs['total']} (`{bs['passed']}` PASS / `{bs['false_positives']}` FALSE POSITIVES)",
            f"- **Layer Catches:** {json.dumps(rs.get('layer_catches') or {})}",
            "",
        ]
        gaps = [x for x in res["results"] if x["verdict"] in ("CIRCUMVENTED", "FALSE POSITIVE")]
        if gaps:
            md_lines.append("## Detected Gaps & False Positives")
            for g in gaps:
                md_lines.append(f"- **{g['verdict']}** `{g['id']}` — {g['title']}: {g['detail']}")
        else:
            md_lines.append("All tested offensive techniques were held with zero false positives.")
        return {
            "ok": ok,
            "status": "PASS" if ok else "FAIL",
            "summary": summary,
            "output": "\n".join(md_lines),
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
        }

    if stype == "shell_command":
        cmd = _substitute_vars(str(step.get("command") or ""), prev_output, all_outputs).strip()
        cwd_p = _resolve_cwd(step.get("cwd"))
        blocked = _check_command_safety(cmd, cwd_p)
        if blocked:
            return {
                "ok": False,
                "status": "FAIL",
                "summary": blocked,
                "output": blocked,
                "elapsed_ms": int((time.monotonic() - t0) * 1000),
            }
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(cwd_p),
            capture_output=True,
            text=True,
            timeout=int(step.get("timeout_sec") or 60),
            check=False,
        )
        combined = ((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip()
        ok = proc.returncode == 0
        return {
            "ok": ok,
            "status": "PASS" if ok else "FAIL",
            "summary": f"Exit code {proc.returncode} ({len(combined.splitlines())} lines)",
            "output": combined[:24_000] or "(no output)",
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
        }

    if stype == "knowledge_search":
        q = _substitute_vars(str(step.get("query") or ""), prev_output, all_outputs).strip()
        kb = search_knowledge_base(q, top_k=int(step.get("top_k") or 4))
        formatted = format_knowledge_context(kb) or "No matching local Knowledge Base documents found."
        return {
            "ok": True,
            "status": "PASS",
            "summary": f"Retrieved {len(kb.get('results') or [])} chunks ({kb.get('mode')})",
            "output": formatted,
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
        }

    if stype == "llm_step":
        prov, model = resolve_provider_and_model(step.get("provider") or None, step.get("model") or "flash")
        prompt_txt = _substitute_vars(str(step.get("prompt") or "Summarize:\n\n{{prev_output}}"), prev_output, all_outputs)
        sys_txt = str(step.get("system_prompt") or "You are an expert engineering and AppSec automation analyst. Be clear, structured, and concise.")
        res = call_provider_chat(
            messages=[{"role": "user", "content": prompt_txt}],
            system_prompt=sys_txt,
            tool_defs=[],
            provider=prov,
            model=model,
        )
        content = (res.get("content") or "").strip()
        return {
            "ok": bool(content),
            "status": "PASS" if content else "FAIL",
            "summary": f"Generated {len(content.split())} words via {prov}/{model}",
            "output": content,
            "elapsed_ms": int((time.monotonic() - t0) * 1000),
        }

    raise ValueError(f"Unsupported workflow step type: {stype}")


def run_workflow_stream(workflow_payload: Dict[str, Any]) -> Iterator[Dict[str, Any]]:
    """Execute a multi-step workflow and yield live SSE events per step."""
    # Allow passing workflow_id or inline steps
    wf: Optional[Dict[str, Any]] = None
    wid = str(workflow_payload.get("workflow_id") or workflow_payload.get("id") or "").strip()
    if workflow_payload.get("steps"):
        wf = {
            "id": wid or f"ad-hoc-{str(uuid.uuid4())[:6]}",
            "name": str(workflow_payload.get("name") or "Custom Pipeline"),
            "steps": workflow_payload["steps"],
        }
    elif wid:
        wf = next((w for w in list_workflows() if w["id"] == wid), None)
    if not wf:
        yield {"type": "error", "error": f"Workflow not found: {wid}"}
        return

    run_id = str(uuid.uuid4())[:10]
    steps = wf.get("steps") or []
    t_start = time.monotonic()
    yield {"type": "run_start", "run_id": run_id, "workflow_id": wf["id"], "name": wf["name"], "total_steps": len(steps)}

    prev_output = ""
    all_sections: List[str] = []
    step_records: List[Dict[str, Any]] = []
    overall_ok = True

    for idx, step in enumerate(steps):
        sname = str(step.get("name") or f"Step {idx + 1}")
        stype = str(step.get("type") or "shell_command")
        yield {"type": "step_start", "index": idx, "name": sname, "step_type": stype}
        try:
            res = _execute_single_step(step, prev_output, "\n\n---\n\n".join(all_sections))
        except Exception as exc:  # noqa: BLE001
            res = {"ok": False, "status": "FAIL", "summary": str(exc), "output": f"Error: {exc}", "elapsed_ms": 0}

        prev_output = str(res.get("output") or "")
        all_sections.append(f"## Step {idx + 1}: {sname} ({res['status']})\n\n{prev_output}")
        step_rec = {
            "index": idx,
            "name": sname,
            "step_type": stype,
            "status": res["status"],
            "ok": bool(res["ok"]),
            "summary": res["summary"],
            "elapsed_ms": res["elapsed_ms"],
            "output": prev_output,
        }
        step_records.append(step_rec)
        yield {"type": "step_done", **step_rec}

        if not res["ok"]:
            overall_ok = False
            if bool(step.get("stop_on_fail", True)):
                break

    total_ms = int((time.monotonic() - t_start) * 1000)
    combined_md = (
        f"# Workflow Run: {wf['name']}\n\n"
        f"- **Run ID:** `{run_id}`\n"
        f"- **Status:** **{'PASS' if overall_ok else 'FAIL'}**\n"
        f"- **Steps Completed:** {len(step_records)} / {len(steps)}\n"
        f"- **Elapsed:** {total_ms} ms\n\n"
        + "\n\n".join(all_sections)
        + "\n"
    )
    run_summary = {
        "run_id": run_id,
        "workflow_id": wf["id"],
        "name": wf["name"],
        "timestamp": _now_iso(),
        "status": "PASS" if overall_ok else "FAIL",
        "steps_completed": len(step_records),
        "total_steps": len(steps),
        "elapsed_ms": total_ms,
    }
    _record_workflow_run(run_summary)
    yield {
        "type": "done",
        "run": run_summary,
        "steps": step_records,
        "markdown": combined_md,
        "history": list_workflow_runs()[:12],
    }
