#!/usr/bin/env python3
"""Deterministic ML/RAG Dataset Quality, Duplicate Leakage & PII Auditor."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Set

SKILL_SLUG = "dataset-quality-and-pii-leakage-auditor"
SKILL_TITLE = "Dataset Quality & PII Leakage Auditor"
FRAMEWORK = "ML Dataset Hygiene & PII Prevention"
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ailabs_data", "dist", "build"}
PII_RULES = [
    ("DATA-PII-SSN", "CRITICAL", "US SSN Pattern Found in Dataset", re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "Redact or tokenize SSNs before training or indexing."),
    ("DATA-PII-EMAIL", "MEDIUM", "Email Address Embedded in Dataset Record", re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"), "Anonymize personal email addresses unless synthetic/placeholder."),
    ("DATA-SECRET-KEY", "CRITICAL", "Potential API Key / Private Key in Dataset", re.compile(r"(?:sk-[a-zA-Z0-9]{20,}|AKIA[0-9A-Z]{16}|BEGIN (?:RSA |EC )?PRIVATE KEY)"), "Purge leaked secrets from datasets immediately and rotate exposed credentials."),
]


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False)


def scan_target(target_path: str, max_files: int = 200) -> Dict[str, Any]:
    root = Path(os.path.expanduser(target_path)).resolve()
    files: List[Path] = []
    if root.is_file():
        files = [root]
    elif root.is_dir():
        for dp, dns, fns in os.walk(root):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
            for fn in sorted(fns):
                if fn.endswith((".jsonl", ".csv", ".json")):
                    files.append(Path(dp) / fn)
                    if len(files) >= max_files:
                        break
            if len(files) >= max_files:
                break

    findings: List[Dict[str, Any]] = []
    for fp in files:
        try:
            if fp.stat().st_size > 10 * 1024 * 1024:
                continue
            txt = fp.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        rel = str(fp.relative_to(root)) if root.is_dir() else fp.name
        lines = txt.splitlines()

        if fp.suffix.lower() == ".jsonl":
            seen_hashes: Set[str] = set()
            dup_reported = 0
            for idx, ln in enumerate(lines, 1):
                s = ln.strip()
                if not s:
                    continue
                try:
                    json.loads(s)
                except Exception:
                    findings.append({
                        "rule_id": "DATA-MALFORMED-JSONL", "severity": "HIGH",
                        "title": "Malformed JSONL row cannot be parsed",
                        "file": rel, "line": idx, "snippet": s[:120],
                        "remediation": "Fix invalid JSON syntax or quarantine corrupted rows before ingestion.",
                    })
                    continue
                h = hashlib.sha256(s.encode("utf-8")).hexdigest()
                if h in seen_hashes and dup_reported < 5:
                    dup_reported += 1
                    findings.append({
                        "rule_id": "DATA-DUPLICATE-ROW", "severity": "MEDIUM",
                        "title": "Exact duplicate JSONL record (potential train/eval leakage)",
                        "file": rel, "line": idx, "snippet": s[:120],
                        "remediation": "Deduplicate dataset rows before splitting train/validation/test sets.",
                    })
                seen_hashes.add(h)

        for rid, sev, title, rx, rem in PII_RULES:
            hits_in_file = 0
            for m in rx.finditer(txt):
                val = m.group(0)
                if rid == "DATA-PII-EMAIL" and any(dom in val.lower() for dom in ("example.com", "example.org", "test.local", "noreply")):
                    continue
                ln = txt[: m.start()].count("\n") + 1
                findings.append({
                    "rule_id": rid, "severity": sev, "title": title, "file": rel, "line": ln,
                    "snippet": lines[ln - 1].strip()[:120] if 1 <= ln <= len(lines) else val,
                    "remediation": rem,
                })
                hits_in_file += 1
                if hits_in_file >= 5:
                    break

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
