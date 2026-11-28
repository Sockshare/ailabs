#!/usr/bin/env python3
"""Deterministic Pre-Release & Repository Hygiene Auditor."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List

SKILL_SLUG = "repo-release-readiness-auditor"
SKILL_TITLE = "Repository Release Readiness Auditor"
FRAMEWORK = "Open-Source Release & Git Hygiene"
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ailabs_data", "dist", "build"}
LINE_RULES = [
    ("REL-DEBUGGER", "HIGH", "Leftover Interactive Debugger Breakpoint (pdb / breakpoint / debugger)", r"(?:\bbreakpoint\s*\(|\bpdb\.set_trace\s*\(|^\s*debugger\s*;?$)", "Remove interactive debugger breakpoints before committing or releasing."),
    ("REL-LOCAL-HOME", "MEDIUM", "Hardcoded Local Workstation Home Path (/Users/ or /home/)", r"(?:/Users/[a-zA-Z0-9._-]+/|/home/[a-zA-Z0-9._-]+/)", "Replace hardcoded home directory paths with relative paths, Path.home(), or environment variables."),
    ("REL-FIXME-MARKER", "INFO", "Unresolved FIXME / XXX Marker", r"\b(?:FIXME|XXX)\b", "Resolve or convert FIXME markers into tracked issues before release."),
]


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False)


def scan_target(target_path: str, max_files: int = 400) -> Dict[str, Any]:
    root = Path(os.path.expanduser(target_path)).resolve()
    findings: List[Dict[str, Any]] = []
    files: List[Path] = []

    if root.is_dir():
        for req_name, sev, rem in (
            ("README.md", "MEDIUM", "Add a README.md with architecture overview and quickstart commands."),
            ("LICENSE", "LOW", "Add an explicit LICENSE file (e.g., MIT or Apache-2.0) before publishing."),
            (".gitignore", "LOW", "Add a .gitignore to prevent __pycache__, .env, and build artifacts from leaking."),
        ):
            if not (root / req_name).exists() and not (root.parent / req_name).exists():
                findings.append({
                    "rule_id": f"REL-MISSING-{req_name.upper().replace('.', '')}",
                    "severity": sev, "title": f"Missing {req_name} in repository root",
                    "file": req_name, "line": 1, "snippet": f"{req_name} not found", "remediation": rem,
                })
        for dp, dns, fns in os.walk(root):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
            for fn in sorted(fns):
                fp = Path(dp) / fn
                files.append(fp)
                if len(files) >= max_files:
                    break
            if len(files) >= max_files:
                break
    elif root.is_file():
        files = [root]

    compiled = [(rid, sev, title, re.compile(pat, re.M), rem) for rid, sev, title, pat, rem in LINE_RULES]
    for fp in files:
        rel = str(fp.relative_to(root)) if root.is_dir() else fp.name
        try:
            sz = fp.stat().st_size
        except Exception:
            continue
        if sz > 5 * 1024 * 1024:
            findings.append({
                "rule_id": "REL-LARGE-BLOB", "severity": "MEDIUM",
                "title": f"Large file ({sz // (1024*1024)} MB) present in workspace",
                "file": rel, "line": 1, "snippet": f"{sz} bytes",
                "remediation": "Move large binaries/models out of Git or track via Git LFS / release assets.",
            })
            continue
        if fp.suffix.lower() not in {".py", ".js", ".ts", ".jsx", ".tsx", ".sh", ".md", ".yaml", ".yml", ".json", ".html"}:
            continue
        txt = fp.read_text(encoding="utf-8", errors="ignore")
        lines = txt.splitlines()
        for rid, sev, title, rx, rem in compiled:
            for m in rx.finditer(txt):
                ln = txt[: m.start()].count("\n") + 1
                findings.append({
                    "rule_id": rid, "severity": sev, "title": title, "file": rel, "line": ln,
                    "snippet": lines[ln - 1].strip()[:140] if 1 <= ln <= len(lines) else "",
                    "remediation": rem,
                })

    findings = sorted(findings, key=lambda x: (x["file"], x["line"], x["rule_id"]))[:200]
    sev_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "INFO": 0}
    for f in findings:
        sev_counts[f["severity"]] = sev_counts.get(f["severity"], 0) + 1
    payload = {
        "skill": SKILL_SLUG, "title": SKILL_TITLE, "framework": FRAMEWORK, "target": str(root),
        "files_scanned": len(files), "findings_count": len(findings),
        "severity_summary": sev_counts, "findings": findings,
    }
    payload["determinism_sha256"] = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
    return payload


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=".")
    ap.add_argument("--format", choices=("json", "markdown"), default="markdown")
    ap.add_argument("--verify-determinism", action="store_true")
    ns = ap.parse_args()
    r1 = scan_target(ns.target)
    if ns.verify_determinism:
        r2 = scan_target(ns.target)
        r1["determinism_verified"] = r1["determinism_sha256"] == r2["determinism_sha256"]
        if not r1["determinism_verified"]:
            raise SystemExit("Determinism verification FAILED")
    print(canonical_json(r1) if ns.format == "json" else f"# {SKILL_TITLE}\nFindings: {r1['findings_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
