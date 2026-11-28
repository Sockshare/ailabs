#!/usr/bin/env python3
"""AST-Based Deterministic Dead Code & Complexity Auditor."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Set

SKILL_SLUG = "dead-code-and-complexity-auditor"
SKILL_TITLE = "Dead Code & Cyclomatic Complexity Auditor"
FRAMEWORK = "Python AST Maintainability & Complexity"
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ailabs_data", "dist", "build"}
BRANCH_NODES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.ExceptHandler, ast.IfExp)


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False)


def _complexity(node: ast.AST) -> int:
    score = 1
    for child in ast.walk(node):
        if isinstance(child, BRANCH_NODES):
            score += 1
        elif isinstance(child, ast.BoolOp):
            score += max(0, len(child.values) - 1)
    return score


def scan_target(target_path: str, max_files: int = 400) -> Dict[str, Any]:
    root = Path(os.path.expanduser(target_path)).resolve()
    files: List[Path] = []
    if root.is_file() and root.suffix == ".py":
        files = [root]
    elif root.is_dir():
        for dp, dns, fns in os.walk(root):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
            for fn in sorted(fns):
                if fn.endswith(".py"):
                    files.append(Path(dp) / fn)
                    if len(files) >= max_files:
                        break
            if len(files) >= max_files:
                break

    findings: List[Dict[str, Any]] = []
    for fp in files:
        try:
            src = fp.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(src, filename=str(fp))
        except Exception:
            continue
        lines = src.splitlines()
        rel = str(fp.relative_to(root)) if root.is_dir() else fp.name

        # Collect used Name/Attribute roots across module
        used_names: Set[str] = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                used_names.add(n.id)
            elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
                used_names.add(n.value.id)
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                # Keep stringified type annotations / __all__ mentions
                for tok in n.value.replace(",", " ").split():
                    used_names.add(tok.strip("[]()\"'"))

        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler) and node.type is None:
                ln = getattr(node, "lineno", 1)
                findings.append({
                    "rule_id": "AST-BARE-EXCEPT",
                    "severity": "MEDIUM",
                    "title": "Bare except: catches SystemExit and KeyboardInterrupt",
                    "file": rel,
                    "line": ln,
                    "snippet": lines[ln - 1].strip()[:140] if 1 <= ln <= len(lines) else "except:",
                    "remediation": "Replace bare `except:` with `except Exception:` or a specific exception type.",
                })
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                ln = getattr(node, "lineno", 1)
                end_ln = getattr(node, "end_lineno", ln)
                span = max(1, end_ln - ln + 1)
                cc = _complexity(node)
                if cc > 14:
                    findings.append({
                        "rule_id": "AST-HIGH-COMPLEXITY",
                        "severity": "MEDIUM",
                        "title": f"Function `{node.name}` has high cyclomatic complexity ({cc} branches)",
                        "file": rel,
                        "line": ln,
                        "snippet": lines[ln - 1].strip()[:140] if 1 <= ln <= len(lines) else node.name,
                        "remediation": "Extract cohesive helper functions to bring cyclomatic complexity below 12.",
                    })
                if span > 90:
                    findings.append({
                        "rule_id": "AST-LONG-FUNC",
                        "severity": "LOW",
                        "title": f"Function `{node.name}` is {span} lines long",
                        "file": rel,
                        "line": ln,
                        "snippet": lines[ln - 1].strip()[:140] if 1 <= ln <= len(lines) else node.name,
                        "remediation": "Split oversized functions into smaller, unit-testable routines.",
                    })

        # Top-level unused import check (skip __init__.py re-exports and __future__)
        if fp.name != "__init__.py":
            for stmt in tree.body:
                if isinstance(stmt, ast.Import):
                    for alias in stmt.names:
                        bound = alias.asname or alias.name.split(".")[0]
                        if bound not in used_names and not bound.startswith("_"):
                            ln = getattr(stmt, "lineno", 1)
                            findings.append({
                                "rule_id": "AST-UNUSED-IMPORT",
                                "severity": "LOW",
                                "title": f"Potentially unused import `{bound}`",
                                "file": rel,
                                "line": ln,
                                "snippet": lines[ln - 1].strip()[:140] if 1 <= ln <= len(lines) else f"import {bound}",
                                "remediation": f"Remove unused import `{bound}` if not needed for side effects.",
                            })
                elif isinstance(stmt, ast.ImportFrom) and stmt.module != "__future__":
                    for alias in stmt.names:
                        if alias.name == "*":
                            continue
                        bound = alias.asname or alias.name
                        if bound not in used_names and not bound.startswith("_"):
                            ln = getattr(stmt, "lineno", 1)
                            findings.append({
                                "rule_id": "AST-UNUSED-IMPORT",
                                "severity": "LOW",
                                "title": f"Potentially unused import `{bound}` from `{stmt.module}`",
                                "file": rel,
                                "line": ln,
                                "snippet": lines[ln - 1].strip()[:140] if 1 <= ln <= len(lines) else bound,
                                "remediation": f"Remove unused imported symbol `{bound}`.",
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
    if ns.format == "json":
        print(canonical_json(r1))
    else:
        print(f"# {SKILL_TITLE}\nFiles: {r1['files_scanned']} | Findings: {r1['findings_count']} | SHA-256: {r1['determinism_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
