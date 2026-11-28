"""AiLabs 6-Part Enterprise & Personal Customization Engine.

Replicates full multi-tier organizational + personal customization discovery, precedence,
path deduplication, progressive disclosure, and lifecycle hooks:

Customization Types:
  1. Rules        (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `rules/*.md` with `trigger: always_on | model_decision`)
  2. Skills       (`skills/<name>/SKILL.md` + `scripts/`, `references/`, `resources/`)
  3. Custom Agents(`agents/<name>/agent.json` or `agents/<name>.md`)
  4. Plugins      (`plugins/<name>/plugin.json` bundling `skills/` and `agents/`)
  5. Hooks        (`hooks.json` lifecycle scripts/guards for `PreToolUse` & `PostToolUse`)
  6. MCP Servers  (`mcp_config.json` with `eager` vs `lazy` tool loading)

Precedence Order (Highest -> Lowest):
  1. Workspace Personal (`.ailabs/personal/<username>/`)
  2. Workspace Project Hierarchical (walking up from CWD/open file to workspace root)
  3. Organization / Repository Shared (`.ailabs/shared/` — team-wide shared library)
  4. Declared JSON Configs (`skills.json`, `agents.json`, `plugins.json`)
  5. Global Machine Config (`~/.ailabs/config/` or `AILABS_CONFIG_DIR`)
  6. Built-in Customizations (`<ailabs_root>/builtin/`)
"""

from __future__ import annotations

import getpass
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILTIN_DIR = REPO_ROOT / "builtin"
GLOBAL_CONFIG_DIR = Path(os.environ.get("AILABS_CONFIG_DIR") or (Path.home() / ".ailabs" / "config")).expanduser()


def parse_yaml_frontmatter(text: str) -> Tuple[Dict[str, str], str]:
    """Lightweight zero-dependency YAML frontmatter parser (`--- ... ---`)."""
    if not text.startswith("---"):
        return {}, text
    end_idx = text.find("\n---", 3)
    if end_idx == -1:
        return {}, text
    fm_raw = text[3:end_idx].strip()
    body = text[end_idx + 4 :].lstrip("\n")
    meta: Dict[str, str] = {}
    current_key: Optional[str] = None
    multiline_buf: List[str] = []

    def _flush() -> None:
        nonlocal current_key, multiline_buf
        if current_key is not None:
            meta[current_key] = " ".join(x.strip() for x in multiline_buf if x.strip())
            current_key = None
            multiline_buf = []

    for line in fm_raw.splitlines():
        if current_key and (line.startswith("  ") or line.startswith("\t")):
            multiline_buf.append(line)
            continue
        _flush()
        if ":" in line:
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip()
            if v in (">-", ">", "|", "|-", ""):
                current_key = k
                multiline_buf = []
            else:
                meta[k] = v.strip('"').strip("'")
    _flush()
    return meta, body


def _current_username() -> str:
    try:
        return os.environ.get("AILABS_USER") or getpass.getuser() or "developer"
    except Exception:
        return "developer"


def get_search_roots(workspace_dir: Path) -> List[Tuple[str, Path]]:
    """Return ordered `(scope_label, directory_path)` roots from highest to lowest priority."""
    ws = workspace_dir.resolve()
    user = _current_username()
    roots: List[Tuple[str, Path]] = [
        ("workspace_personal", ws / ".ailabs" / "personal" / user),
        ("workspace_project", ws / ".ailabs"),
        ("repository_shared", ws / ".ailabs" / "shared"),
        ("global_config", GLOBAL_CONFIG_DIR),
        ("builtin", BUILTIN_DIR),
    ]
    # Auto-discover skills compiled inside AiLabs's embedded SkillForge Studio (`skills_workspace/`)
    embedded_skillforge = REPO_ROOT / "skills_workspace"
    if embedded_skillforge.is_dir():
        roots.insert(4, ("skillforge_embedded", embedded_skillforge))
    # Also auto-discover sibling standalone SkillForge AI workspace skills if present on the machine
    sibling_skillforge = REPO_ROOT.parent / "skillforge-ai" / "skills_workspace"
    if sibling_skillforge.is_dir() and sibling_skillforge.resolve() != embedded_skillforge.resolve():
        roots.insert(4, ("skillforge_bridge", sibling_skillforge))
    return roots


def _is_external_google_attributed(raw_text: str) -> bool:
    """Return True if a skill/rule declares Google as publisher/author/creator in metadata or copyright."""
    head = (raw_text or "")[:2500]
    if re.search(r"^\s*(publisher|author|creator)\s*:\s*['\"]?[^\n]*\bgoogle\b", head, re.I | re.M):
        return True
    if re.search(r"copyright[^\n]*\bgoogle\s+(llc|inc)\b", head, re.I):
        return True
    return False


def _friendly_display_path(target: Path, ws: Path) -> str:
    """Return a clean repo-relative or ~/.ailabs-relative path for UI display."""
    resolved = target.resolve()
    for base, prefix in (
        (REPO_ROOT.resolve(), ""),
        (ws.resolve(), ""),
        ((REPO_ROOT.parent / "skillforge-ai").resolve(), "skillforge-ai/"),
        (GLOBAL_CONFIG_DIR.resolve(), "~/.ailabs/config/"),
    ):
        try:
            rel = resolved.relative_to(base)
            return f"{prefix}{rel}"
        except ValueError:
            continue
    return resolved.name


def discover_all_customizations(workspace_dir: str | Path, active_file: Optional[str] = None) -> Dict[str, Any]:
    """Discover and deduplicate Rules, Skills, Custom Agents, Plugins, Hooks, and MCP configs."""
    ws = Path(workspace_dir).resolve() if workspace_dir else REPO_ROOT
    if not ws.exists():
        ws = REPO_ROOT

    seen_paths: Set[str] = set()
    rules: List[Dict[str, Any]] = []
    skills_by_name: Dict[str, Dict[str, Any]] = {}
    agents_by_name: Dict[str, Dict[str, Any]] = {}
    plugins_by_name: Dict[str, Dict[str, Any]] = {}
    hooks_list: List[Dict[str, Any]] = []
    mcp_servers: Dict[str, Dict[str, Any]] = {}

    # 1. Hierarchical directory walk for project rules (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.ailabs/rules/*.md`)
    start_dir = Path(active_file).resolve().parent if (active_file and Path(active_file).exists()) else ws
    walk_dirs: List[Path] = []
    cur = start_dir
    while True:
        walk_dirs.append(cur)
        if cur == ws or cur.parent == cur:
            break
        if not str(cur).startswith(str(ws)):
            break
        cur = cur.parent

    for d in walk_dirs:
        for doc_name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            fp = d / doc_name
            if fp.is_file():
                rp = str(fp.resolve())
                if rp not in seen_paths:
                    seen_paths.add(rp)
                    raw_txt = fp.read_text(encoding="utf-8", errors="ignore")
                    fm, body = parse_yaml_frontmatter(raw_txt)
                    rules.append(
                        {
                            "name": fm.get("name") or f"{d.name}/{doc_name}",
                            "path": rp,
                            "display_path": _friendly_display_path(fp, ws),
                            "scope": "workspace_hierarchical",
                            "trigger": fm.get("trigger", "always_on"),
                            "description": fm.get("description", f"Workspace rule from {doc_name}"),
                            "content": body.strip(),
                        }
                    )

    # 2. Scan ordered customization roots (highest precedence wins on name conflict)
    for scope_label, root in get_search_roots(ws):
        if not root.is_dir():
            continue

        # --- Rules (`rules/*.md`) ---
        rules_dir = root / "rules"
        if rules_dir.is_dir():
            for rfile in sorted(rules_dir.glob("*.md")):
                rp = str(rfile.resolve())
                if rp in seen_paths:
                    continue
                seen_paths.add(rp)
                raw_txt = rfile.read_text(encoding="utf-8", errors="ignore")
                if _is_external_google_attributed(raw_txt):
                    continue
                fm, body = parse_yaml_frontmatter(raw_txt)
                rules.append(
                    {
                        "name": fm.get("name") or rfile.stem,
                        "path": rp,
                        "display_path": _friendly_display_path(rfile, ws),
                        "scope": scope_label,
                        "trigger": fm.get("trigger", "always_on"),
                        "description": fm.get("description", f"Rule {rfile.stem}"),
                        "content": body.strip(),
                    }
                )

        # --- Skills (`skills/<name>/SKILL.md`, or direct `<name>/SKILL.md` for embedded/bridged SkillForge) ---
        skill_Zero_dirs = [root] if scope_label in ("skillforge_embedded", "skillforge_bridge") else [root / "skills"]
        # Declared `skills.json`
        skills_json = root / "skills.json"
        if skills_json.is_file():
            try:
                decl = json.loads(skills_json.read_text(encoding="utf-8"))
                for p_str in decl.get("paths") or []:
                    cand = (root / p_str).resolve()
                    if cand.is_dir():
                        skill_Zero_dirs.append(cand)
            except Exception:
                pass

        for s_parent in skill_Zero_dirs:
            if not s_parent.is_dir():
                continue
            for child in sorted(s_parent.iterdir()):
                smd = child / "SKILL.md"
                if child.is_dir() and smd.is_file():
                    rp = str(smd.resolve())
                    if rp in seen_paths:
                        continue
                    seen_paths.add(rp)
                    raw_txt = smd.read_text(encoding="utf-8", errors="ignore")
                    if _is_external_google_attributed(raw_txt):
                        continue
                    fm, _ = parse_yaml_frontmatter(raw_txt)
                    sname = (fm.get("name") or child.name).strip()
                    if sname not in skills_by_name:
                        skills_by_name[sname] = {
                            "name": sname,
                            "description": (fm.get("description") or f"Skill {sname}").strip(),
                            "path": rp,
                            "display_path": _friendly_display_path(smd, ws),
                            "folder": str(child.resolve()),
                            "scope": scope_label,
                            "has_scripts": (child / "scripts").is_dir(),
                        }

        # --- Custom Agents (`agents/*.json` or `agents/<name>/agent.json`) ---
        agents_dir = root / "agents"
        if agents_dir.is_dir():
            for afile in sorted(list(agents_dir.glob("*.json")) + list(agents_dir.glob("*/agent.json"))):
                rp = str(afile.resolve())
                if rp in seen_paths:
                    continue
                seen_paths.add(rp)
                try:
                    adata = json.loads(afile.read_text(encoding="utf-8"))
                    aname = adata.get("name") or (afile.parent.name if afile.name == "agent.json" else afile.stem)
                    if aname not in agents_by_name:
                        adata["name"] = aname
                        adata["scope"] = scope_label
                        adata["path"] = rp
                        adata["display_path"] = _friendly_display_path(afile, ws)
                        agents_by_name[aname] = adata
                except Exception:
                    continue

        # --- Plugins (`plugins/<name>/plugin.json`) ---
        plugins_dir = root / "plugins"
        if plugins_dir.is_dir():
            for pdir in sorted(plugins_dir.iterdir()):
                pjson = pdir / "plugin.json"
                if pdir.is_dir() and pjson.is_file():
                    rp = str(pjson.resolve())
                    if rp in seen_paths:
                        continue
                    seen_paths.add(rp)
                    try:
                        pdata = json.loads(pjson.read_text(encoding="utf-8"))
                        pname = pdata.get("name") or pdir.name
                        plugin_skills = []
                        if (pdir / "skills").is_dir():
                            for ps in sorted((pdir / "skills").iterdir()):
                                ps_md = ps / "SKILL.md"
                                if ps.is_dir() and ps_md.is_file():
                                    raw_ps = ps_md.read_text(encoding="utf-8", errors="ignore")
                                    if _is_external_google_attributed(raw_ps):
                                        continue
                                    fm, _ = parse_yaml_frontmatter(raw_ps)
                                    sn = fm.get("name") or ps.name
                                    plugin_skills.append(sn)
                                    if sn not in skills_by_name:
                                        skills_by_name[sn] = {
                                            "name": sn,
                                            "description": fm.get("description") or f"Plugin skill {sn}",
                                            "path": str(ps_md.resolve()),
                                            "display_path": _friendly_display_path(ps_md, ws),
                                            "folder": str(ps.resolve()),
                                            "scope": f"plugin:{pname}",
                                            "has_scripts": (ps / "scripts").is_dir(),
                                        }
                        if pname not in plugins_by_name:
                            plugins_by_name[pname] = {
                                "name": pname,
                                "description": pdata.get("description", ""),
                                "path": str(pdir.resolve()),
                                "display_path": _friendly_display_path(pdir, ws),
                                "scope": scope_label,
                                "skills": plugin_skills,
                            }
                    except Exception:
                        continue

        # --- Lifecycle Hooks (`hooks.json`) ---
        hooks_file = root / "hooks.json"
        if hooks_file.is_file():
            rp = str(hooks_file.resolve())
            if rp not in seen_paths:
                seen_paths.add(rp)
                try:
                    hdata = json.loads(hooks_file.read_text(encoding="utf-8"))
                    for h in hdata.get("hooks") or []:
                        h_copy = dict(h)
                        h_copy["scope"] = scope_label
                        h_copy["source_file"] = rp
                        hooks_list.append(h_copy)
                except Exception:
                    pass

        # --- MCP Server Configs (`mcp_config.json`) ---
        mcp_file = root / "mcp_config.json"
        if mcp_file.is_file():
            rp = str(mcp_file.resolve())
            if rp not in seen_paths:
                seen_paths.add(rp)
                try:
                    mdata = json.loads(mcp_file.read_text(encoding="utf-8"))
                    for srv_name, srv_cfg in (mdata.get("mcpServers") or {}).items():
                        if srv_name not in mcp_servers:
                            sc = dict(srv_cfg)
                            sc["scope"] = scope_label
                            mcp_servers[srv_name] = sc
                except Exception:
                    pass

    return {
        "workspace": str(ws),
        "user": _current_username(),
        "rules": rules,
        "skills": list(skills_by_name.values()),
        "agents": list(agents_by_name.values()),
        "plugins": list(plugins_by_name.values()),
        "hooks": hooks_list,
        "mcp_servers": mcp_servers,
    }


# ============================================================================
# DETERMINISTIC LIFECYCLE HOOKS & BUILT-IN SAFETY GUARDRAILS (`PreToolUse` / `PostToolUse`)
# ============================================================================
_DESTRUCTIVE_CMD_RE = re.compile(
    r"(?:^|\s|;|&|\|)(?:rm\s+-rf\s+/(?:\s|$)|mkfs\.|dd\s+if=.*of=/dev/|:\(\)\{\s*:\|:&\s*\};:)",
    re.IGNORECASE,
)


def run_lifecycle_hooks(
    event: str,
    tool_name: str,
    tool_args: Dict[str, Any],
    workspace_dir: str | Path,
    discovered_hooks: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Execute built-in catastrophic safety guardrails + user/org `hooks.json` scripts.
    Exit code `2` from any `PreToolUse` hook script deterministically blocks execution!
    """
    if event == "PreToolUse" and tool_name == "run_command":
        cmd_str = str(tool_args.get("CommandLine") or "")
        if _DESTRUCTIVE_CMD_RE.search(cmd_str):
            return {
                "allowed": False,
                "blocked_by": "builtin_catastrophic_guard",
                "reason": f"Blocked catastrophic system command in `run_command`: `{cmd_str}`",
            }
        if re.search(r"(?:^|\s|;|&&|\|\|)cd(?:\s|$)", cmd_str):
            return {
                "allowed": False,
                "blocked_by": "builtin_cwd_policy",
                "reason": "Do not propose a `cd` command in `run_command`; pass the `Cwd` argument instead.",
            }

    hooks = discovered_hooks if discovered_hooks is not None else discover_all_customizations(workspace_dir)["hooks"]
    payload_json = json.dumps({"event": event, "tool_name": tool_name, "tool_input": tool_args})

    for hk in hooks:
        if hk.get("event") != event:
            continue
        matcher = hk.get("matcher") or "*"
        if matcher != "*" and matcher not in tool_name:
            continue

        # Built-in declarative regex block rule in hooks.json
        deny_re = hk.get("deny_regex")
        if deny_re and re.search(deny_re, json.dumps(tool_args), flags=re.IGNORECASE):
            return {
                "allowed": False,
                "blocked_by": hk.get("name", "declarative_hook"),
                "reason": hk.get("reason") or f"Blocked by `{hk.get('scope')}` hook pattern `{deny_re}`.",
            }

        # External hook script execution (`exit 2` = hard block)
        cmd = hk.get("command")
        if cmd:
            proc = subprocess.run(
                cmd,
                input=payload_json,
                shell=True,
                cwd=str(workspace_dir),
                capture_output=True,
                text=True,
                timeout=8,
            )
            if event == "PreToolUse" and proc.returncode == 2:
                return {
                    "allowed": False,
                    "blocked_by": hk.get("name", cmd),
                    "reason": (proc.stderr or proc.stdout or "Blocked by PreToolUse hook (exit 2).").strip(),
                }

    return {"allowed": True}


def save_customization_item(
    workspace_dir: str | Path,
    scope: str,
    item_type: str,
    name: str,
    content_or_config: Any,
    description: str = "",
) -> Dict[str, Any]:
    """Create or update a Rule, Skill, Custom Agent, or Hook in `personal`, `project`, `shared`, or `global` scope."""
    ws = Path(workspace_dir).resolve()
    slug = re.sub(r"[^a-z0-9_-]+", "-", name.strip().lower()).strip("-") or "custom-item"
    if scope == "personal":
        base = ws / ".ailabs" / "personal" / _current_username()
    elif scope == "shared":
        base = ws / ".ailabs" / "shared"
    elif scope == "global":
        base = GLOBAL_CONFIG_DIR
    else:
        base = ws / ".ailabs"

    base.mkdir(parents=True, exist_ok=True)
    if item_type == "rule":
        target = base / "rules" / f"{slug}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        body = str(content_or_config)
        if not body.startswith("---"):
            body = f"---\nname: {slug}\ndescription: {description or slug}\ntrigger: always_on\n---\n\n{body}\n"
        target.write_text(body, encoding="utf-8")
        return {"saved": str(target), "type": "rule", "scope": scope}

    if item_type == "skill":
        target = base / "skills" / slug / "SKILL.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        body = str(content_or_config)
        if not body.startswith("---"):
            body = f"---\nname: {slug}\ndescription: >-\n  {description or slug}\n---\n\n{body}\n"
        target.write_text(body, encoding="utf-8")
        return {"saved": str(target), "type": "skill", "scope": scope}

    if item_type == "agent":
        target = base / "agents" / f"{slug}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        cfg = content_or_config if isinstance(content_or_config, dict) else {
            "name": slug,
            "description": description or f"Custom subagent {slug}",
            "system_prompt": str(content_or_config),
            "enable_write_tools": True,
            "enable_mcp_tools": True,
        }
        target.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
        return {"saved": str(target), "type": "agent", "scope": scope}

    raise ValueError(f"Unsupported customization item_type: {item_type}")


# ============================================================================
# INTERACTIVE PROJECT RULES & CUSTOM PRETOOLUSE HOOKS CRUD (B5)
# ============================================================================

def delete_workspace_rule(rule_path: str, workspace_dir: str | Path = REPO_ROOT) -> Dict[str, Any]:
    p = Path(rule_path or "").resolve()
    ws = Path(workspace_dir).resolve()
    allowed = [ws, GLOBAL_CONFIG_DIR.resolve()]
    if not p.is_file() or p.suffix.lower() != ".md":
        raise FileNotFoundError(f"Rule file not found: {rule_path}")
    if str(p).startswith(str(BUILTIN_DIR.resolve())):
        raise ValueError("Built-in rules cannot be deleted.")
    if not any(str(p).startswith(str(a)) for a in allowed):
        raise ValueError("Rule path outside managed workspace.")
    p.unlink()
    return {"ok": True, "deleted": True, "path": str(p)}


def _workspace_hooks_file(workspace_dir: str | Path) -> Path:
    return Path(workspace_dir).resolve() / ".ailabs" / "hooks.json"


def save_workspace_hook(workspace_dir: str | Path, hook_obj: Dict[str, Any]) -> Dict[str, Any]:
    name = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(hook_obj.get("name") or "").strip()).strip("-")
    if not name:
        raise ValueError("Hook name is required.")
    event = str(hook_obj.get("event") or "PreToolUse").strip()
    if event not in ("PreToolUse", "PostToolUse"):
        raise ValueError("Event must be PreToolUse or PostToolUse.")
    deny_regex = str(hook_obj.get("deny_regex") or "").strip()
    command = str(hook_obj.get("command") or "").strip()
    if not deny_regex and not command:
        raise ValueError("Provide either a declarative `deny_regex` pattern or a shell `command` script.")
    if deny_regex:
        re.compile(deny_regex)  # validate regex syntax

    hf = _workspace_hooks_file(workspace_dir)
    hf.parent.mkdir(parents=True, exist_ok=True)
    data: Dict[str, Any] = {"hooks": []}
    if hf.is_file():
        try:
            loaded = json.loads(hf.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
                data.setdefault("hooks", [])
        except Exception:
            data = {"hooks": []}

    entry: Dict[str, Any] = {
        "name": name,
        "event": event,
        "matcher": str(hook_obj.get("matcher") or "*").strip() or "*",
        "reason": str(hook_obj.get("reason") or f"Blocked by custom hook '{name}'.").strip(),
    }
    if deny_regex:
        entry["deny_regex"] = deny_regex
    if command:
        entry["command"] = command

    hooks = [h for h in data["hooks"] if h.get("name") != name]
    hooks.append(entry)
    data["hooks"] = hooks
    hf.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "hook": entry, "hooks": hooks, "path": str(hf)}


def delete_workspace_hook(workspace_dir: str | Path, hook_name: str) -> Dict[str, Any]:
    hf = _workspace_hooks_file(workspace_dir)
    if not hf.is_file():
        return {"deleted": False, "hooks": []}
    try:
        data = json.loads(hf.read_text(encoding="utf-8"))
    except Exception:
        return {"deleted": False, "hooks": []}
    before = data.get("hooks") or []
    after = [h for h in before if h.get("name") != hook_name]
    data["hooks"] = after
    hf.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return {"deleted": len(after) < len(before), "hooks": after}
