"""AiLabs Skill Package Manager — Import (.zip / SKILL.md / URL), Export (.zip), & Delete Custom Skills.

Strict safety & clean-room hygiene:
  - Rejects path traversal (`..` / absolute paths) inside uploaded ZIP archives.
  - Rejects external third-party vendor-attributed skills via `_is_external_google_attributed`.
  - Never deletes built-in skills under `<repo_root>/builtin/skills/`.
"""

from __future__ import annotations

import base64
import io
import re
import shutil
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from ailabs.brain import REPO_ROOT
from ailabs.customizations import (
    BUILTIN_DIR,
    GLOBAL_CONFIG_DIR,
    _current_username,
    _is_external_google_attributed,
    discover_all_customizations,
    parse_yaml_frontmatter,
)


def _scope_skills_dir(workspace_dir: Path, scope: str) -> Path:
    sc = (scope or "shared").strip().lower()
    if sc == "personal":
        d = workspace_dir / ".ailabs" / "personal" / _current_username() / "skills"
    elif sc == "global":
        d = GLOBAL_CONFIG_DIR / "skills"
    elif sc == "project":
        d = workspace_dir / ".ailabs" / "skills"
    else:
        d = workspace_dir / ".ailabs" / "shared" / "skills"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9_-]+", "-", (name or "").strip().lower()).strip("-") or "imported-skill"


def export_skill_zip(skill_name: str, workspace_dir: str | Path = REPO_ROOT) -> Tuple[str, bytes]:
    """Package any discovered skill directory into a portable .zip archive."""
    cust = discover_all_customizations(workspace_dir)
    match = next((s for s in cust.get("skills", []) if s.get("name") == skill_name), None)
    if not match:
        raise FileNotFoundError(f"Skill not found: {skill_name}")
    folder = Path(match["folder"]).resolve()
    if not folder.is_dir():
        raise FileNotFoundError(f"Skill directory missing: {folder}")

    slug = _safe_slug(match["name"])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(folder.rglob("*")):
            if not p.is_file():
                continue
            if any(part in p.parts for part in ("__pycache__", ".git", ".pytest_cache")):
                continue
            rel = p.relative_to(folder)
            zf.write(p, arcname=f"{slug}/{rel.as_posix()}")
    return f"{slug}.skill.zip", buf.getvalue()


def import_skill_package(
    workspace_dir: str | Path = REPO_ROOT,
    scope: str = "shared",
    filename: str = "",
    b64_data: Optional[str] = None,
    raw_markdown: Optional[str] = None,
    raw_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Import a skill from a `.zip` archive, raw `SKILL.md` text, or HTTPS raw URL."""
    ws = Path(workspace_dir).resolve()
    skills_root = _scope_skills_dir(ws, scope)

    # 1. URL fetch mode
    if raw_url and raw_url.strip():
        url = raw_url.strip()
        if not url.startswith(("https://", "http://")):
            raise ValueError("URL must start with https:// or http://")
        req = urllib.request.Request(url, headers={"User-Agent": "AiLabs-SkillImporter/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw_bytes = resp.read(4 * 1024 * 1024)
        if url.lower().endswith(".zip") or raw_bytes[:2] == b"PK":
            b64_data = base64.b64encode(raw_bytes).decode("ascii")
            filename = Path(url.split("?")[0]).name or "remote.zip"
        else:
            raw_markdown = raw_bytes.decode("utf-8", errors="replace")
            filename = Path(url.split("?")[0]).name or "SKILL.md"

    # 2. ZIP archive mode
    if b64_data and (filename.lower().endswith(".zip") or filename.lower().endswith(".skill")):
        raw_b64 = b64_data.split(",", 1)[1] if ("," in b64_data and b64_data.startswith("data:")) else b64_data
        raw_bytes = base64.b64decode(raw_b64)
        if len(raw_bytes) > 8 * 1024 * 1024:
            raise ValueError("Skill archive exceeds 8 MB safety cap.")

        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            members = [m for m in zf.infolist() if not m.is_dir() and not m.filename.startswith("__MACOSX/")]
            skill_md_member = next((m for m in members if Path(m.filename).name.upper() == "SKILL.MD"), None)
            if not skill_md_member:
                raise ValueError("ZIP archive does not contain a SKILL.md file.")

            md_text = zf.read(skill_md_member).decode("utf-8", errors="replace")
            if _is_external_google_attributed(md_text):
                raise ValueError("Rejected: external third-party Google-published skill metadata is blocked by clean-room policy.")
            fm, _ = parse_yaml_frontmatter(md_text)
            slug = _safe_slug(fm.get("name") or Path(skill_md_member.filename).parent.name or Path(filename).stem)

            prefix_parts = Path(skill_md_member.filename).parent.parts
            dest_dir = (skills_root / slug).resolve()
            if dest_dir.parent != skills_root.resolve():
                raise ValueError("Invalid skill destination path.")
            if dest_dir.exists():
                shutil.rmtree(dest_dir)
            dest_dir.mkdir(parents=True, exist_ok=True)

            files_written = 0
            for m in members[:80]:
                mp = Path(m.filename)
                if mp.is_absolute() or ".." in mp.parts:
                    continue
                if prefix_parts and mp.parts[: len(prefix_parts)] == prefix_parts:
                    rel_parts = mp.parts[len(prefix_parts) :]
                else:
                    rel_parts = mp.parts
                if not rel_parts or ".." in rel_parts:
                    continue
                out_f = (dest_dir / Path(*rel_parts)).resolve()
                if not str(out_f).startswith(str(dest_dir)):
                    continue
                out_f.parent.mkdir(parents=True, exist_ok=True)
                out_f.write_bytes(zf.read(m))
                files_written += 1

        return {
            "ok": True,
            "name": slug,
            "scope": scope,
            "files_written": files_written,
            "path": str(dest_dir / "SKILL.md"),
        }

    # 3. Standalone SKILL.md text/upload mode
    if b64_data and not raw_markdown:
        raw_b64 = b64_data.split(",", 1)[1] if ("," in b64_data and b64_data.startswith("data:")) else b64_data
        raw_markdown = base64.b64decode(raw_b64).decode("utf-8", errors="replace")

    md_body = (raw_markdown or "").strip()
    if not md_body:
        raise ValueError("No skill file content or URL provided.")
    if _is_external_google_attributed(md_body):
        raise ValueError("Rejected: external third-party Google-published skill metadata is blocked by clean-room policy.")

    fm, _ = parse_yaml_frontmatter(md_body)
    slug = _safe_slug(fm.get("name") or Path(filename or "custom-skill").stem)
    if not md_body.startswith("---"):
        md_body = f"---\nname: {slug}\ndescription: Imported skill {slug}\n---\n\n{md_body}\n"

    dest_dir = (skills_root / slug).resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    target_md = dest_dir / "SKILL.md"
    target_md.write_text(md_body, encoding="utf-8")
    return {
        "ok": True,
        "name": slug,
        "scope": scope,
        "files_written": 1,
        "path": str(target_md),
    }


def delete_custom_skill(skill_path: str, workspace_dir: str | Path = REPO_ROOT) -> Dict[str, Any]:
    """Delete a user-created custom skill folder; strictly refuses to delete built-in skills."""
    p = Path(skill_path or "").resolve()
    if p.is_file() and p.name.upper() == "SKILL.MD":
        skill_dir = p.parent
    elif p.is_dir() and (p / "SKILL.md").is_file():
        skill_dir = p
    else:
        raise FileNotFoundError("Valid skill path not found.")

    if str(skill_dir).startswith(str(BUILTIN_DIR.resolve())):
        raise ValueError("Built-in skills are protected and cannot be deleted.")

    allowed_roots = [
        (Path(workspace_dir).resolve() / ".ailabs").resolve(),
        (REPO_ROOT / "skills_workspace").resolve(),
        (REPO_ROOT.parent / "skillforge-ai" / "skills_workspace").resolve(),
        GLOBAL_CONFIG_DIR.resolve(),
    ]
    if not any(str(skill_dir).startswith(str(r)) for r in allowed_roots):
        raise ValueError("Refused: path is outside managed AiLabs/SkillForge skill directories.")

    shutil.rmtree(skill_dir)
    return {"ok": True, "deleted": True, "removed_dir": str(skill_dir)}
