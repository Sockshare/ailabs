"""Native SkillForge AI Studio Mount for AiLabs (Single-Port 2-in-1 Integration).

Mounts the full SkillForge AI 1:1 skill-creator Workbench, Headless CLI AST Decoupler,
Paired Subprocess Eval Runner, 60/40 Trigger Optimizer, Multi-Skill Sequential Orchestrator,
and Multi-Skill MCP Hub directly inside AiLabs (:8120) so cloning `ailabs` gives users
both applications in a single zero-dependency server.
"""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path
from typing import Any, Dict

from skillforge.compiler import (
    build_zip_bundle,
    compile_skill,
    evaluate_skill_deterministically,
    parse_blueprint_or_preset,
)
from skillforge.enterprise_kit import (
    build_starter_kit_zip,
    evaluate_pre_tool_use_hook,
    generate_starter_kit_artifacts,
    get_enterprise_kit_overview,
    optimize_trigger_description,
    run_skill_creator_eval_suite,
    simulate_progressive_skill_router,
)
from skillforge.llm_bridge import (
    DEFAULT_TRANSFORMATION_DOC,
    delete_llm_profile,
    execute_skill_with_llm_test,
    get_ollama_status,
    list_llm_profiles,
    translate_webapp_with_llm,
    upsert_llm_profile,
)
from skillforge.orchestrator_builder import (
    build_orchestrator_suite_zip,
    compile_custom_orchestrator,
    execute_orchestrator_pipeline,
    list_orchestrator_pipelines,
    provision_compliance_reference_suite,
)
from skillforge.presets import list_presets
from skillforge.skill_creator_studio import (
    build_standalone_headless_skill,
    interview_skill_intent,
    package_standalone_skill_archive,
    run_real_skill_creator_evals,
    submit_human_feedback_and_iterate,
    update_skill_frontmatter_description,
)
from skillforge.workspace import (
    browse_pc_directory,
    delete_workspace_skill,
    get_mcp_client_configs,
    list_workspace_skills,
    save_skill_to_workspace,
    scan_pc_application_folder,
)
from skillforge_mcp_server import process_mcp_jsonrpc

ROOT_DIR = Path(__file__).resolve().parent.parent


def _send_zip(handler: Any, zbytes: bytes, filename: str) -> None:
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", "application/zip")
    handler.send_header("Content-Disposition", f'attachment; filename="{filename}"')
    handler.send_header("Content-Length", str(len(zbytes)))
    handler.send_header("Access-Control-Allow-Origin", "*")
    handler.end_headers()
    handler.wfile.write(zbytes)


def handle_skillforge_get(handler: Any, route: str, qs: Dict[str, Any]) -> bool:
    """Handle embedded SkillForge GET routes. Returns True if handled."""
    if route in ("/skillforge-studio", "/skillforge-studio/"):
        target = ROOT_DIR / "static" / "skillforge" / "index.html"
        if not target.is_file():
            handler._send_json({"error": "Embedded SkillForge UI not found"}, status=HTTPStatus.NOT_FOUND)
            return True
        raw = target.read_bytes()
        handler.send_response(HTTPStatus.OK)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(raw)))
        handler.end_headers()
        handler.wfile.write(raw)
        return True

    if route == "/api/ollama/models":
        custom_url = qs.get("url", [None])[0]
        handler._send_json(get_ollama_status(custom_url))
        return True

    if route == "/api/orchestrator/pipelines":
        handler._send_json(
            {
                "pipelines": list_orchestrator_pipelines(),
                "workspace_skills": list_workspace_skills(),
            }
        )
        return True

    if route == "/api/fs/browse":
        raw_path = qs.get("path", [None])[0]
        handler._send_json(browse_pc_directory(raw_path))
        return True

    if route == "/api/llm/status":
        custom_url = qs.get("ollama_url", [None])[0]
        ollama = get_ollama_status(custom_url)
        handler._send_json(
            {
                "ollama": ollama,
                "profiles": list_llm_profiles(),
                "default_transformation_doc": DEFAULT_TRANSFORMATION_DOC,
            }
        )
        return True

    if route == "/api/llm/profiles":
        handler._send_json({"profiles": list_llm_profiles()})
        return True

    if route == "/api/workspace/skills":
        skills = list_workspace_skills()
        total_tools = sum(len(s.get("tools", [])) for s in skills)
        handler._send_json(
            {
                "skills": skills,
                "skills_count": len(skills),
                "total_tools_count": total_tools,
                "orchestrators": list_orchestrator_pipelines(),
            }
        )
        return True

    if route == "/api/mcp/configs":
        port = handler.server.server_port if hasattr(handler.server, "server_port") else 8120
        handler._send_json(get_mcp_client_configs(port))
        return True

    if route == "/api/presets":
        handler._send_json({"presets": list_presets()})
        return True

    if route == "/api/kit/overview":
        handler._send_json(get_enterprise_kit_overview())
        return True

    return False


def handle_skillforge_post(handler: Any, route: str, body: Dict[str, Any]) -> bool:
    """Handle embedded SkillForge POST routes. Returns True if handled."""
    if route == "/api/fs/load-sample-app":
        try:
            sample_dir = ROOT_DIR / "examples" / "taskpulse-webapp"
            sibling_dir = ROOT_DIR.parent / "skill-test-webapp"
            chosen_dir = sample_dir if sample_dir.exists() else sibling_dir
            scan_result = scan_pc_application_folder(str(chosen_dir))
            scan_result["app_name"] = "TaskPulse"
            scan_result["skill_slug"] = "taskpulse-webapp-skill"
            scan_result["default_target_url"] = "http://127.0.0.1:8110"
            handler._send_json(scan_result)
        except Exception as exc:  # noqa: BLE001
            handler._send_json({"error": f"Failed to load sample application: {exc}"}, status=HTTPStatus.BAD_REQUEST)
        return True

    if route == "/api/fs/load-billing-ops-app":
        try:
            ops_dir = ROOT_DIR / "examples" / "billing-ops-webapp"
            scan_result = scan_pc_application_folder(str(ops_dir))
            scan_result["app_name"] = "BillingOps Diagnostics"
            scan_result["skill_slug"] = "billing-ops-webapp-skill"
            scan_result["default_target_url"] = "http://127.0.0.1:8115"
            handler._send_json(scan_result)
        except Exception as exc:  # noqa: BLE001
            handler._send_json({"error": f"Failed to load BillingOps application: {exc}"}, status=HTTPStatus.BAD_REQUEST)
        return True

    if route == "/api/fs/scan-app":
        try:
            app_path = body.get("path") or ""
            handler._send_json(scan_pc_application_folder(app_path))
        except Exception as exc:  # noqa: BLE001
            handler._send_json({"error": f"Failed to scan PC application: {exc}"}, status=HTTPStatus.BAD_REQUEST)
        return True

    if route == "/api/llm/profiles":
        prof = upsert_llm_profile(body)
        handler._send_json({"profile": prof, "profiles": list_llm_profiles()})
        return True

    if route == "/api/llm/translate":
        try:
            webapp_source = body.get("webapp_source") or body.get("blueprint") or ""
            transformation_doc = body.get("transformation_doc") or DEFAULT_TRANSFORMATION_DOC
            llm_config = body.get("llm_config") or {"provider": "ollama", "model": "llama3.2:3b"}
            app_hint = body.get("name") or "custom-webapp-skill"
            llm_res = translate_webapp_with_llm(webapp_source, transformation_doc, llm_config, app_hint_name=app_hint)
            spec_override = llm_res.get("spec_override") or {}
            merged_payload = dict(body)
            merged_payload["custom_override"] = True
            for k in ("name", "title", "category", "description", "guardrails", "rules", "tools", "sample_input"):
                if spec_override.get(k):
                    merged_payload[k] = spec_override[k]
            compiled = compile_skill(merged_payload)
            if body.get("install_to_workspace", True):
                save_skill_to_workspace(compiled)
            compiled["llm_translation"] = {
                "provider": llm_res["provider"],
                "model": llm_res["model"],
                "endpoint": llm_res["endpoint"],
                "used_transformation_doc": True,
            }
            handler._send_json(compiled)
        except Exception as exc:  # noqa: BLE001
            handler._send_json({"error": f"LLM translation failed: {exc}"}, status=HTTPStatus.BAD_GATEWAY)
        return True

    if route == "/api/compile":
        compiled = compile_skill(body)
        if body.get("install_to_workspace", True):
            save_skill_to_workspace(compiled)
        handler._send_json(compiled)
        return True

    if route == "/api/skill-creator/interview":
        res = interview_skill_intent(
            goal=body.get("goal") or "",
            app_source=body.get("app_source") or "",
            trigger_hints=body.get("trigger_hints") or "",
            output_format=body.get("output_format") or "Executive HTML, Markdown, CSV, Canonical JSON & SHA-256 Manifest",
            llm_config=body.get("llm_config"),
        )
        handler._send_json(res)
        return True

    if route == "/api/skill-creator/build-standalone":
        try:
            built = build_standalone_headless_skill(body)
            handler._send_json(
                {
                    "manifest": built["manifest"],
                    "artifacts": built["artifacts"],
                    "workspace_skills": list_workspace_skills(),
                }
            )
        except Exception as exc:  # noqa: BLE001
            handler._send_json({"error": f"Standalone skill build failed: {exc}"}, status=HTTPStatus.BAD_REQUEST)
        return True

    if route == "/api/skill-creator/run-evals":
        try:
            ev = run_real_skill_creator_evals(
                skill_slug=body.get("skill_slug") or "standalone-ops-auditor",
                llm_config=body.get("llm_config"),
            )
            handler._send_json(ev)
        except Exception as exc:  # noqa: BLE001
            handler._send_json({"error": f"Skill-Creator eval failed: {exc}"}, status=HTTPStatus.BAD_REQUEST)
        return True

    if route == "/api/skill-creator/submit-feedback":
        try:
            res = submit_human_feedback_and_iterate(
                skill_slug=body.get("skill_slug") or "standalone-ops-auditor",
                iteration=int(body.get("iteration", 1)),
                reviews=body.get("reviews") or [],
                llm_config=body.get("llm_config"),
            )
            handler._send_json(res)
        except Exception as exc:  # noqa: BLE001
            handler._send_json({"error": f"Feedback iteration failed: {exc}"}, status=HTTPStatus.BAD_REQUEST)
        return True

    if route == "/api/skill-creator/optimize-description":
        opt = optimize_trigger_description(
            body.get("initial_description") or "",
            llm_config=body.get("llm_config"),
        )
        if body.get("apply_to_skill_md") and body.get("skill_slug"):
            try:
                opt["applied_to_skill_md"] = update_skill_frontmatter_description(body["skill_slug"], opt["best_description"])
            except Exception as exc:  # noqa: BLE001
                opt["apply_warning"] = str(exc)
        handler._send_json(opt)
        return True

    if route == "/api/skill-creator/package.skill":
        slug = body.get("skill_slug") or "standalone-ops-auditor"
        _send_zip(handler, package_standalone_skill_archive(slug), f"{slug}.skill.zip")
        return True

    if route == "/api/orchestrator/provision-reference-suite":
        res = provision_compliance_reference_suite(llm_config=body.get("llm_config"))
        res["pipelines"] = list_orchestrator_pipelines()
        res["workspace_skills"] = list_workspace_skills()
        handler._send_json(res)
        return True

    if route == "/api/orchestrator/compile":
        try:
            orch = compile_custom_orchestrator(
                pipeline_name=body.get("pipeline_name") or "custom-master-orchestrator",
                stage_skill_slugs=body.get("stage_skill_slugs") or [],
                description=body.get("description") or "",
                llm_config=body.get("llm_config"),
            )
            handler._send_json(
                {
                    "orchestrator": orch["manifest"],
                    "artifacts": orch["artifacts"],
                    "pipelines": list_orchestrator_pipelines(),
                }
            )
        except Exception as exc:  # noqa: BLE001
            handler._send_json({"error": f"Orchestrator compile failed: {exc}"}, status=HTTPStatus.BAD_REQUEST)
        return True

    if route == "/api/orchestrator/run":
        try:
            run_res = execute_orchestrator_pipeline(
                pipeline_slug=body.get("pipeline_slug") or "compliance-master-orchestrator",
                target_app=body.get("target_app") or "PaymentsCore",
                component_ids=body.get("component_ids") or "10401,10402",
                run_mode=body.get("run_mode") or "full_workflow",
                stage_selector=body.get("stage_selector") or "",
            )
            handler._send_json(run_res)
        except Exception as exc:  # noqa: BLE001
            handler._send_json({"error": f"Orchestrator run failed: {exc}"}, status=HTTPStatus.BAD_REQUEST)
        return True

    if route == "/api/orchestrator/bundle.zip":
        slug = body.get("pipeline_slug") or "compliance-master-orchestrator"
        _send_zip(handler, build_orchestrator_suite_zip(slug), f"{slug}-full-suite.zip")
        return True

    if route == "/api/workspace/skills":
        compiled = compile_skill(body)
        manifest = save_skill_to_workspace(compiled)
        handler._send_json({"installed": manifest, "skills": list_workspace_skills()})
        return True

    if route == "/api/workspace/delete":
        removed = delete_workspace_skill(body.get("id") or body.get("name") or "")
        handler._send_json({"deleted": removed, "skills": list_workspace_skills(), "orchestrators": list_orchestrator_pipelines()})
        return True

    if route == "/api/mcp/rpc":
        rpc_req = body.get("rpc") if isinstance(body.get("rpc"), dict) else body
        skill_ctx = body.get("skill_context") if isinstance(body.get("skill_context"), dict) else None
        handler._send_json(process_mcp_jsonrpc(rpc_req, skill_context=skill_ctx))
        return True

    if route == "/api/skill/test-with-llm":
        try:
            result = execute_skill_with_llm_test(
                skill_slug=body.get("skill_slug") or "",
                user_prompt=body.get("prompt") or "Check the status and list tasks",
                llm_config=body.get("llm_config") or {"provider": "ollama", "model": "llama3.2:3b"},
                target_app_url=body.get("target_app_url") or "http://127.0.0.1:8110",
            )
            handler._send_json(result)
        except Exception as exc:  # noqa: BLE001
            handler._send_json({"error": f"Skill test execution failed: {exc}"}, status=HTTPStatus.BAD_GATEWAY)
        return True

    if route == "/api/verify-determinism":
        spec = parse_blueprint_or_preset(body)
        input_payload = body.get("sample_input") or body.get("payload") or spec["sample_input"]
        runs = [evaluate_skill_deterministically(spec, input_payload) for _ in range(3)]
        hashes = [r["determinism_sha256"] for r in runs]
        compiled = compile_skill(body)
        handler._send_json(
            {
                "skill_id": spec["id"],
                "title": spec["title"],
                "deterministic": len(set(hashes)) == 1,
                "run_1_sha256": hashes[0],
                "run_2_sha256": hashes[1],
                "run_3_sha256": hashes[2],
                "evaluation": runs[0],
                "gates": compiled["gates"],
                "all_gates_passed": compiled["all_gates_passed"],
            }
        )
        return True

    if route == "/api/bundle.zip":
        compiled = compile_skill(body)
        slug = compiled["spec"]["name"]
        _send_zip(handler, build_zip_bundle(compiled), f"{slug}-skill-bundle.zip")
        return True

    if route == "/api/kit/router":
        handler._send_json(
            simulate_progressive_skill_router(
                user_query=body.get("query") or "",
                top_k=int(body.get("top_k", 3)),
                context_window_limit=int(body.get("context_window_limit", 200000)),
                use_subagent_isolation=bool(body.get("use_subagent_isolation", True)),
            )
        )
        return True

    if route == "/api/kit/guardrails/test":
        handler._send_json(
            evaluate_pre_tool_use_hook(
                tool_name=body.get("tool_name") or "Bash",
                tool_input=body.get("tool_input") or {},
                hitl_approved=bool(body.get("hitl_approved", False)),
            )
        )
        return True

    if route == "/api/kit/evals/run":
        bench = run_skill_creator_eval_suite(body.get("skill_name") or "billing-ops-diagnostics")
        opt = optimize_trigger_description(body.get("initial_description") or "")
        handler._send_json({"benchmark_suite": bench, "trigger_optimization": opt})
        return True

    if route == "/api/kit/generate":
        files = generate_starter_kit_artifacts(
            project_name=body.get("project_name") or "billing-ops-platform",
            stack_summary=body.get("stack_summary") or "",
        )
        handler._send_json({"files": files, "files_count": len(files)})
        return True

    if route == "/api/kit/starter-bundle.zip":
        proj = body.get("project_name") or "billing-ops-platform"
        stack = body.get("stack_summary") or ""
        _send_zip(handler, build_starter_kit_zip(proj, stack), "skillforge-agent-engineering-kit.zip")
        return True

    return False


def handle_skillforge_delete(handler: Any, route: str, qs: Dict[str, Any]) -> bool:
    """Handle embedded SkillForge DELETE routes. Returns True if handled."""
    if route == "/api/llm/profiles":
        pid = qs.get("id", [""])[0]
        removed = delete_llm_profile(pid)
        handler._send_json({"deleted": removed, "profiles": list_llm_profiles()})
        return True
    if route == "/api/workspace/skills":
        sid = qs.get("id", [""])[0]
        removed = delete_workspace_skill(sid)
        handler._send_json({"deleted": removed, "skills": list_workspace_skills()})
        return True
    return False
