#!/usr/bin/env python3
"""Deterministic Test Coverage & Flaky Test Auditor."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List

SKILL_SLUG = "test-coverage-and-flaky-test-auditor"
SKILL_TITLE = "Test Coverage & Flaky Test Auditor"
FRAMEWORK = "Deterministic CI Test Reliability"
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ailabs_data", "dist", "build"}

FLAKY_RULES = [
    ("TEST-SLEEP-WAIT", "MEDIUM", "Hardcoded time.sleep() in Test Suite (Flaky Timing)", r"\btime\.sleep\(", "Poll condition with short backoff or mock clock instead of fixed sleeps."),
    ("TEST-UNSEEDED-RNG", "LOW", "Unseeded Random Call in Test Suite", r"\brandom\.(?:randint|choice|random|uniform)\(", "Seed random.Random(fixed_seed) for reproducible test runs."),
    ("TEST-LIVE-HTTP", "MEDIUM", "Live External HTTPS Call Inside Test File", r"https://(?!example\.com|localhost|127\.0\.0\.1)", "Mock external network endpoints so tests stay offline and deterministic."),
    ("TEST-TRIVIAL-ASSERT", "LOW", "No-op `assert True` Statement in Test File", r"^\s*assert\s+True\s*$", "Replace trivial assert True with a behavioral assertion."),
]


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False)


def scan_target(target_path: str, max_files: int = 400) -> Dict[str, Any]:
    root = Path(os.path.expanduser(target_path)).resolve()
    files: List[Path] = []
    if root.is_file():
        files = [root]
    elif root.is_dir():
        for dp, dns, fns in os.walk(root):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
            for fn in sorted(fns):
                if fn.endswith((".py", ".js", ".ts")):
                    files.append(Path(dp) / fn)
                    if len(files) >= max_files:
                        break
            if len(files) >= max_files:
                break

    findings: List[Dict[str, Any]] = []
    test_files = [f for f in files if "test" in f.name.lower() or "tests" in f.parts]
    test_corpus = ""
    compiled = [(rid, sev, title, re.compile(pat, re.M), rem) for rid, sev, title, pat, rem in FLAKY_RULES]

    for tf in test_files:
        txt = tf.read_text(encoding="utf-8", errors="ignore")
        test_corpus += "\n" + txt
        lines = txt.splitlines()
        rel = str(tf.relative_to(root)) if root.is_dir() else tf.name
        for rid, sev, title, rx, rem in compiled:
            for m in rx.finditer(txt):
                ln = txt[: m.start()].count("\n") + 1
                findings.append({
                    "rule_id": rid, "severity": sev, "title": title, "file": rel, "line": ln,
                    "snippet": lines[ln - 1].strip()[:140] if 1 <= ln <= len(lines) else "",
                    "remediation": rem,
                })

    # Check source .py modules with no reference in any test file
    if test_files:
        for sf in files:
            if sf in test_files or sf.suffix != ".py" or sf.name in ("__init__.py", "setup.py"):
                continue
            if sf.stem not in test_corpus:
                rel = str(sf.relative_to(root)) if root.is_dir() else sf.name
                findings.append({
                    "rule_id": "TEST-UNCOVERED-MODULE", "severity": "INFO",
                    "title": f"Module `{sf.stem}` has no direct reference in discovered test files",
                    "file": rel, "line": 1, "snippet": rel,
                    "remediation": f"Add focused unit tests covering core functions in `{sf.name}`.",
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
