"""AiLabs Closed-Loop Security Remediation Engine (Detect -> AI Patch -> Diff -> Apply/Undo -> Re-Scan).

Powers the `✨ Fix with AI` workflow on `/audits`:
  1. Reads the exact source file window around a finding's line number.
  2. Prompts the chosen local Ollama or cloud LLM to produce a surgical security patch.
  3. Computes an exact unified diff (`difflib.unified_diff`).
  4. Applies the patch cleanly with an automatic snapshot stored in `.ailabs_data/patch_backups/` for 1-click Undo.
  5. Re-runs the deterministic `scripts/audit.py` scanner to verify the finding is actually resolved.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ailabs.audit_runner import run_security_audit
from ailabs.brain import APP_DATA_DIR
from ailabs.providers import call_provider_chat, resolve_provider_and_model

BACKUP_DIR = APP_DATA_DIR / "patch_backups"


def _extract_json_or_code(reply: str) -> Dict[str, str]:
    """Parse structured JSON or fallback code block returned by local/cloud LLMs."""
    txt = (reply or "").strip()
    # Try JSON object first
    m_json = re.search(r"\{[\s\S]*\}", txt)
    if m_json:
        try:
            obj = json.loads(m_json.group(0))
            if isinstance(obj, dict) and ("fixed_code" in obj or "replacement" in obj):
                return {
                    "explanation": str(obj.get("explanation") or "").strip(),
                    "original_code": str(obj.get("original_code") or "").strip("\n"),
                    "fixed_code": str(obj.get("fixed_code") or obj.get("replacement") or "").strip("\n"),
                }
        except Exception:
            pass

    # Fallback: extract first fenced code block
    m_code = re.search(r"```[a-zA-Z0-9_-]*\n([\s\S]*?)```", txt)
    fixed = m_code.group(1).strip("\n") if m_code else ""
    explanation = re.sub(r"```[\s\S]*?```", "", txt).strip()
    return {"explanation": explanation, "original_code": "", "fixed_code": fixed}


def _build_unified_diff(file_label: str, before: str, after: str) -> Dict[str, Any]:
    diff_lines = list(
        difflib.unified_diff(
            before.splitlines(),
            after.splitlines(),
            fromfile=f"a/{file_label}",
            tofile=f"b/{file_label}",
            lineterm="",
            n=3,
        )
    )
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    return {
        "diff": "\n".join(diff_lines),
        "lines_added": added,
        "lines_removed": removed,
    }


def generate_finding_remediation(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Ask the chosen provider/model to draft a surgical patch for a specific audit finding."""
    raw_file = str(payload.get("abs_path") or payload.get("file") or "").strip()
    if not raw_file:
        raise ValueError("Missing file path for remediation.")
    fp = Path(os.path.expanduser(raw_file)).resolve()
    if not fp.is_file():
        raise FileNotFoundError(f"Target file not found: {fp}")

    full_text = fp.read_text(encoding="utf-8", errors="replace")
    all_lines = full_text.splitlines()
    line_no = max(1, min(int(payload.get("line") or 1), max(1, len(all_lines))))

    # Extract a surgical context window around the finding line
    win_start = max(1, line_no - 12)
    win_end = min(len(all_lines), line_no + 12)
    window_lines = all_lines[win_start - 1 : win_end]
    window_raw = "\n".join(window_lines)
    numbered_window = "\n".join(f"{win_start + i}: {ln}" for i, ln in enumerate(window_lines))

    rule_id = str(payload.get("rule_id") or "SECURITY-RULE")
    title = str(payload.get("title") or "Security Finding")
    severity = str(payload.get("severity") or "HIGH")
    remediation_hint = str(payload.get("remediation") or "Remediate the vulnerability safely.")
    snippet = str(payload.get("snippet") or "")

    prov, model = resolve_provider_and_model(
        payload.get("provider") or None,
        payload.get("model") or "pro",
    )

    sys_prompt = (
        "You are a senior Application Security Engineer producing minimal, surgical, production-ready code patches. "
        "Preserve indentation, surrounding behavior, and imports. "
        "Respond ONLY with a valid JSON object containing three keys: "
        '{"explanation": "1-2 sentence summary of the security fix", '
        '"original_code": "exact contiguous lines from the snippet to replace", '
        '"fixed_code": "the secure replacement lines with matching indentation"}.'
    )
    user_prompt = (
        f"Fix this {severity} security finding in `{fp.name}` at line {line_no}:\n"
        f"- Rule ID: {rule_id}\n"
        f"- Title: {title}\n"
        f"- Matched Snippet: {snippet}\n"
        f"- Required Remediation: {remediation_hint}\n\n"
        f"Code window (lines {win_start}-{win_end}):\n```\n{numbered_window}\n```\n\n"
        "Return ONLY the JSON object (`explanation`, `original_code`, `fixed_code`). "
        "Do NOT include line numbers in `original_code` or `fixed_code`."
    )

    llm_res = call_provider_chat(
        messages=[{"role": "user", "content": user_prompt}],
        system_prompt=sys_prompt,
        tool_defs=[],
        provider=prov,
        model=model,
    )
    raw_reply = (llm_res.get("content") or "").strip()
    parsed = _extract_json_or_code(raw_reply)
    orig_part = parsed.get("original_code") or ""
    fixed_part = parsed.get("fixed_code") or ""

    # Strip accidental line-number prefixes like "42: " if a small local model included them
    orig_clean = re.sub(r"^\s*\d+:\s?", "", orig_part, flags=re.M)
    fixed_clean = re.sub(r"^\s*\d+:\s?", "", fixed_part, flags=re.M)

    patched_text = full_text
    match_strategy = "none"
    if fixed_clean:
        if orig_clean and orig_clean in full_text:
            patched_text = full_text.replace(orig_clean, fixed_clean, 1)
            match_strategy = "exact_snippet"
        elif orig_part and orig_part in full_text:
            patched_text = full_text.replace(orig_part, fixed_clean, 1)
            match_strategy = "exact_raw"
        elif window_raw and len(fixed_clean.splitlines()) >= max(3, len(window_lines) - 4):
            patched_text = full_text.replace(window_raw, fixed_clean, 1)
            match_strategy = "window_replace"
        else:
            # Surgical single-line fallback if the model returned a 1-line replacement for line_no
            if len(fixed_clean.splitlines()) == 1 and 1 <= line_no <= len(all_lines):
                new_lines = list(all_lines)
                orig_indent = re.match(r"^(\s*)", all_lines[line_no - 1]).group(1)
                rep_ln = fixed_clean if fixed_clean.startswith(orig_indent) else (orig_indent + fixed_clean.lstrip())
                new_lines[line_no - 1] = rep_ln
                patched_text = "\n".join(new_lines) + ("\n" if full_text.endswith("\n") else "")
                match_strategy = "target_line_replace"

    diff_info = _build_unified_diff(fp.name, full_text, patched_text)
    return {
        "ok": True,
        "provider": prov,
        "model": model,
        "file_path": str(fp),
        "line": line_no,
        "rule_id": rule_id,
        "explanation": parsed.get("explanation") or "AI-generated remediation patch.",
        "match_strategy": match_strategy,
        "has_changes": patched_text != full_text,
        "diff": diff_info["diff"],
        "lines_added": diff_info["lines_added"],
        "lines_removed": diff_info["lines_removed"],
        "patched_content": patched_text,
        "window_before": window_raw,
        "fixed_snippet": fixed_clean,
        "raw_reply": raw_reply,
    }


def apply_remediation_patch(file_path: str, patched_content: str) -> Dict[str, Any]:
    """Atomically apply a remediation patch while storing a 1-click Undo backup snapshot."""
    fp = Path(os.path.expanduser((file_path or "").strip())).resolve()
    if not fp.is_file():
        raise FileNotFoundError(f"File not found: {fp}")

    original_content = fp.read_text(encoding="utf-8", errors="replace")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup_id = str(uuid.uuid4())[:12]
    backup_record = {
        "backup_id": backup_id,
        "file_path": str(fp),
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "original_content": original_content,
    }
    (BACKUP_DIR / f"{backup_id}.json").write_text(json.dumps(backup_record, ensure_ascii=False), encoding="utf-8")

    fp.write_text(patched_content, encoding="utf-8")
    diff_info = _build_unified_diff(fp.name, original_content, patched_content)
    return {
        "ok": True,
        "applied": True,
        "backup_id": backup_id,
        "file_path": str(fp),
        "diff": diff_info["diff"],
        "lines_added": diff_info["lines_added"],
        "lines_removed": diff_info["lines_removed"],
    }


def undo_remediation_patch(backup_id: str) -> Dict[str, Any]:
    """Restore the exact pre-patch file contents using its backup snapshot ID."""
    bid = re.sub(r"[^a-zA-Z0-9_-]", "", (backup_id or "").strip())
    bf = BACKUP_DIR / f"{bid}.json"
    if not bid or not bf.is_file():
        raise FileNotFoundError(f"Backup snapshot not found: {backup_id}")
    rec = json.loads(bf.read_text(encoding="utf-8"))
    fp = Path(rec["file_path"]).resolve()
    fp.write_text(rec["original_content"], encoding="utf-8")
    return {"ok": True, "restored": True, "backup_id": bid, "file_path": str(fp)}


def verify_finding_resolved(
    skill_slug: str,
    target_path: str,
    rule_id: str,
    rel_file: str,
    orig_line: int = 0,
) -> Dict[str, Any]:
    """Re-run the deterministic security skill and verify whether the patched finding is gone."""
    res = run_security_audit(skill_slug=skill_slug, target_path=target_path, verify_determinism=True)
    findings = res.get("report", {}).get("findings") or []
    matching: List[Dict[str, Any]] = []
    for f in findings:
        same_rule = str(f.get("rule_id") or "") == str(rule_id or "")
        same_file = str(f.get("file") or "").endswith(str(rel_file or "")) or str(rel_file or "").endswith(str(f.get("file") or ""))
        near_line = True if not orig_line else abs(int(f.get("line") or 0) - int(orig_line)) <= 8
        if same_rule and same_file and near_line:
            matching.append(f)

    return {
        "ok": True,
        "resolved": len(matching) == 0,
        "remaining_matching": len(matching),
        "audit_result": res,
    }
