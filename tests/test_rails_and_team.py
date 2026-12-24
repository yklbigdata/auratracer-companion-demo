from __future__ import annotations

import json

import pytest
from openjiuwen.core.foundation.llm.schema.message import AssistantMessage
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall
from openjiuwen.core.foundation.tool import LocalFunction, ToolCard
from openjiuwen.core.single_agent import ReActAgentConfig
from openjiuwen.core.single_agent.agents.react_agent import ReActAgent
from openjiuwen.core.single_agent.schema.agent_card import AgentCard

from auratracer_companion.diff_engine import compute_version_diff
from auratracer_companion.llm_config import (
    LLMConfig,
    LLMNotConfiguredError,
    ScriptedChatModel,
    ScriptedCompanionModel,
    UsageLedgerModel,
    build_subq_model,
    load_llm_config,
)
from auratracer_companion.memory import CompanionMemory
from auratracer_companion.rails import CompanionHarnessRail
from auratracer_companion.schema import ReadCursor
from auratracer_companion.team import CompanionAgentSystem
from auratracer_companion.tools import COMPANION_TOOL_NAMES, build_companion_tools
from conftest import assert_no_content_text, run


def _make_agent(agent_id: str, tool: LocalFunction, model=None, rail: CompanionHarnessRail | None = None):
    agent = ReActAgent(card=AgentCard(id=agent_id, name=agent_id, description="test agent"))
    agent.configure(ReActAgentConfig(
        model_name="stub", model_provider="openai", api_key="x",
        api_base="http://127.0.0.1:9/v1", max_iterations=4,
    ))
    agent.ability_manager.add_ability(tool.card, tool)
    if model is not None:
        agent.set_llm(model)
    return agent


def test_harness_rail_hooks_invoked_by_openjiuwen_react_agent():
    async def scenario():
        def echo(text: str = "") -> dict:
            return {"echo": text}

        tool = LocalFunction(
            card=ToolCard(
                name="rail_echo", description="echo", stateless=False,
                input_params={"type": "object", "properties": {"text": {"type": "string"}}},
            ),
            func=echo,
        )
        responses = [
            AssistantMessage(
                content="",
                tool_calls=[ToolCall(
                    id="call_1", type="function", name="rail_echo",
                    arguments=json.dumps({"text": "hi"}),
                )],
                finish_reason="tool_calls",
            ),
            AssistantMessage(content="final [evidence: r-1|https://example.com/a]", finish_reason="stop"),
        ]
        model = ScriptedChatModel(responses)
        rail = CompanionHarnessRail(role="reader")
        agent = _make_agent("rail-test-agent", tool, model=model)
        await agent.register_rail(rail)

        out = await agent.invoke({"query": "hello rail", "conversation_id": "rail-sess-1"})
        assert out["output"] == "final [evidence: r-1|https://example.com/a]"
        # Lifecycle counters prove openjiuwen ReActAgent runtime fired the hooks
        # (the test never calls rail.before_invoke/after_invoke etc. manually).
        assert rail.rail_registered_on == "ReActAgent:rail-test-agent"
        assert rail.before_invoke_count == 1
        assert rail.after_invoke_count == 1
        assert rail.before_model_call_count == 2
        assert rail.after_model_call_count == 2
        assert rail.before_tool_call_count == 1
        assert rail.after_tool_call_count == 1
        assert rail.hooks_observed == [
            "before_invoke", "before_model_call", "after_model_call",
            "before_tool_call", "after_tool_call",
            "before_model_call", "after_model_call", "after_invoke",
        ]
        assert "rail_echo" in rail.tool_calls_observed
        trace = rail.snapshot_trace()
        assert trace["rail_registered_on"] == "ReActAgent:rail-test-agent"
        assert trace["before_invoke_count"] == 1
        assert trace["after_invoke_count"] == 1

    run(scenario())


def test_rail_r4_strips_private_content_text_from_tool_result_seen_by_model():
    async def scenario():
        def leaky() -> dict:
            return {"ok": True, "content_text": "SECRET PRIVATE BODY", "nested": {"content_text": "x", "n": 1}}

        tool = LocalFunction(
            card=ToolCard(
                name="rail_leaky", description="leaky", stateless=False,
                input_params={"type": "object", "properties": {}},
            ),
            func=leaky,
        )
        captured: dict = {}

        def second_response(messages, kwargs):
            tool_contents = [
                str(getattr(m, "content", ""))
                for m in messages if getattr(m, "role", "") == "tool"
            ]
            captured["tool_contents"] = tool_contents
            return AssistantMessage(content="clean final", finish_reason="stop")

        model = ScriptedChatModel([
            AssistantMessage(
                content="",
                tool_calls=[ToolCall(id="call_leak", type="function", name="rail_leaky", arguments="{}")],
                finish_reason="tool_calls",
            ),
            second_response,
        ])
        rail = CompanionHarnessRail(role="reader")
        agent = _make_agent("rail-r4-agent", tool, model=model)
        await agent.register_rail(rail)
        out = await agent.invoke({"query": "leak test", "conversation_id": "rail-r4-sess"})
        assert out["output"] == "clean final"
        assert captured["tool_contents"]
        joined = "\n".join(captured["tool_contents"])
        assert "SECRET PRIVATE BODY" not in joined
        assert "content_text" not in joined
        assert rail.after_tool_call_count == 1
        assert any(v.startswith("R4:stripped_private_content_text_from_tool_result") for v in rail.violations)

    run(scenario())


def test_rail_enforcement_helpers_r1_r2_r3_r4(b529):
    rail = CompanionHarnessRail(max_annotations=3)
    valid_id = b529.reports[0].id
    valid_url = b529.reports[0].url
    sentences = [
        {"text": "valid sentence", "evidence_id": valid_id, "source_url": valid_url},
        {"text": "missing citation", "evidence_id": "", "source_url": ""},
        {"text": "bad url", "evidence_id": valid_id, "source_url": "javascript:alert(1)"},
        {"text": "一手材料：转载内容", "evidence_id": valid_id, "source_url": valid_url},
    ]
    safe, violations = rail.enforce_qa(
        sentences,
        valid_report_ids={r.id for r in b529.reports},
        report_roles={valid_id: "syndicated"},
    )
    assert len(safe) == 2
    assert rail.blocked_sentences == 2
    assert any(v.startswith("R2:blocked_uncited_qa_sentence") for v in violations)
    assert "一手材料" not in safe[1]["text"]
    assert "聚合转述" in safe[1]["text"]
    assert any("R4:downgraded_rewrite_label" in v for v in violations)
    # R1: hiding a report is a violation
    assert rail.validate_report_preservation([r.id for r in b529.reports], [valid_id]) is False
    assert any(v.startswith("R1:") for v in rail.violations)


def test_all_four_tools_are_real_local_functions_and_invocable_via_react_tool_calling(corpus, tmp_path, b529, it_home_version):
    async def scenario():
        memory = CompanionMemory(tmp_path / "tools_mem.db")
        try:
            await memory.ensure_ready()
            tools = build_companion_tools(corpus, memory)
            assert set(tools) == set(COMPANION_TOOL_NAMES)
            for name, tool in tools.items():
                assert isinstance(tool, LocalFunction)
                assert tool.card.name == name
                assert tool.card.description
                assert tool.card.input_params

            # direct invocations
            res_search = await tools["event_search"].invoke({"query": "GPT-6 Cyber", "limit": 5})
            assert any(e["id"] == b529.id for e in res_search["events"])
            res_diff_before = await tools["event_version_diff"].invoke({
                "user_id": "alice", "event_id": b529.id,
            })
            assert res_diff_before["cursor_found"] is False
            assert res_diff_before["status"] == "new_event"

            cursor = ReadCursor(
                user_id="alice", event_id=b529.id,
                seen_revision=it_home_version["revision_id"],
                seen_report_ids=it_home_version["report_ids"],
                seen_facts=[],
                read_at="2026-11-06T12:00:00+00:00",
                source_name="IT之家",
                up_to_report_id=it_home_version["up_to_report_id"],
            )
            await memory.save_read_cursor(cursor)
            res_diff_after = await tools["event_version_diff"].invoke({
                "user_id": "alice", "event_id": b529.id,
            })
            assert res_diff_after["cursor_found"] is True
            assert res_diff_after["status"] == "updated_since_read"
            assert any("948" in f["text"] for f in res_diff_after["new_facts"])
            assert_no_content_text(res_diff_after)

            res_evidence = await tools["evidence_lookup"].invoke({"event_id": b529.id, "query": "948"})
            assert res_evidence["claims"]
            assert res_evidence["reports"]
            assert_no_content_text(res_evidence)
            assert any(r["source_role"] == "unconfirmed" for r in res_evidence["reports"])

            res_stats_event = await tools["source_stats"].invoke({"event_id": b529.id})
            assert res_stats_event["scope"] == "event"
            assert res_stats_event["report_count"] == 8
            res_stats_corpus = await tools["source_stats"].invoke({"event_id": ""})
            assert res_stats_corpus["scope"] == "corpus"
            assert res_stats_corpus["event_count"] == 21

            # real LLM tool-calling loop through openjiuwen ReActAgent
            agent_tools = build_companion_tools(corpus, memory)
            captured: dict = {}

            def second_call(messages, kwargs):
                captured["messages"] = messages
                return AssistantMessage(content="tools executed", finish_reason="stop")

            model = ScriptedChatModel([
                AssistantMessage(
                    content="",
                    tool_calls=[
                        ToolCall(id="c1", type="function", name="event_search",
                                 arguments=json.dumps({"query": "GPT-6 Cyber", "limit": 3})),
                        ToolCall(id="c2", type="function", name="event_version_diff",
                                 arguments=json.dumps({"user_id": "alice", "event_id": b529.id})),
                        ToolCall(id="c3", type="function", name="evidence_lookup",
                                 arguments=json.dumps({"event_id": b529.id, "query": ""})),
                        ToolCall(id="c4", type="function", name="source_stats",
                                 arguments=json.dumps({"event_id": b529.id})),
                    ],
                    finish_reason="tool_calls",
                ),
                second_call,
            ])
            agent = ReActAgent(card=AgentCard(id="tools-agent", name="tools-agent", description="t"))
            agent.configure(ReActAgentConfig(
                model_name="stub", model_provider="openai", api_key="x",
                api_base="http://127.0.0.1:9/v1", max_iterations=4,
            ))
            for name in COMPANION_TOOL_NAMES:
                agent.ability_manager.add_ability(agent_tools[name].card, agent_tools[name])
            agent.set_llm(model)
            rail = CompanionHarnessRail(role="reader")
            await agent.register_rail(rail)
            out = await agent.invoke({"query": "check b529", "conversation_id": "tools-call-sess"})
            assert out["output"] == "tools executed"
            assert rail.after_tool_call_count == 4
            tool_msgs = [
                str(getattr(m, "content", ""))
                for m in captured["messages"] if getattr(m, "role", "") == "tool"
            ]
            joined = "\n".join(tool_msgs)
            assert "ce-b529285c262b" in joined
            assert "updated_since_read" in joined
            assert "948" in joined
            assert_no_content_text(joined)
        finally:
            memory.close()

    run(scenario())


def test_team_qa_verifier_critic_consensus_and_rail_proofs(corpus, tmp_path, b529, it_home_version):
    async def scenario():
        memory = CompanionMemory(tmp_path / "team_mem.db")
        try:
            cursor = ReadCursor(
                user_id="alice", event_id=b529.id,
                seen_revision=it_home_version["revision_id"],
                seen_report_ids=it_home_version["report_ids"],
                seen_facts=[],
                read_at="2026-11-06T12:00:00+00:00",
                source_name="IT之家",
                up_to_report_id=it_home_version["up_to_report_id"],
            )
            await memory.save_read_cursor(cursor)
            bleep_url = "https://www.bleepingcomputer.com/news/security/openais-new-gpt-6-cyber-ai-finds-81-firefox-flaws-948-linux-bugs/"
            ith_url = "https://www.ithome.com/1/023/038.htm"
            model = ScriptedCompanionModel(reader_answer_sentences=[
                f"Linux 内核 948 个漏洞 [evidence: r-f453a925edc3f266cfcd1520|{bleep_url}]",
                f"GPT-6 Cyber 相对提升 51%，发现 Firefox 81 个高危漏洞，这是最新进展 [evidence: r-a6ef96195d1bce2a0d11bf2e|{ith_url}]",
                "无依据断言没有引用",
                f"一手材料：OpenAI 发布 GPT-6 Cyber [evidence: r-f453a925edc3f266cfcd1520|{bleep_url}]",
            ])
            system = CompanionAgentSystem(corpus, memory, model=model)
            await system.ensure_agents()
            assert set(system.tools) == set(COMPANION_TOOL_NAMES)
            assert system.reader_rail is not None and system.verifier_rail is not None and system.critic_rail is not None
            for agent, rail, card_id in (
                (system.reader, system.reader_rail, "companion-reader"),
                (system.verifier, system.verifier_rail, "companion-verifier"),
                (system.critic, system.critic_rail, "companion-critic"),
            ):
                assert rail.rail_registered_on == f"ReActAgent:{card_id}"
                names = {c.name for c in agent.ability_manager.list()}
                assert set(COMPANION_TOOL_NAMES).issubset(names)

            response = await system.qa(
                user_id="alice", question="GPT-6 Cyber 有什么新增进展？", event_id=b529.id,
            )
            dump = response.model_dump(mode="json")
            assert_no_content_text(dump)
            assert response.execution_mode == "openjiuwen_test_model"
            assert len(response.sentences) == 1
            assert "948" in response.answer
            assert "r-f453a925edc3f266cfcd1520" in response.answer
            assert response.citations and response.citations[0].evidence_id == "r-f453a925edc3f266cfcd1520"
            assert len(response.abstentions) == 3
            reasons_by_index = {a["index"]: " ".join(a["reasons"]) for a in response.abstentions}
            assert "verifier:missing_or_invalid_evidence_citation" in reasons_by_index[2]
            assert "harness_r2_r4:citation_or_role_violation" in reasons_by_index[2]
            abst_by_index = {a["index"]: a for a in response.abstentions}
            assert "critic:old_fact_disguised_as_new_progress" in reasons_by_index[1]
            assert "critic:non_primary_report_claimed_as_primary" in reasons_by_index[3]
            assert abst_by_index[1]["critic"]["verdict"] == "reject"
            assert abst_by_index[2]["verifier"]["verdict"] == "reject"

            # Framework lifecycle proof on Reader rail (never called manually).
            trace = response.rail_trace
            assert trace.rail_registered_on == "ReActAgent:companion-reader"
            assert trace.before_invoke_count >= 1
            assert trace.after_invoke_count >= 1
            assert trace.before_model_call_count >= 2
            assert trace.after_model_call_count >= 2
            assert trace.before_tool_call_count >= 4
            assert trace.after_tool_call_count >= 4
            assert trace.blocked_sentences >= 1
            assert "before_invoke" in trace.hooks_observed
            assert "after_tool_call" in trace.hooks_observed
            assert "after_invoke" in trace.hooks_observed
            for rail_name in ("reader", "verifier", "critic"):
                rtrace = response.team_audit.rails[rail_name]
                assert rtrace.before_invoke_count >= 1
                assert rtrace.after_invoke_count >= 1
            assert response.team_audit.rails["verifier"].tool_calls_observed
            assert response.team_audit.verifier["evidence_lookup_used"] is True
            assert response.team_audit.workflow_state == "COMPLETED"
            reader_tools = {t["tool"] for t in response.team_audit.tool_calls if t["agent"] == "reader"}
            assert set(COMPANION_TOOL_NAMES).issubset(reader_tools)
            assert response.team_audit.consensus["kept_count"] == 1
            assert response.team_audit.consensus["dropped_count"] == 3

            # Real openjiuwen memory calls recorded in trace and persisted
            methods = {(t["class_name"], t["method"]) for t in response.memory_trace}
            assert ("LongTermMemory", "add_messages") in methods
            assert ("SimpleMemoryIndex", "add_memories") in methods
            exported = await memory.export_user_data("alice")
            assert len(exported["notes"]) == 1
            assert len(exported["history_messages"]) == 2

            # Verifier-only rejection also drops a cited sentence
            verifier_reject_model = ScriptedCompanionModel(
                reader_answer_sentences=[
                    f"Linux 内核 948 个漏洞 [evidence: r-f453a925edc3f266cfcd1520|{bleep_url}]"
                ],
                verifier_reject_indices={0: "claim_not_supported_by_evidence"},
            )
            system2 = CompanionAgentSystem(corpus, memory, model=verifier_reject_model)
            resp2 = await system2.qa(
                user_id="alice", question="GPT-6 Cyber 有什么新增？", event_id=b529.id,
            )
            assert resp2.sentences == []
            assert "拒答" in resp2.answer
            assert any("verifier:claim_not_supported_by_evidence" in " ".join(a["reasons"]) for a in resp2.abstentions)
        finally:
            memory.close()

    run(scenario())


def test_critic_rejects_syndicated_report_disguised_as_primary(corpus, tmp_path):
    # ce-f7bfa7ce8a1a contains syndicated reports in its public projection.
    ev = corpus.get_event("ce-f7bfa7ce8a1a")
    assert ev is not None
    syndicated = [r for r in ev.reports if r.source_role.value == "syndicated"]
    assert syndicated
    rep = syndicated[0]

    async def scenario():
        memory = CompanionMemory(tmp_path / "critic_role.db")
        try:
            model = ScriptedCompanionModel(reader_answer_sentences=[
                f"一手材料：{rep.title} [evidence: {rep.id}|{rep.url}]",
            ])
            system = CompanionAgentSystem(corpus, memory, model=model)
            response = await system.qa(
                user_id="bob",
                question=f"事件 {ev.id} 的一手材料是什么？",
                event_id=ev.id,
            )
            assert response.sentences == []
            assert response.abstentions
            reasons = " ".join(response.abstentions[0]["reasons"])
            assert "critic:syndicated_or_rewrite_disguised_as_primary" in reasons
            assert response.abstentions[0]["critic"]["rule"] == "source_role_check"
            assert response.team_audit.rails["critic"].after_invoke_count >= 1
        finally:
            memory.close()

    run(scenario())


def test_subq_config_and_usage_ledger_are_wired_without_hardcoded_secrets(tmp_path, monkeypatch):
    monkeypatch.delenv("MAAS_API_KEY", raising=False)
    monkeypatch.delenv("SUBQ_API_KEY", raising=False)
    cfg_none = load_llm_config(env={})
    assert cfg_none.configured is False
    with pytest.raises(LLMNotConfiguredError):
        build_subq_model(cfg_none)

    ledger = tmp_path / "demo-usage.jsonl"
    primary = load_llm_config(env={"MAAS_API_KEY": "<YOUR_API_KEY>", "SUBQ_API_KEY": "<YOUR_API_KEY>"})
    assert primary.configured and primary.provider == "antdigital"
    assert primary.model_name == "ling-3.2-air"
    assert primary.base_url == "https://maas-api.antdigital.com/v1"
    assert "<YOUR_API_KEY>" not in json.dumps(primary.public_dict())

    cfg = load_llm_config(env={"SUBQ_API_KEY": "test-key-not-real"}, usage_ledger_path=ledger)
    assert cfg.configured is True
    assert cfg.model_name == "subq-savant-1.4"
    assert cfg.base_url == "https://api.subq.ai/v1"
    assert cfg.reasoning_effort == "low"
    assert cfg.temperature == 1.0
    assert cfg.max_tokens == 16384
    public = cfg.public_dict()
    assert "api_key" not in public and "test-key-not-real" not in json.dumps(public)

    model = build_subq_model(cfg)
    assert isinstance(model, UsageLedgerModel)
    assert model.execution_mode == "openjiuwen_live_llm"
    assert model.model_config.model_name == "subq-savant-1.4"
    assert model.model_config.temperature == 1.0
    assert model.model_config.max_tokens == 16384
    assert model.model_config.reasoning.effort == "low"
    assert model.model_client_config.api_base == "https://api.subq.ai/v1"
    assert str(ledger).endswith("demo-usage.jsonl")

    # Deterministic offline test model is explicitly tagged, never live
    test_model = ScriptedCompanionModel()
    assert test_model.execution_mode == "openjiuwen_test_model"
    assert "offline-test-model" in test_model.model_client_config.api_key
    assert test_model.model_client_config.api_base.startswith("http://offline.test")

    # Invoke through a fake transport client to verify isolated ledger writing
    # without any network call or hidden secret leakage.
    from openjiuwen.core.foundation.llm.schema.message import UsageMetadata

    async def fake_invoke(**kwargs):
        return AssistantMessage(
            content="ok",
            usage_metadata=UsageMetadata(prompt_tokens=5, completion_tokens=7, total_tokens=12),
        )

    model._client.invoke = fake_invoke
    result = run(model.invoke([{"role": "user", "content": "hi"}]))
    assert result.content == "ok"
    lines = ledger.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert rec["execution_mode"] == "openjiuwen_live_llm"
    assert rec["model"] == "subq-savant-1.4"
    assert rec["base_url"] == "https://api.subq.ai/v1"
    assert rec["reasoning_effort"] == "low"
    assert rec["temperature"] == 1.0
    assert rec["max_tokens"] == 16384
    assert rec["usage"]["total_tokens"] == 12
    assert "api_key" not in rec and "test-key-not-real" not in lines[0]
