#!/usr/bin/env python3
"""AiLabs Terminal CLI & Interactive Agentic REPL.

Examples:
  python3 cli.py "Summarize README.md and list skills" --provider ollama --model pro
  python3 cli.py --provider google --model gemini-2.5-pro "Audit server.py"
  python3 cli.py --list-customizations
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
os.environ["PATH"] = f"{ROOT_DIR / 'bin'}:{os.environ.get('PATH', '')}"

from ailabs.agent_loop import run_agent_turn  # noqa: E402
from ailabs.brain import ensure_conversation_brain  # noqa: E402
from ailabs.customizations import discover_all_customizations  # noqa: E402
from ailabs.providers import get_model_house_status  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="AiLabs Multi-Provider Agentic CLI")
    ap.add_argument("prompt", nargs="?", default="", help="Prompt or slash command to execute")
    ap.add_argument("--workspace", default=str(ROOT_DIR), help="Workspace directory")
    ap.add_argument("--provider", choices=["ollama", "google", "claude", "openai"], default="ollama")
    ap.add_argument("--model", default="pro", help="Tier (`pro`, `flash`, `flash_lite`) or explicit model ID")
    ap.add_argument("--conversation-id", default="", help="Existing conversation ID to continue")
    ap.add_argument("--list-customizations", action="store_true", help="Inspect discovered rules, skills, agents, plugins, hooks, and MCP servers")
    ap.add_argument("--status", action="store_true", help="Show 4-provider Model House status")
    ns = ap.parse_args()

    if ns.status:
        print(json.dumps(get_model_house_status(), indent=2))
        return 0

    if ns.list_customizations:
        print(json.dumps(discover_all_customizations(ns.workspace), indent=2))
        return 0

    meta = ensure_conversation_brain(
        conversation_id=ns.conversation_id or None,
        workspace=ns.workspace,
        provider=ns.provider,
        model=ns.model,
    )
    cid = meta["conversation_id"]

    if ns.prompt:
        res = run_agent_turn(
            conversation_id=cid,
            user_message=ns.prompt,
            provider=ns.provider,
            model=ns.model,
            workspace_override=ns.workspace,
        )
        print(res["assistant_reply"])
        return 0

    print(f"AiLabs Interactive Session ({cid}) — Provider: {ns.provider} ({ns.model}). Type 'exit' to quit.")
    while True:
        try:
            line = input("ailabs> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if line.lower() in ("exit", "quit"):
            break
        if not line:
            continue
        res = run_agent_turn(conversation_id=cid, user_message=line, provider=ns.provider, model=ns.model)
        print(f"\n{res['assistant_reply']}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
