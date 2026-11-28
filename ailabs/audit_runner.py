"""AiLabs One-Click Deterministic Security Audit Runner (31 Built-in Cybersecurity Skills).

Discovers every runnable built-in security skill (`builtin/skills/<slug>/scripts/audit.py`),
executes it in an isolated subprocess with `--verify-determinism --format json`,
formats exportable Markdown & JSON evidence, and logs recent runs in `.ailabs_data/audit_history.json`.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ailabs.brain import APP_DATA_DIR, REPO_ROOT

BUILTIN_SKILLS_DIR = REPO_ROOT / "builtin" / "skills"
AUDIT_HISTORY_FILE = APP_DATA_DIR / "audit_history.json"

DOMAIN_MAP: Dict[str, str] = {
    "owasp-top10-code-auditor": "AppSec & SAST",
    "secrets-and-credential-scanner": "AppSec & SAST",
    "auth-and-jwt-security-reviewer": "AppSec & SAST",
    "api-security-owasp-auditor": "AppSec & SAST",
    "crypto-hygiene-auditor": "AppSec & SAST",
    "threat-model-stride-architect": "AppSec & SAST",
    "aws-iam-least-privilege-auditor": "CloudSec, K8s & IaC",
    "k8s-zero-trust-network-verifier": "CloudSec, K8s & IaC",
    "terraform-iac-security-scanner": "CloudSec, K8s & IaC",
    "dockerfile-and-container-hardener": "CloudSec, K8s & IaC",
    "gcp-iam-and-vpcsc-auditor": "CloudSec, K8s & IaC",
    "cicd-github-actions-hardener": "Supply Chain & CI/CD",
    "sbom-and-cve-dependency-triage": "Supply Chain & CI/CD",
    "slsa-artifact-attestation-verifier": "Supply Chain & CI/CD",
    "siem-log-and-ioc-hunter": "SOC & Blue Team",
    "mitre-attack-mapper": "SOC & Blue Team",
    "sigma-and-yara-rule-author": "SOC & Blue Team",
    "phishing-and-email-header-analyzer": "SOC & Blue Team",
    "incident-response-playbook-runner": "SOC & Blue Team",
    "pcap-and-network-triage": "SOC & Blue Team",
    "agent-skill-and-mcp-security-auditor": "AI & Agentic Security",
    "llm-prompt-injection-redteam-tester": "AI & Agentic Security",
    "rag-access-control-and-pii-auditor": "AI & Agentic Security",
    "soc2-continuous-control-monitor": "InfoSec GRC & Identity",
    "gdpr-pii-dataflow-lineage-scanner": "InfoSec GRC & Identity",
    "nist-csf-and-800-53-mapper": "InfoSec GRC & Identity",
    "iso27001-and-cis-benchmark-auditor": "InfoSec GRC & Identity",
    "uar-access-group-auditor": "InfoSec GRC & Identity",
    "zero-standing-privilege-checker": "InfoSec GRC & Identity",
    "vuln-sla-and-7gate-validator": "InfoSec GRC & Identity",
    "compliance-master-orchestrator": "InfoSec GRC & Identity",
    # 10 New Code Quality, Supply Chain, Web/Mobile, & AI/Data Engineering Skills
    "dead-code-and-complexity-auditor": "Code Quality & Engineering",
    "performance-and-memory-hotspot-auditor": "Code Quality & Engineering",
    "sql-and-schema-migration-auditor": "Code Quality & Engineering",
    "test-coverage-and-flaky-test-auditor": "Code Quality & Engineering",
    "repo-release-readiness-auditor": "Code Quality & Engineering",
    "web-headers-and-tls-posture-auditor": "AppSec & SAST",
    "mobile-and-electron-security-auditor": "AppSec & SAST",
    "oss-license-and-supply-chain-auditor": "Supply Chain & CI/CD",
    "dataset-quality-and-pii-leakage-auditor": "AI & Data Engineering",
    "prompt-and-tool-schema-auditor": "AI & Data Engineering",
}


def _parse_frontmatter(md_text: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    m = re.match(r"^---\s*\n(.*?)\n---", md_text, re.DOTALL)
    if not m:
        return out
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def list_runnable_audits() -> List[Dict[str, Any]]:
    """Return all built-in security skills that include an executable `scripts/audit.py`."""
    items: List[Dict[str, Any]] = []
    if not BUILTIN_SKILLS_DIR.is_dir():
        return items
    for d in sorted(BUILTIN_SKILLS_DIR.iterdir(), key=lambda p: p.name):
        if not d.is_dir():
            continue
        script = d / "scripts" / "audit.py"
        skill_md = d / "SKILL.md"
        if not script.is_file() or not skill_md.is_file():
            continue
        fm = _parse_frontmatter(skill_md.read_text(encoding="utf-8", errors="ignore"))
        items.append(
            {
                "slug": d.name,
                "title": fm.get("name") or d.name,
                "description": fm.get("description") or "",
                "domain": DOMAIN_MAP.get(d.name, "Cybersecurity"),
                "script_path": str(script),
                "skill_md_path": str(skill_md),
            }
        )
    return items


def load_audit_history() -> List[Dict[str, Any]]:
    if not AUDIT_HISTORY_FILE.is_file():
        return []
    try:
        data = json.loads(AUDIT_HISTORY_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:  # noqa: BLE001
        return []


def _append_audit_history(entry: Dict[str, Any]) -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    hist = load_audit_history()
    hist.insert(0, entry)
    AUDIT_HISTORY_FILE.write_text(json.dumps(hist[:30], indent=2) + "\n", encoding="utf-8")


def _format_markdown_report(report: Dict[str, Any]) -> str:
    sev = report.get("severity_summary") or {}
    lines = [
        f"# {report.get('title') or report.get('skill')}",
        "",
        f"- **Skill:** `{report.get('skill')}`",
        f"- **Framework:** {report.get('framework') or 'Defensive Security Audit'}",
        f"- **Target Path:** `{report.get('target')}`",
        f"- **Files Scanned:** {report.get('files_scanned', 0)}",
        f"- **Total Findings:** {report.get('findings_count', 0)}",
        f"- **Determinism Verified:** `{report.get('determinism_verified', False)}` (`{report.get('determinism_sha256', '')}`)",
        "",
        "## Severity Summary",
        "",
        "| CRITICAL | HIGH | MEDIUM | LOW | INFO |",
        "| :---: | :---: | :---: | :---: | :---: |",
        f"| {sev.get('CRITICAL', 0)} | {sev.get('HIGH', 0)} | {sev.get('MEDIUM', 0)} | {sev.get('LOW', 0)} | {sev.get('INFO', 0)} |",
        "",
        "## Findings",
        "",
    ]
    findings = report.get("findings") or []
    if not findings:
        lines.append("No findings matched this rule set in the target directory.")
    else:
        lines.append("| Severity | Rule ID | File | Line | Title | Remediation |")
        lines.append("| :--- | :--- | :--- | :---: | :--- | :--- |")
        for f in findings[:250]:
            lines.append(
                f"| **{f.get('severity', '')}** | `{f.get('rule_id', '')}` | `{f.get('file', '')}` | {f.get('line', '')} | "
                f"{str(f.get('title', '')).replace('|', '/')} | {str(f.get('remediation', '')).replace('|', '/')} |"
            )
    return "\n".join(lines) + "\n"


def run_security_audit(
    skill_slug: str,
    target_path: Optional[str] = None,
    verify_determinism: bool = True,
) -> Dict[str, Any]:
    """Execute a built-in cybersecurity skill script cleanly and return structured JSON + Markdown."""
    slug = (skill_slug or "").strip()
    if not slug or "/" in slug or "\\" in slug or slug in (".", ".."):
        raise ValueError("Invalid skill slug.")

    skill_dir = (BUILTIN_SKILLS_DIR / slug).resolve()
    if skill_dir.parent != BUILTIN_SKILLS_DIR.resolve():
        raise ValueError("Skill path outside built-in skills directory.")

    script = skill_dir / "scripts" / "audit.py"
    if not script.is_file():
        raise FileNotFoundError(f"Audit script not found for skill: {slug}")

    raw_target = (target_path or str(REPO_ROOT / "ailabs")).strip()
    target = Path(os.path.expanduser(raw_target)).resolve()
    if not target.exists():
        raise FileNotFoundError(f"Target path does not exist: {target}")

    cmd = [sys.executable, str(script), "--target", str(target), "--format", "json"]
    if verify_determinism:
        cmd.append("--verify-determinism")

    t0 = time.monotonic()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    elapsed_ms = int((time.monotonic() - t0) * 1000)

    if proc.returncode != 0 and not proc.stdout.strip():
        raise RuntimeError(f"Audit script failed (exit {proc.returncode}): {proc.stderr.strip()}")

    report = json.loads(proc.stdout)
    # Attach absolute paths on each finding for clickable /workspace?file=... navigation
    target_base = target if target.is_dir() else target.parent
    for f in report.get("findings", []):
        rel_f = f.get("file") or ""
        if rel_f:
            abs_p = (target_base / rel_f).resolve()
            f["abs_path"] = str(abs_p) if abs_p.exists() else str(target)
        f["skill_slug"] = slug

    markdown = _format_markdown_report(report)
    run_record = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "skill": slug,
        "title": report.get("title") or slug,
        "target": str(target),
        "files_scanned": report.get("files_scanned", 0),
        "findings_count": report.get("findings_count", 0),
        "severity_summary": report.get("severity_summary") or {},
        "determinism_verified": bool(report.get("determinism_verified", False)),
        "determinism_sha256": report.get("determinism_sha256") or "",
        "elapsed_ms": elapsed_ms,
    }
    _append_audit_history(run_record)

    return {
        "ok": True,
        "elapsed_ms": elapsed_ms,
        "report": report,
        "markdown": markdown,
        "history": load_audit_history()[:12],
    }


def list_audit_domains() -> List[Dict[str, Any]]:
    counts: Dict[str, int] = {}
    for s in list_runnable_audits():
        d = s.get("domain") or "Cybersecurity"
        counts[d] = counts.get(d, 0) + 1
    return [{"domain": dom, "count": cnt} for dom, cnt in sorted(counts.items())]


def run_batch_audit(
    domain: str = "ALL",
    target_path: Optional[str] = None,
    skill_slugs: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Run multiple deterministic skills concurrently, deduplicate findings, and compute a 0-100 posture score."""
    import concurrent.futures
    import hashlib

    all_skills = list_runnable_audits()
    if skill_slugs:
        slug_set = set(skill_slugs)
        selected = [s for s in all_skills if s["slug"] in slug_set]
        label = f"Selected ({len(selected)} skills)"
    elif domain and domain.upper() != "ALL":
        selected = [s for s in all_skills if s.get("domain") == domain]
        label = f"{domain} Suite ({len(selected)} skills)"
    else:
        selected = all_skills
        label = f"Full Repository Suite ({len(selected)} skills)"

    if not selected:
        raise ValueError(f"No runnable audit skills matched domain '{domain}'.")

    raw_target = (target_path or str(REPO_ROOT / "ailabs")).strip()
    target = Path(os.path.expanduser(raw_target)).resolve()
    if not target.exists():
        raise FileNotFoundError(f"Target path does not exist: {target}")

    t0 = time.monotonic()

    def _run_one(sk: Dict[str, Any]) -> Dict[str, Any]:
        cmd = [sys.executable, sk["script_path"], "--target", str(target), "--format", "json", "--verify-determinism"]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45, check=False)
        if proc.returncode != 0 or not proc.stdout.strip():
            return {"skill": sk["slug"], "ok": False, "error": proc.stderr.strip()[:200]}
        rep = json.loads(proc.stdout)
        return {"skill": sk["slug"], "domain": sk["domain"], "ok": True, "report": rep}

    results: List[Dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(_run_one, sk) for sk in selected]
        for f in concurrent.futures.as_completed(futs):
            results.append(f.result())

    target_base = target if target.is_dir() else target.parent
    seen_keys = set()
    combined_findings: List[Dict[str, Any]] = []
    skill_summaries: List[Dict[str, Any]] = []
    max_files = 0
    all_det_ok = True

    for r in sorted(results, key=lambda x: x["skill"]):
        if not r.get("ok"):
            all_det_ok = False
            skill_summaries.append({"skill": r["skill"], "ok": False, "findings_count": 0, "error": r.get("error", "")})
            continue
        rep = r["report"]
        max_files = max(max_files, int(rep.get("files_scanned", 0)))
        if not rep.get("determinism_verified"):
            all_det_ok = False
        skill_summaries.append({
            "skill": r["skill"],
            "domain": r.get("domain", ""),
            "ok": True,
            "files_scanned": rep.get("files_scanned", 0),
            "findings_count": rep.get("findings_count", 0),
            "determinism_sha256": rep.get("determinism_sha256", ""),
        })
        for fl in rep.get("findings", []):
            key = (fl.get("rule_id"), fl.get("file"), fl.get("line"))
            if key in seen_keys:
                continue
            seen_keys.add(key)
            item = dict(fl)
            item["skill_slug"] = r["skill"]
            rel_f = item.get("file") or ""
            if rel_f:
                abs_p = (target_base / rel_f).resolve()
                item["abs_path"] = str(abs_p) if abs_p.exists() else str(target)
            combined_findings.append(item)

    sev_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3, "INFO": 4}
    combined_findings.sort(key=lambda x: (sev_rank.get(str(x.get("severity")).upper(), 9), x.get("file", ""), int(x.get("line") or 0)))

    sev_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0, "INFO": 0}
    for f in combined_findings:
        s = str(f.get("severity") or "INFO").upper()
        sev_counts[s] = sev_counts.get(s, 0) + 1

    penalty = min(
        100,
        sev_counts["CRITICAL"] * 15 + sev_counts["HIGH"] * 7 + sev_counts["MEDIUM"] * 2 + sev_counts["LOW"] * 1,
    )
    posture_score = max(0, 100 - penalty)
    elapsed_ms = int((time.monotonic() - t0) * 1000)

    digest_payload = json.dumps(
        [{"skill": s["skill"], "sha": s.get("determinism_sha256", "")} for s in skill_summaries],
        sort_keys=True,
    )
    batch_sha = hashlib.sha256(digest_payload.encode("utf-8")).hexdigest()

    report = {
        "skill": f"batch:{domain}",
        "title": label,
        "framework": f"Multi-Skill Deterministic Suite · Posture Score {posture_score}/100",
        "target": str(target),
        "files_scanned": max_files,
        "findings_count": len(combined_findings),
        "severity_summary": sev_counts,
        "posture_score": posture_score,
        "skills_executed": len(selected),
        "skill_summaries": skill_summaries,
        "determinism_verified": all_det_ok,
        "determinism_sha256": batch_sha,
        "findings": combined_findings[:400],
    }

    md = _format_markdown_report(report)
    _append_audit_history({
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "skill": f"batch:{domain}",
        "title": label,
        "target": str(target),
        "files_scanned": max_files,
        "findings_count": len(combined_findings),
        "severity_summary": sev_counts,
        "posture_score": posture_score,
        "determinism_verified": all_det_ok,
        "determinism_sha256": batch_sha,
        "elapsed_ms": elapsed_ms,
    })

    return {
        "ok": True,
        "batch": True,
        "elapsed_ms": elapsed_ms,
        "posture_score": posture_score,
        "report": report,
        "markdown": md,
        "history": load_audit_history()[:12],
    }
