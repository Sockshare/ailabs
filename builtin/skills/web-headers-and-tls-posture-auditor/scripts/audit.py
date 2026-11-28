#!/usr/bin/env python3
"""Standalone Zero-Dependency Deterministic Auditor for `web-headers-and-tls-posture-auditor` (OWASP Secure Headers Project & Mozilla TLS Guidelines)."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List

SKILL_SLUG = 'web-headers-and-tls-posture-auditor'
SKILL_TITLE = 'Web Security Headers, Cookies & TLS Posture Auditor'
FRAMEWORK = 'OWASP Secure Headers Project & Mozilla TLS Guidelines'
TARGET_GLOBS = ['*.py', '*.js', '*.ts', '*.conf', '*.nginx', '*.yaml', '*.yml', '*.json', '*.html']
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ailabs_data", "dist", "build"}

RULES: List[Dict[str, str]] = [{'id': 'WEB-TLS-NOVERIFY', 'severity': 'CRITICAL', 'title': 'Disabled TLS Certificate Verification (verify=False / rejectUnauthorized: false)', 'pattern': '(?:verify\\s*=\\s*False|rejectUnauthorized\\s*:\\s*false|NODE_TLS_REJECT_UNAUTHORIZED\\s*=\\s*[\'\\"]?0|ssl\\._create_unverified_context)', 'remediation': 'Enable strict TLS certificate verification and configure trusted CA bundles instead of disabling validation.'}, {'id': 'WEB-CORS-CREDS-STAR', 'severity': 'HIGH', 'title': 'Overly Permissive CORS Wildcard Near Credentials Configuration', 'pattern': '(?:Access-Control-Allow-Origin[\'\\"]?\\s*[:,]\\s*[\'\\"]?\\*[\'\\"]?[\\s\\S]{0,160}Credentials|allow_origins\\s*=\\s*\\[\\s*[\'\\"]\\*[\'\\"]\\s*\\][\\s\\S]{0,160}allow_credentials\\s*=\\s*True)', 'remediation': "Never combine wildcard '*' origins with credentials; allowlist exact trusted origins explicitly."}, {'id': 'WEB-COOKIE-INSECURE', 'severity': 'MEDIUM', 'title': 'Cookie Configured With HttpOnly=False or Secure=False', 'pattern': '(?:httponly\\s*[:=]\\s*false|secure\\s*[:=]\\s*false)', 'remediation': 'Set HttpOnly=True, Secure=True, and SameSite=Lax/Strict on all session and authentication cookies.'}, {'id': 'WEB-WEAK-TLS', 'severity': 'HIGH', 'title': 'Deprecated SSL/TLS Protocol Version (SSLv2 / SSLv3 / TLSv1.0 / TLSv1.1)', 'pattern': '\\b(?:SSLv2|SSLv3|TLSv1(?:\\.0|\\.1)?|PROTOCOL_TLSv1(?:_1)?)\\b', 'remediation': 'Enforce TLS 1.2+ (prefer TLS 1.3) across all reverse proxies and HTTP clients.'}]


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False)


def _matches_globs(name: str) -> bool:
    return any(fnmatch.fnmatch(name, g) for g in TARGET_GLOBS)


def scan_target(target_path: str, max_files: int = 400) -> Dict[str, Any]:
    root = Path(os.path.expanduser(target_path)).resolve()
    files: List[Path] = []
    if root.is_file():
        files = [root]
    elif root.is_dir():
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for fn in sorted(filenames):
                if _matches_globs(fn):
                    files.append(Path(dirpath) / fn)
                    if len(files) >= max_files:
                        break
            if len(files) >= max_files:
                break

    compiled_rules = [(r, re.compile(r["pattern"], re.IGNORECASE | re.MULTILINE)) for r in RULES]
    findings: List[Dict[str, Any]] = []
    for fp in files:
        try:
            text = fp.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        lines = text.splitlines()
        rel = str(fp.relative_to(root)) if root.is_dir() else fp.name
        for rule, rx in compiled_rules:
            for m in rx.finditer(text):
                line_no = text[: m.start()].count("\n") + 1
                snippet = lines[line_no - 1].strip()[:160] if 1 <= line_no <= len(lines) else ""
                findings.append(
                    {
                        "rule_id": rule["id"],
                        "severity": rule["severity"],
                        "title": rule["title"],
                        "file": rel,
                        "line": line_no,
                        "snippet": snippet,
                        "remediation": rule["remediation"],
                    }
                )
                if len(findings) >= 200:
                    break

    findings.sort(key=lambda x: (x["file"], x["line"], x["rule_id"]))
    sev_counts: Dict[str, int] = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "INFO": 0}
    for f in findings:
        sev_counts[f["severity"]] = sev_counts.get(f["severity"], 0) + 1

    payload = {
        "skill": SKILL_SLUG,
        "title": SKILL_TITLE,
        "framework": FRAMEWORK,
        "target": str(root),
        "files_scanned": len(files),
        "findings_count": len(findings),
        "severity_summary": sev_counts,
        "findings": findings,
    }
    payload["determinism_sha256"] = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    return payload


def render_markdown(report: Dict[str, Any]) -> str:
    sev = report["severity_summary"]
    lines = [
        f"# {report['title']} — Deterministic Audit Report",
        "",
        f"- **Skill:** `{report['skill']}`",
        f"- **Framework:** {report['framework']}",
        f"- **Target:** `{report['target']}`",
        f"- **Files Scanned:** {report['files_scanned']}",
        f"- **Total Findings:** {report['findings_count']}",
        f"- **Canonical SHA-256:** `{report['determinism_sha256']}`",
        "",
        f"| CRITICAL | HIGH | MEDIUM | LOW | INFO |",
        f"| :---: | :---: | :---: | :---: | :---: |",
        f"| {sev['CRITICAL']} | {sev['HIGH']} | {sev['MEDIUM']} | {sev['LOW']} | {sev['INFO']} |",
        "",
    ]
    for f in report["findings"][:100]:
        lines.append(f"- **[{f['severity']}] `{f['rule_id']}`** — `{f['file']}:{f['line']}` — {f['title']} ({f['remediation']})")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=f"{SKILL_TITLE} deterministic CLI auditor")
    ap.add_argument("--target", default=".", help="File or directory to audit")
    ap.add_argument("--format", choices=("json", "markdown"), default="markdown")
    ap.add_argument("--verify-determinism", action="store_true", help="Run twice and verify identical SHA-256")
    ns = ap.parse_args()

    r1 = scan_target(ns.target)
    if ns.verify_determinism:
        r2 = scan_target(ns.target)
        r1["determinism_verified"] = r1["determinism_sha256"] == r2["determinism_sha256"]
        if not r1["determinism_verified"]:
            raise SystemExit("Determinism verification FAILED")

    print(canonical_json(r1) if ns.format == "json" else render_markdown(r1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
