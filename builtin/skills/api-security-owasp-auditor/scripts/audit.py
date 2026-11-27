#!/usr/bin/env python3
"""Standalone Zero-Dependency Security Auditor for `api-security-owasp-auditor` (OWASP API Security Top 10 (2023))."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List

SKILL_SLUG = 'api-security-owasp-auditor'
SKILL_TITLE = 'OWASP API Security Top 10 Auditor'
FRAMEWORK = 'OWASP API Security Top 10 (2023)'
TARGET_GLOBS = ['*.py', '*.js', '*.ts', '*.yaml', '*.yml', '*.json', '*.go']
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ailabs_data", "dist", "build"}

RULES: List[Dict[str, str]] = [
    {
        'id': 'API1-BOLA',
        'severity': 'HIGH',
        'title': 'Object-ID Route Parameter Potentially Missing Ownership Check',
        'pattern': '(@app\\.(get|post|put|delete|route)\\([^)]*<[^>]*id[^>]*>|router\\.(get|post|put|delete)\\([^)]*:id\\b)',
        'remediation': 'Verify server-side ownership/tenant ACL check comparing resource owner against authenticated principal.',
    },
    {
        'id': 'API3-MASS',
        'severity': 'HIGH',
        'title': 'Potential Mass Assignment From Raw Request Body',
        'pattern': '(\\*\\*request\\.(json|form|get_json)|Object\\.assign\\([^,]+,\\s*req\\.body|\\.\\.\\.req\\.body)',
        'remediation': 'Explicitly allowlist editable fields via typed Pydantic/Zod schemas before persistence.',
    },
    {
        'id': 'API4-LIMIT',
        'severity': 'MEDIUM',
        'title': 'Unbounded Query / Pagination Limit',
        'pattern': '(SELECT\\s+\\*\\s+FROM(?!.*LIMIT)|\\.find\\(\\{\\s*\\}\\)(?!.*limit))',
        'remediation': 'Enforce strict page size caps, request body size limits, and per-principal rate limiting.',
    },
    {
        'id': 'API8-DEBUG',
        'severity': 'HIGH',
        'title': 'Debug Mode Enabled in Web Service',
        'pattern': '(debug\\s*=\\s*True|DEBUG\\s*=\\s*True|app\\.run\\([^)]*debug\\s*=\\s*True)',
        'remediation': 'Disable debug mode and stack-trace exposure in production deployments.',
    },
]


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
    digest = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    payload["determinism_sha256"] = digest
    return payload


def to_markdown(report: Dict[str, Any]) -> str:
    sev = report["severity_summary"]
    out = [
        f"# {report['title']} (`{report['skill']}`)",
        f"- **Framework:** {report['framework']}",
        f"- **Target:** `{report['target']}` ({report['files_scanned']} files scanned)",
        f"- **Findings:** {report['findings_count']} (CRITICAL: {sev['CRITICAL']}, HIGH: {sev['HIGH']}, MEDIUM: {sev['MEDIUM']}, INFO: {sev['INFO']})",
        f"- **SHA-256 Digest:** `{report['determinism_sha256']}`",
        "",
    ]
    if not report["findings"]:
        out.append("No rule matches detected in scanned files.")
        return "\n".join(out)
    out.append("| Severity | Rule | Location | Finding | Remediation |")
    out.append("| :--- | :--- | :--- | :--- | :--- |")
    for f in report["findings"][:50]:
        out.append(f"| **{f['severity']}** | `{f['rule_id']}` | `{f['file']}:L{f['line']}` | {f['title']} | {f['remediation']} |")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=f"{SKILL_TITLE} CLI Auditor")
    ap.add_argument("--target", default=".", help="Target file or directory to audit")
    ap.add_argument("--format", choices=["json", "markdown"], default="json")
    ap.add_argument("--verify-determinism", action="store_true", help="Run twice and verify identical SHA-256")
    ns = ap.parse_args()

    r1 = scan_target(ns.target)
    if ns.verify_determinism:
        r2 = scan_target(ns.target)
        r1["determinism_verified"] = (r1["determinism_sha256"] == r2["determinism_sha256"])
    print(to_markdown(r1) if ns.format == "markdown" else canonical_json(r1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
