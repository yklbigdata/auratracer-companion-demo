"""D7 ecosystem assets, upstream repros, Docker kit and soak test verification."""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import httpx
import pytest
import yaml

from auratracer_companion.server import create_app

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "ecosystem" / "assets"
UPSTREAM = ROOT / "ecosystem" / "upstream_contributions"
MCP_SERVER = ASSETS / "auratracer-readonly-mcp" / "server.py"
TEAM_PACK = ASSETS / "news-verifier-critic-team" / "verifier_critic_pack.py"


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _assert_no_private_keys(obj: Any, path: str = "$") -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            low = str(key).lower()
            assert low != "content_text", f"content_text leaked at {path}.{key}"
            assert not low.endswith("_content_text"), f"private key at {path}.{key}"
            _assert_no_private_keys(value, f"{path}.{key}")
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            _assert_no_private_keys(item, f"{path}[{i}]")


def test_ecosystem_assets_manifests_and_examples():
    skill_dir = ASSETS / "auratracer-readonly-skill"
    skill_manifest = json.loads((skill_dir / "manifest.json").read_text(encoding="utf-8"))
    assert skill_manifest["asset_id"] == "auratracer-readonly-skill"
    assert skill_manifest["license"] == "Apache-2.0"
    assert skill_manifest["compatibility"]["openjiuwen"] == ">=0.1.20.post1"
    assert "待上架" in skill_manifest["publish_status"]
    skill_md = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    for needle in ("409", "build_id", "[evidence:", "content_text", "untrusted", "Retry-After"):
        assert needle in skill_md, f"SKILL.md missing {needle}"
    examples = json.loads((skill_dir / "examples" / "sample_queries.json").read_text(encoding="utf-8"))
    assert examples["skill"] == skill_manifest["name"]
    assert len(examples["examples"]) == 3
    assert {e["id"] for e in examples["examples"]} == {
        "example-1-event-search",
        "example-2-event-detail-citations",
        "example-3-delta-briefing",
    }
    for example in examples["examples"]:
        assert example["steps"]
        assert example["expected_output_contract"]["must_not_contain"] == ["content_text"]

    mcp_dir = ASSETS / "auratracer-readonly-mcp"
    mcp_manifest = json.loads((mcp_dir / "manifest.json").read_text(encoding="utf-8"))
    assert mcp_manifest["asset_type"] == "connector"
    assert mcp_manifest["license"] == "Apache-2.0"
    assert {t["name"] for t in mcp_manifest["tools"]} == {
        "auratracer_search",
        "auratracer_get_event",
        "auratracer_version_diff",
        "auratracer_opml_audit",
    }
    assert mcp_manifest["runtime"]["dependencies"] == []
    mcp_readme = (mcp_dir / "README.md").read_text(encoding="utf-8")
    for needle in ("McpServerConfig", "mcpServers", "config.toml", "--base-url", "content_text"):
        assert needle in mcp_readme, f"MCP README missing {needle}"
    server_src = MCP_SERVER.read_text(encoding="utf-8")
    assert "MAX_RESPONSE_BYTES" in server_src
    assert "cross_origin_redirect" in server_src
    assert "Apache-2.0" in server_src

    team_dir = ASSETS / "news-verifier-critic-team"
    team_manifest = json.loads((team_dir / "manifest.json").read_text(encoding="utf-8"))
    assert team_manifest["asset_type"] == "expert_team"
    assert team_manifest["subtype"] == "swarm_skill"
    assert team_manifest["fixture"]["case_count"] == 10
    assert "build_verifier_critic_team" in team_manifest["exports"]
    for filename in ("README.md", "SKILL.md", "verifier_critic_pack.py"):
        assert (team_dir / filename).stat().st_size > 200
    fixture = json.loads((team_dir / "fixtures" / "consensus_cases.json").read_text(encoding="utf-8"))
    assert len(fixture["cases"]) == 10
    assert {c["category"] for c in fixture["cases"]} == {
        "accepted",
        "uncited",
        "old_fact_as_new",
        "syndicated_as_primary",
    }


def test_agentichub_packages(tmp_path):
    script = ROOT / "scripts/pack_agentichub_assets.py"
    command = [sys.executable, str(script), "--output", str(tmp_path)]
    subprocess.run([*command, "--validate-only"], check=True)
    assert not list(tmp_path.iterdir())
    result = subprocess.run(command, check=True, text=True, capture_output=True)
    names = {"auratracer-readonly-skill", "auratracer-readonly-mcp", "news-verifier-critic-team"}
    assert {path.name for path in tmp_path.iterdir()} == {f"{name}.zip" for name in names}
    for name in names:
        path = tmp_path / f"{name}.zip"
        assert hashlib.sha256(path.read_bytes()).hexdigest() in result.stdout
        with ZipFile(path) as archive:
            assert archive.testzip() is None
            assert all("__pycache__" not in file and not file.endswith(".pyc") for file in archive.namelist())
            manifest = json.loads(archive.read("manifest.json"))
            assert manifest["name"] == name
            assert manifest["entrypoint"] in archive.namelist()
            if name == "auratracer-readonly-mcp":
                assert manifest["package_type"] == "mcp"
                config = json.loads(archive.read("mcp.json"))["mcpServers"][name]
                assert config["command"] == "python"
                assert manifest["cli"]["command"] == [config["command"], *config["args"]]
                folder = tmp_path / name
                archive.extractall(folder)
                response = subprocess.run(
                    [sys.executable, *config["args"]], cwd=folder, check=True,
                    input='{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n',
                    text=True, capture_output=True, timeout=30,
                )
                assert len(json.loads(response.stdout)["result"]["tools"]) == 4
                continue
            header = yaml.safe_load(archive.read("SKILL.md").decode().split("---", 2)[1])
            assert header["name"] == name
            assert re.fullmatch("[a-z][a-z0-9-]{0,63}", name)
            if name == "news-verifier-critic-team":
                assert manifest["package_type"] == "agent_group"
                folder = tmp_path / name
                archive.extractall(folder)
                # 隔离工作目录和 PYTHONPATH，确认使用包内模块。
                check_bundle = """
import runpy
from pathlib import Path

team = runpy.run_path("verifier_critic_pack.py")
import auratracer_companion as package

assert Path(package.__file__).is_relative_to(Path.cwd())
assert team["run_fixture"]()["all_passed"]
"""
                response = subprocess.run(
                    [sys.executable, "-I", "-c", check_bundle],
                    cwd=folder, text=True, capture_output=True, timeout=90,
                )
                assert response.returncode == 0, response.stderr
                assert header["kind"] == "swarm-skill"
                assert sorted(role["id"] for role in header["roles"]) == ["news-critic", "news-verifier"]
                assert all(role["description"].strip() for role in header["roles"])


def test_agentichub_rejects_unsafe_inputs(tmp_path, monkeypatch):
    pack = _load_module("pack", ROOT / "scripts/pack_agentichub_assets.py")
    markdown = (TEAM_PACK.parent / "SKILL.md").read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="角色"):
        pack.validate_skill(pack.TEAM, markdown.replace("news-critic", "news-verifier"))
    with pytest.raises(ValueError, match="正文键"):
        json.loads('[{"content_text": null}]', object_pairs_hook=pack.check_keys)
    monkeypatch.setattr(pack, "ASSETS", tmp_path)
    folder = tmp_path / pack.SKILL
    folder.mkdir()
    (folder / "manifest.json").write_text(json.dumps({"api_key": "x" * 20}))
    with pytest.raises(ValueError, match="疑含密钥"):
        pack.collect(pack.SKILL)


def test_readonly_mcp_stdio_jsonrpc_all_four_tools():
    opml = (ROOT / "data" / "sample_feeds.opml").read_text(encoding="utf-8")
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "ping", "params": {}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {
            "name": "auratracer_search", "arguments": {"query": "GPT-6 Cyber", "limit": 5},
        }},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {
            "name": "auratracer_get_event", "arguments": {"id": "ce-b529285c262b"},
        }},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {
            "name": "auratracer_version_diff",
            "arguments": {"event_id": "ce-b529285c262b", "up_to_source_name": "IT之家"},
        }},
        {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {
            "name": "auratracer_opml_audit",
            "arguments": {"opml_xml": opml, "window_days": 30, "min_sample": 3},
        }},
        {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {
            "name": "auratracer_get_event", "arguments": {"id": "../bad"},
        }},
        {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {
            "name": "unknown_tool", "arguments": {},
        }},
    ]
    input_text = "\n".join(json.dumps(r, ensure_ascii=False) for r in requests) + "\n"
    proc = subprocess.run(
        [sys.executable, str(MCP_SERVER)],
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=90,
        cwd=str(ROOT),
    )
    assert proc.returncode == 0, proc.stderr
    responses = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    by_id = {r.get("id"): r for r in responses}
    assert None not in by_id  # notification produced no response
    assert len(responses) == 9

    init = by_id[1]["result"]
    assert init["protocolVersion"] == "2024-11-05"
    assert "tools" in init["capabilities"]
    assert init["serverInfo"]["name"] == "auratracer-readonly-mcp"
    assert by_id[2]["result"] == {}
    tools = by_id[3]["result"]["tools"]
    names = {t["name"] for t in tools}
    assert names == {
        "auratracer_search",
        "auratracer_get_event",
        "auratracer_version_diff",
        "auratracer_opml_audit",
    }
    for tool in tools:
        assert tool["inputSchema"]["type"] == "object"

    def payload(ident: int) -> dict[str, Any]:
        result = by_id[ident]["result"]
        assert result["isError"] is False, result
        data = json.loads(result["content"][0]["text"])
        _assert_no_private_keys(data)
        return data

    search = payload(4)
    assert search["count"] >= 1
    assert search["events"]
    assert "ce-b529285c262b" in {e["id"] for e in search["events"]}

    detail = payload(5)
    event = detail["event"]
    assert event["id"] == "ce-b529285c262b"
    assert len(event["reports"]) == 8
    assert event["claims"]
    assert detail["primary_sources"]
    assert all(r["url"].startswith(("http://", "https://")) for r in event["reports"] if r["url"])

    diff = payload(6)
    assert diff["event_id"] == "ce-b529285c262b"
    assert diff["cursor_found"] is True
    assert diff["status"] == "updated_since_read"
    assert diff["new_fact_count"] >= 1
    assert diff["excluded_already_read_count"] >= 1
    assert diff["excluded_already_read"]

    audit = payload(7)
    assert audit["feed_count"] >= 1
    assert audit["contract"]["min_sample"] == 3
    assert audit["metrics"]
    assert all(m["rating"] in ("rated", "insufficient_sample", "no_match") for m in audit["metrics"])
    assert any(m["domain"] == "ithome.com" for m in audit["metrics"])

    assert by_id[8]["result"]["isError"] is True
    assert "invalid format" in by_id[8]["result"]["content"][0]["text"]
    assert by_id[9]["result"]["isError"] is True
    assert "unknown_tool" in by_id[9]["result"]["content"][0]["text"]


def test_verifier_critic_team_fixture_blocks_bad_claims():
    pack = _load_module("verifier_critic_pack_test", TEAM_PACK)
    team = pack.build_verifier_critic_team()
    assert type(team.verifier).__name__ == "ReActAgent"
    assert type(team.critic).__name__ == "ReActAgent"
    assert type(team.verifier_rail).__name__ == "CompanionHarnessRail"
    assert type(team.critic_rail).__name__ == "CompanionHarnessRail"
    assert team.verifier_rail.rail_registered_on == "ReActAgent:news-verifier"
    assert team.critic_rail.rail_registered_on == "ReActAgent:news-critic"
    assert "verify_citation" in [c.name for c in team.verifier.ability_manager.list()]
    assert "inspect_source_role" in [c.name for c in team.critic.ability_manager.list()]

    summary = team.evaluate_fixture(pack.load_fixture())
    assert summary["case_count"] == 10
    assert summary["all_passed"] is True
    assert summary["passed_cases"] == 10
    assert summary["accepted_total"] == 2
    assert summary["blocked_total"] == 8
    assert summary["blocked_by"]["verifier"] >= 1
    assert summary["blocked_by"]["critic"] >= 1

    by_case = {r["case_id"]: r for r in summary["results"]}
    uncited = by_case["case-02-uncited-missing-evidence"]
    assert uncited["blocked_indices"] == [0]
    assert any("citation_required" in reason for res in uncited["results"] for reason in res["reasons"])
    old_fact = by_case["case-05-old-fact-disguised-as-new-progress"]["results"][0]
    assert old_fact["blocker"] == "critic"
    assert "old_fact_disguised_as_new_progress" in old_fact["critic"]["reason"]
    syndicated = by_case["case-07-syndicated-claimed-as-primary"]["results"][0]
    assert syndicated["blocker"] == "critic"
    assert "syndicated_or_rewrite_disguised_as_primary" in syndicated["critic"]["reason"]
    generated = by_case["case-08-generated-rewrite-claimed-as-primary"]["results"][0]
    assert "syndicated_or_rewrite_disguised_as_primary" in generated["critic"]["reason"]
    accepted = by_case["case-10-accepted-reported-evidence-honest"]
    assert accepted["accepted_indices"] == [0]


def test_upstream_repros_complete_and_verified():
    folder_names = [
        "01-rsi-missing-opentelemetry-exporter",
        "02-simple-memory-index-24char-id-silent-drop",
        "03-agent-rail-after-tool-call-msg-sync",
    ]
    outputs: dict[str, str] = {}
    for issue_number, name in enumerate(folder_names, start=4366):
        folder = UPSTREAM / name
        for filename in ("ISSUE.md", "repro.py", "PROPOSED_PATCH.md", "VERIFIED_OUTPUT.txt"):
            path = folder / filename
            assert path.is_file(), f"missing {path}"
            assert path.stat().st_size > 200, f"too small {path}"
        issue = (folder / "ISSUE.md").read_text(encoding="utf-8")
        patch = (folder / "PROPOSED_PATCH.md").read_text(encoding="utf-8")
        output = (folder / "VERIFIED_OUTPUT.txt").read_text(encoding="utf-8")
        assert f"https://github.com/openJiuwen-ai/agent-core/issues/{issue_number}" in issue
        assert "github.com/openJiuwen-ai/agent-core" in issue
        assert "```diff" in patch
        assert "REPRODUCED: True" in output
        outputs[name] = output

    assert "No module named 'opentelemetry.exporter'" in outputs[folder_names[0]]
    assert "list_memories(user-long)  returned: 0" in outputs[folder_names[1]]
    assert "list_memories(user-short) returned: 1" in outputs[folder_names[1]]
    assert "get_by_id(user-long, long_id) found: True" in outputs[folder_names[1]]
    assert "result_only_rewrite_leaked_to_model: True" in outputs[folder_names[2]]
    assert "both_rewrite_protected_model: True" in outputs[folder_names[2]]


def test_mcp_server_remote_origin_and_sanitizer_guards():
    server = _load_module("auratracer_mcp_server_test", MCP_SERVER)
    assert server.MAX_INPUT_LINE == 65536
    assert server.MAX_RESPONSE_BYTES == 2 * 1024 * 1024
    assert server.MAX_TOOL_BYTES == 512 * 1024
    with pytest.raises(Exception):
        server._validate_remote_base("http://example.com")
    with pytest.raises(Exception):
        server._validate_remote_base("https://user:pass@example.com")
    assert server._validate_remote_base("https://api.example.com/") == "https://api.example.com"
    assert server._validate_remote_base("http://127.0.0.1:8000/") == "http://127.0.0.1:8000"
    cleaned = server.sanitize_public_payload({
        "id": "x",
        "content_text": "SECRET",
        "nested": [{"raw_content_text": "SECRET2", "ok": 1}, {"full_text": "SECRET3"}],
    })
    assert cleaned == {"id": "x", "nested": [{"ok": 1}, {}]}
    assert "content_text" not in json.dumps(cleaned)


def test_docker_compose_env_and_docs_contract():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "FROM python:3.12-slim" in dockerfile
    assert "openjiuwen==0.1.20.post1" in pyproject
    assert "appuser" in dockerfile
    assert "USER appuser" in dockerfile
    assert "EXPOSE 8000" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "--factory" in dockerfile
    assert '"--workers", "1"' in dockerfile or "--workers 1" in dockerfile
    assert "uvicorn" in dockerfile

    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "mem_limit: 1200m" in compose
    assert "restart: unless-stopped" in compose
    assert "./data/runtime:/app/data/runtime" in compose
    assert "8000" in compose
    for var in ("MAAS_API_KEY", "SUBQ_API_KEY", "COMPANION_MEMORY_DB", "COMPANION_SEED_PATH", "COMPANION_DATA_DIR"):
        assert var in compose, f"compose missing {var}"

    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^MAAS_API_KEY=\s*$", env_example, re.M)
    assert re.search(r"^# SUBQ_API_KEY=\s*$", env_example, re.M)
    assert "COMPANION_PORT=8000" in env_example
    assert "COMPANION_DATA_DIR=/app/data/runtime" in env_example

    doc_paths = [
        ROOT / "README.md",
        ROOT / "docs" / "architecture.md",
        ROOT / "docs" / "technical_solution.md",
        ROOT / "docs" / "deployment.md",
        ROOT / "ecosystem" / "ecosystem_report.md",
    ]
    docs = {p.name: p.read_text(encoding="utf-8") for p in doc_paths}
    for name, text in docs.items():
        assert len(text) > 1500, f"{name} too short"

    readme = docs["README.md"]
    for needle in ("139.9.140.104", "docker compose", "openJiuwen", "Apache-2.0", "Judge Quick-Tour"):
        assert needle in readme, f"README missing {needle}"

    architecture = docs["architecture.md"]
    assert architecture.count("```mermaid") >= 3
    for needle in ("CompanionHarnessRail", "Workflow", "ReActAgent", "PWA", "2 GB"):
        assert needle in architecture

    technical = docs["technical_solution.md"]
    for needle in (
        "0.9248", "0.6992", "0.7917", "64", "80", "LongTermMemory",
        "CompanionHarnessRail", "R1", "R4", "OPML", "MetricEvaluator",
        "ling-3.2-air", "subq-savant-1.4", "fail-closed",
    ):
        assert needle in technical, f"technical_solution missing {needle}"

    deployment = docs["deployment.md"]
    for needle in (
        "scripts/soak_test.py", "1800", "SUBQ_API_KEY", "docker compose up -d --build",
        "python:3.12-slim", "fail-closed",
    ):
        assert needle in deployment

    report = docs["ecosystem_report.md"]
    for needle in (
        "ReActAgent", "AgentRail", "LongTermMemory", "MetricEvaluator", "LocalFunction",
        "auratracer-readonly-skill",
        "auratracer-readonly-mcp",
        "news-verifier-critic-team",
        "opentelemetry.exporter",
        "SimpleMemoryIndex",
        "after_tool_call",
        "待上架",
    ):
        assert needle in report, f"ecosystem_report missing {needle}"
    for folder in ("01-rsi-missing-opentelemetry-exporter", "02-simple-memory-index-24char-id-silent-drop", "03-agent-rail-after-tool-call-msg-sync"):
        assert folder in report


def test_soak_script_in_process_smoke(corpus, tmp_path):
    soak = _load_module("soak_test_module", ROOT / "scripts" / "soak_test.py")
    app = create_app(corpus=corpus, memory_db_path=tmp_path / "soak.db")

    async def scenario() -> dict[str, Any]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await soak.run_soak(
                client=client,
                duration_seconds=0.05,
                concurrency=2,
                user_prefix="pytest-soak",
            )

    summary = asyncio.run(scenario())
    assert summary["passed"] is True
    assert summary["unhandled_5xx"] == 0
    assert summary["unexpected_status"] == 0
    assert summary["connection_errors"] == 0
    assert summary["total_requests"] > 0
    assert summary["cycles_completed"] >= 2  # one guaranteed cycle per worker
    fi = summary["fault_injection"]
    assert fi["malformed_opml"]["total"] >= 2
    assert fi["missing_header"]["total"] >= 2
    assert set(fi["malformed_opml"]["statuses"]).issubset({"400", "413"})
    assert set(fi["missing_header"]["statuses"]) == {"400"}
    required_endpoints = {
        "health", "root_html", "manifest_json", "service_worker", "events",
        "read", "briefing", "annotate", "opml_audit", "eval_summary",
        "memory_export", "memory_delete", "fault_malformed_opml",
        "fault_missing_header",
    }
    assert required_endpoints.issubset(set(summary["per_endpoint"]))
