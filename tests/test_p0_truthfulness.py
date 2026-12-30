"""P0 truthfulness & safety regression tests (2026-12-30 hardening).

Covers:
- tuned diff thresholds auto-loaded from eval_report.json (+ numeric grounding)
- evidence_lookup returning empty results on non-matching queries (no top-N backfill)
- deterministic evidence-support gate rejecting unsupported claims even if the
  model Verifier accepts them
- full-abstention answers never persisted into episodic memory
- cross-user conversation_id / workflow session_id namespacing
- X-Companion-User header precedence, guest read-only boundaries and cursor privacy
- prewarmed live-model QA cache served with honest cached labels
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from auratracer_companion.diff_engine import DiffThresholds, extract_claims
from auratracer_companion.memory import CompanionMemory
from auratracer_companion.server import create_app
from auratracer_companion.team import CompanionAgentSystem
from auratracer_companion.llm_config import ScriptedCompanionModel

B529 = "ce-b529285c262b"
REPORT_ID = "r-f453a925edc3f266cfcd1520"
BLEEP_URL = "https://www.bleepingcomputer.com/news/security/openais-new-gpt-6-cyber-ai-finds-81-firefox-flaws-948-linux-bugs/"


def _cite(sentence: str) -> str:
    return f"{sentence} [evidence: {REPORT_ID}|{BLEEP_URL}]"


# ---------------------------------------------------------------------------
# 1. tuned thresholds auto-loaded into runtime
# ---------------------------------------------------------------------------
def test_tuned_thresholds_loaded_and_propagated(tmp_path: Path) -> None:
    app = create_app(
        memory_db_path=tmp_path / "t1.db",
        model=ScriptedCompanionModel(reader_tool_calls=False, verifier_tool_calls=False, critic_tool_calls=False),
    )
    assert app.state.thresholds.fact_overlap_threshold == pytest.approx(0.5)
    assert app.state.thresholds.novelty_threshold == pytest.approx(0.5)
    assert app.state.thresholds.strict_numeric_grounding is True
    assert app.state.thresholds_meta["profile"] == "tuned_eval_report"
    # agents/tools receive the same tuned thresholds, not raw DiffThresholds()
    assert app.state.system.thresholds is app.state.thresholds

    explicit = DiffThresholds(fact_overlap_threshold=0.62, novelty_threshold=0.38)
    app2 = create_app(
        memory_db_path=tmp_path / "t2.db",
        thresholds=explicit,
        model=ScriptedCompanionModel(reader_tool_calls=False, verifier_tool_calls=False, critic_tool_calls=False),
    )
    assert app2.state.thresholds is explicit
    assert app2.state.thresholds_meta["profile"] == "explicit_override"


# ---------------------------------------------------------------------------
# 2. evidence_lookup no silent top-N fallback
# ---------------------------------------------------------------------------
def test_evidence_lookup_no_match_returns_empty(tmp_path: Path) -> None:
    from auratracer_companion.corpus import AuraTracerCorpus
    from auratracer_companion.tools import build_companion_tools

    corpus = AuraTracerCorpus()
    memory = CompanionMemory(tmp_path / "tools.db")
    tools = build_companion_tools(corpus, memory, thresholds=DiffThresholds())

    async def _run():
        miss = await tools["evidence_lookup"].invoke({
            "event_id": B529, "query": "zzzz火星不存在的关键词qqq",
        })
        assert miss["claims"] == []
        assert miss["no_match"] is True
        assert miss["fallback_used"] is False
        assert miss["returned_claim_count"] == 0
        assert miss["claim_count"] > 0
        assert "未命中" in miss["lookup_notice"]

        hit = await tools["evidence_lookup"].invoke({"event_id": B529, "query": "948"})
        assert hit["claims"]
        assert hit["no_match"] is False
        assert any("948" in c["text"] for c in hit["claims"])

        browse = await tools["evidence_lookup"].invoke({"event_id": B529, "query": ""})
        assert len(browse["claims"]) == min(browse["claim_count"], 40)
        assert browse["no_match"] is False

        # Multi-keyword space-separated queries rank by keyword hits rather
        # than requiring the space-joined phrase to appear verbatim.
        multi = await tools["evidence_lookup"].invoke({"event_id": B529, "query": "Linux 内核 948 漏洞"})
        assert multi["no_match"] is False
        assert multi["returned_claim_count"] >= 1
        assert any("948" in c["text"] for c in multi["claims"])

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# 3. deterministic evidence-support gate + model accepts but evidence rejects
# ---------------------------------------------------------------------------
def test_verifier_support_gate_overrides_model_accept(tmp_path: Path) -> None:
    # Model Verifier accepts by default (verifier_reject_indices empty); support
    # gate must still reject fabricated numbers and off-topic claims.
    fake_claim = _cite("火星基地今日发现黄金储备并宣布上市计划")
    num_fake = _cite("Linux 内核 9999 个漏洞")
    supported = _cite("BleepingComputer 报道 Linux 内核存在 948 个漏洞")

    model = ScriptedCompanionModel(
        reader_answer_sentences=[num_fake],
        reader_tool_calls=False,
        verifier_tool_calls=False,
        critic_tool_calls=False,
    )
    app = create_app(memory_db_path=tmp_path / "vf.db", model=model)
    system: CompanionAgentSystem = app.state.system

    async def _run():
        ev = system.corpus.get_event(B529)
        report = next(r for r in ev.reports if r.id == REPORT_ID)
        claims = extract_claims(ev, thresholds=system.thresholds)
        by_report: dict[str, list[str]] = {}
        for c in claims:
            by_report.setdefault(c.evidence_id, []).append(c.text)
        for r in ev.reports:
            by_report.setdefault(r.id, [])
            if r.title and r.title not in by_report[r.id]:
                by_report[r.id].append(r.title)
        valid = {r.id for r in ev.reports}
        pool = by_report[REPORT_ID]
        assert pool  # non-empty evidence pool

        # Direct deterministic check: supported passes, fabrications rejected
        c_ok = {"index": 0, "evidence_id": REPORT_ID, "source_url": BLEEP_URL, "valid_evidence": True, "text": supported.split(" [evidence:")[0]}
        c_num = {**c_ok, "text": num_fake.split(" [evidence:")[0]}
        c_off = {**c_ok, "text": fake_claim.split(" [evidence:")[0]}
        det_ok = system._run_verifier_deterministic(c_ok, valid, evidence_by_report=by_report)
        det_num = system._run_verifier_deterministic(c_num, valid, evidence_by_report=by_report)
        det_off = system._run_verifier_deterministic(c_off, valid, evidence_by_report=by_report)
        assert det_ok["ok"] is True
        assert det_num["ok"] is False and det_num["rule"] == "evidence_support"
        assert det_num["reason"] == "unsupported_number_in_candidate"
        assert det_off["ok"] is False and det_off["reason"] == "claim_not_supported_by_cited_evidence"

        # Full pipeline: model accepts num_fake by default, deterministic gate rejects
        # it -> full abstention (nothing kept, nothing written to memory).
        resp = await system.qa(user_id="gate-tester", question="Linux 内核漏洞数？", event_id=B529)
        assert resp.sentences == []
        assert resp.abstained is True
        assert resp.memory_persisted is False
        assert "拒答" in resp.answer
        all_reasons = [r for a in resp.abstentions for r in (a["reasons"] if isinstance(a, dict) else a.reasons)]
        assert "verifier:unsupported_number_in_candidate" in all_reasons
        exported = await system.memory.export_user_data("gate-tester")
        assert len(exported["notes"]) == 0
        assert len(exported["history_messages"]) == 0

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# 4. supported answer still persists; cross-user session namespacing
# ---------------------------------------------------------------------------
def test_session_namespacing_and_supported_persistence(tmp_path: Path) -> None:
    ok_sentence = _cite("BleepingComputer 报道 Linux 内核存在 948 个漏洞")
    model = ScriptedCompanionModel(
        reader_answer_sentences=[ok_sentence],
        reader_tool_calls=False,
        verifier_tool_calls=False,
        critic_tool_calls=False,
    )
    app = create_app(memory_db_path=tmp_path / "sess.db", model=model)
    system: CompanionAgentSystem = app.state.system

    async def _run():
        await system.ensure_agents()
        seen_reader_conv: list[str] = []
        seen_wf_session: list[str] = []
        seen_record_session: list[str] = []

        orig_reader_invoke = system.reader.invoke
        async def spy_reader_invoke(payload, *args, **kwargs):
            seen_reader_conv.append(str(payload.get("conversation_id")))
            return await orig_reader_invoke(payload, *args, **kwargs)
        system.reader.invoke = spy_reader_invoke

        orig_record = system.memory.record_qa_turn
        async def spy_record(*args, **kwargs):
            seen_record_session.append(str(kwargs.get("session_id")))
            return await orig_record(*args, **kwargs)
        system.memory.record_qa_turn = spy_record

        import auratracer_companion.team as team_mod
        orig_create_wf = team_mod.create_workflow_session
        def spy_create_wf(*args, **kwargs):
            seen_wf_session.append(str(kwargs.get("session_id")))
            return orig_create_wf(*args, **kwargs)
        team_mod.create_workflow_session = spy_create_wf
        try:
            r1 = await system.qa(
                user_id="alice", question="Linux 内核漏洞数？", event_id=B529,
                conversation_id="shared-id", session_id="shared-wf",
            )
            r2 = await system.qa(
                user_id="bob", question="Linux 内核漏洞数？", event_id=B529,
                conversation_id="shared-id", session_id="shared-wf",
            )
        finally:
            team_mod.create_workflow_session = orig_create_wf

        assert r1.sentences and r2.sentences
        assert r1.memory_persisted is True and r2.memory_persisted is True
        assert len(seen_reader_conv) == 2
        assert seen_reader_conv[0] != seen_reader_conv[1]
        assert "alice" in seen_reader_conv[0] and "bob" in seen_reader_conv[1]
        assert len(seen_wf_session) == 2
        assert seen_wf_session[0] != seen_wf_session[1]
        assert "alice" in seen_wf_session[0] and "bob" in seen_wf_session[1]
        assert seen_record_session[0].startswith("u-alice-")
        assert seen_record_session[1].startswith("u-bob-")
        # bob cannot read alice's session history even reusing the raw id
        alice_hist = await system.memory.get_history_messages(
            "alice", limit=20, session_id=seen_record_session[0],
        )
        bob_hist = await system.memory.get_history_messages(
            "bob", limit=20, session_id=seen_record_session[0],
        )
        assert len(alice_hist) >= 2
        assert bob_hist == []

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# 5. HTTP boundaries: header precedence, guest read-only, cached QA labels
# ---------------------------------------------------------------------------
def test_http_user_header_guest_and_cache_labels(tmp_path: Path) -> None:
    qa_cache = tmp_path / "qa_cache.json"
    qa_cache.write_text(json.dumps({
        "schema_version": "1.0",
        "items": {
            B529: [{
                "event_id": B529,
                "question": "Linux 内核有多少漏洞？",
                "answer": "预热真模型答案：Linux 内核 948 个漏洞。",
                "citations": [{
                    "evidence_id": REPORT_ID, "source_url": BLEEP_URL,
                    "source_name": "Bleeping Computer", "title": "OpenAI kernel bugs",
                }],
                "execution_mode": "openjiuwen_live_llm",
            }]
        },
    }, ensure_ascii=False), encoding="utf-8")

    model = ScriptedCompanionModel(
        reader_answer_sentences=[_cite("BleepingComputer 报道 Linux 内核存在 948 个漏洞")],
        reader_tool_calls=False, verifier_tool_calls=False, critic_tool_calls=False,
    )
    app = create_app(memory_db_path=tmp_path / "http.db", model=model, qa_cache_path=qa_cache)

    async def _run():
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            health = (await client.get("/health")).json()
            assert health["thresholds"]["profile"] == "tuned_eval_report"
            assert health["thresholds"]["strict_numeric_grounding"] is True

            # guest boundaries
            assert (await client.get(f"/api/companion/events/{B529}")).status_code == 200
            assert (await client.get("/api/companion/briefing")).status_code == 400
            assert (await client.post("/api/companion/qa", json={"question": "q", "event_id": B529})).status_code == 400

            cq = (await client.get(f"/api/companion/events/{B529}/cached-qa")).json()
            assert cq["cached"] is True and cq["llm_invoked"] is False
            assert cq["cost_note"] == "free_public_cache"
            assert cq["response_origin"] == "preset_cache" and cq["is_cached"] is True
            assert cq["prewarmed_live_model_count"] == 1
            assert len(cq["items"]) == 2
            assert cq["items"][0]["answer_origin"] == "prewarmed_live_model_verified"
            assert cq["items"][0]["citation_links"][0]["url"] == BLEEP_URL
            assert "answer" in cq["items"][0] and isinstance(cq["items"][0]["citations"], list)

            # bob marks read on B529; alice does not
            bob_h = {"X-Companion-User": "bob"}
            alice_h = {"X-Companion-User": "alice"}
            mr = await client.post("/api/companion/read", headers=bob_h, json={"event_id": B529})
            assert mr.status_code == 200

            # spoof attempt: query user_id=bob with header alice must use alice
            ann = await client.get(f"/api/companion/annotate/{B529}", params={"user_id": "bob"}, headers=alice_h)
            assert ann.status_code == 200
            assert ann.json()["cursor"] is None

            ann_bob = await client.get(f"/api/companion/annotate/{B529}", headers=bob_h)
            assert ann_bob.json()["cursor"] is not None

            # live QA origin honesty + memory not polluted across users
            qa = await client.post("/api/companion/qa", headers=alice_h, json={"question": "Linux 内核有多少漏洞？", "event_id": B529})
            assert qa.status_code == 200
            qj = qa.json()
            assert qj["is_cached"] is False and qj["response_origin"] == "scripted_test_model"
            assert qj["memory_persisted"] is True

            exp_bob = (await client.get("/api/companion/memory/export", headers=bob_h)).json()
            exp_alice = (await client.get("/api/companion/memory/export", headers=alice_h)).json()
            bob_blob = json.dumps(exp_bob, ensure_ascii=False)
            assert "BleepingComputer 报道 Linux 内核存在 948 个漏洞" not in bob_blob

    asyncio.run(_run())


# ---------------------------------------------------------------------------
# 6. Reader citation-line pairing and malformed verdict JSON salvage
# ---------------------------------------------------------------------------
def test_reader_citation_on_next_line_is_bound_to_sentence(tmp_path: Path) -> None:
    model = ScriptedCompanionModel(
        reader_answer_sentences=["根据公开报道，GPT-6 Cyber 在 Linux 内核中发现了 948 个漏洞。"],
        reader_tool_calls=False, verifier_tool_calls=False, critic_tool_calls=False,
    )
    app = create_app(
        memory_db_path=tmp_path / "cand.db",
        model=model,
        qa_cache_path=tmp_path / "empty_cache.json",
    )
    team = app.state.system
    corpus = team.corpus
    ev = corpus.get_event(B529)
    assert ev is not None
    rep = ev.reports[0]
    eid, url = rep.id, rep.url
    # Use a second sentence only if a second distinct report exists; single is fine.
    reader_text = (
        f"根据公开报道，GPT-6 Cyber 在 Linux 内核中发现了 948 个漏洞。\n\n"
        f"[evidence: {eid}|{url}]\n\n"
        f"同一行第二句也存在证据支持。[evidence: {eid}|{url}]"
    )
    candidates, _, _ = team._parse_candidates(reader_text, ev)
    assert len(candidates) == 2, candidates
    assert all(c["evidence_id"] == eid for c in candidates)
    assert candidates[0]["text"] == "根据公开报道，GPT-6 Cyber 在 Linux 内核中发现了 948 个漏洞。"
    assert candidates[1]["text"] == "同一行第二句也存在证据支持。"


def test_claim_id_marker_and_url_citation_resolve_to_report_id(tmp_path: Path) -> None:
    from auratracer_companion.diff_engine import extract_claims

    model = ScriptedCompanionModel(
        reader_answer_sentences=["x"],
        reader_tool_calls=False, verifier_tool_calls=False, critic_tool_calls=False,
    )
    app = create_app(
        memory_db_path=tmp_path / "cand2.db",
        model=model,
        qa_cache_path=tmp_path / "empty_cache.json",
    )
    team = app.state.system
    ev = team.corpus.get_event(B529)
    assert ev is not None
    cl = extract_claims(ev, thresholds=team.thresholds)[0]
    # 1. clm_ claim_id used by mistake, correct URL -> resolves to report.id.
    cands1, _, _ = team._parse_candidates(
        f"漏洞数量是 948 个。[evidence: {cl.claim_id}|{cl.source_url}]", ev
    )
    assert len(cands1) == 1
    assert cands1[0]["evidence_id"] == cl.evidence_id
    assert cands1[0]["valid_evidence"] is True

    # 2. Unknown clm_ ID + non-event URL -> never resolved (fail closed).
    cands2, _, _ = team._parse_candidates(
        "漏洞数量是 948 个。[evidence: clm_deadbeef000000|https://evil.example.com/x]", ev
    )
    assert cands2[0]["valid_evidence"] is False


def test_malformed_critic_json_salvage_recovers_only_explicit_verdicts() -> None:
    from auratracer_companion.team import _parse_verdicts_with_salvage

    bad = (
        '{"verdicts":[{"index":0,"verdict":"accept","reason":"ok"},'
        '{"index":1,"verdict":"accept","reason：该句为空文本且 evidence_id 指向 A"},'
        '{"index":2,"verdict":"reject","reason：该句与证据不符"}]}'
    )
    parsed, verdicts, salvaged = _parse_verdicts_with_salvage(bad)
    assert verdicts[0]["verdict"] == "accept"
    assert verdicts[1]["verdict"] == "accept"
    assert verdicts[2]["verdict"] == "reject"
    assert isinstance(salvaged, bool)  # repaired JSON or token salvage

    # Missing explicit verdict for index 3 must NOT be fabricated.
    _, partial, salv2 = _parse_verdicts_with_salvage('{"index":0,"verdict":"accept"} 垃圾 {"index":3}')
    assert salv2 is True
    assert 0 in partial and 3 not in partial


# ---------------------------------------------------------------------------
# 7. Frontend truthfulness redlines (no fake balance, no fake BYOK switch, honest cache)
# ---------------------------------------------------------------------------
def test_frontend_truthfulness_static_contracts() -> None:
    WEB_DIR = Path(__file__).resolve().parents[1] / "src" / "auratracer_companion" / "web"

    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    js = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    for blob in (html, js):
        assert "12.40" not in blob
        assert "1.85" not in blob
        assert "金额示意" not in blob
    assert "当前使用 · 平台 0 功能费" not in js
    assert 'id="qa-mode-switch"' in html and 'name="qa-mode"' in html
    assert "useCache" in js and "response_origin" in js and "citation_links" in js
    assert "预置样例快照，非实时拨测" in js
    assert "保存预览草稿（不切换通道）" in html
