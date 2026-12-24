from __future__ import annotations

import json
from pathlib import Path

import openjiuwen
from fastapi.testclient import TestClient

from auratracer_companion.llm_config import LLMConfig, ScriptedCompanionModel
from auratracer_companion.server import create_app
from conftest import assert_no_content_text


def _client(corpus, tmp_path, *, model=..., memory_name="api_mem.db"):
    if model is ...:
        model = ScriptedCompanionModel()
    app = create_app(
        corpus=corpus,
        memory_db_path=tmp_path / memory_name,
        model=model,
    )
    return TestClient(app)


def _valid_answer_for_b529() -> list[str]:
    url = "https://www.bleepingcomputer.com/news/security/openais-new-gpt-6-cyber-ai-finds-81-firefox-flaws-948-linux-bugs/"
    return [f"Linux 内核 948 个漏洞 [evidence: r-f453a925edc3f266cfcd1520|{url}]"]


def test_health_events_and_detail_endpoints(corpus, tmp_path):
    model = ScriptedCompanionModel(reader_answer_sentences=_valid_answer_for_b529())
    with _client(corpus, tmp_path, model=model) as client:
        health = client.get("/health")
        assert health.status_code == 200
        h = health.json()
        assert h["ok"] is True
        assert h["openjiuwen_version"] == getattr(openjiuwen, "__version__", h["openjiuwen_version"])
        assert h["seed_build_id"] == corpus.build_id
        assert h["event_count"] == 21
        assert h["memory_backend"].startswith("sqlite+openjiuwen")
        assert h["llm_configured"] is True
        assert h["llm_execution_mode"] == "openjiuwen_test_model"
        assert h["source_bodies_included"] is False
        assert "api_key" not in json.dumps(h)
        assert_no_content_text(h)

        events = client.get("/api/companion/events?limit=5").json()
        assert events["event_count"] == 21
        assert events["returned"] == 5
        assert_no_content_text(events)

        detail = client.get("/api/companion/events/ce-b529285c262b")
        assert detail.status_code == 200
        d = detail.json()
        assert d["id"] == "ce-b529285c262b"
        assert len(d["reports"]) == 8
        assert len(d["event_versions"]) == 8
        assert d["primary_sources"]
        assert d["claims"]
        assert_no_content_text(d)

        assert client.get("/api/companion/events/no-such-event").status_code == 404


def test_explicit_user_header_validation(corpus, tmp_path):
    model = ScriptedCompanionModel(reader_answer_sentences=_valid_answer_for_b529())
    with _client(corpus, tmp_path, model=model) as client:
        assert client.get("/api/companion/briefing").status_code == 400
        assert client.get("/api/companion/memory/export").status_code == 400
        assert client.get(
            "/api/companion/briefing", headers={"X-Companion-User": "bad user!"}
        ).status_code == 400
        assert client.get(
            "/api/companion/briefing", headers={"X-Companion-User": "a" * 100}
        ).status_code == 400
        ok = client.get(
            "/api/companion/briefing", headers={"X-Companion-User": "demo_user-1"}
        )
        assert ok.status_code == 200
        # explicit demo user query parameter also works for annotate
        ann = client.get("/api/companion/annotate/ce-b529285c262b?user_id=demo_user-1")
        assert ann.status_code == 200


def test_end_to_end_read_briefing_annotate_qa_sync_opml_export_delete(corpus, tmp_path, b529, it_home_version):
    model = ScriptedCompanionModel(reader_answer_sentences=_valid_answer_for_b529())
    headers = {"X-Companion-User": "e2e-user"}
    with _client(corpus, tmp_path, model=model) as client:
        # READ up to IT之家 version snapshot
        r = client.post(
            "/api/companion/read",
            headers=headers,
            json={
                "event_id": b529.id,
                "up_to_report_id": it_home_version["up_to_report_id"],
                "read_at": "2026-11-06T12:00:00+00:00",
            },
        )
        assert r.status_code == 200
        read_json = r.json()
        cursor = read_json["cursor"]
        assert cursor["seen_revision"] == it_home_version["revision_id"]
        assert cursor["seen_report_ids"] == it_home_version["report_ids"]
        assert cursor["source_name"] == "IT之家"
        assert read_json["diff_status"] == "updated_since_read"
        assert any("948" in f["text"] for f in read_json["diff"]["new_facts"])
        assert any(
            f["exclusion_reason"] == "in_read_report"
            for f in read_json["diff"]["excluded_already_read"]
        )
        assert read_json["memory_trace"]

        # BRIEFING: personalized delta, unchanged events remain visible (R1)
        r = client.get("/api/companion/briefing", headers=headers)
        assert r.status_code == 200
        briefing = r.json()
        assert briefing["user_id"] == "e2e-user"
        assert briefing["total_events"] == 21
        entry = next(e for e in briefing["entries"] if e["event_id"] == b529.id)
        assert entry["status"] == "updated_since_read"
        assert entry["new_fact_count"] >= 1
        assert entry["excluded_already_read_count"] >= 9
        assert any("948" in f["text"] for f in entry["top_new_facts"])
        assert briefing["memory_trace"]
        assert_no_content_text(briefing)

        # ANNOTATE: semantic <small>/<ins>/<sup>, max 3, all reports kept
        r = client.get(f"/api/companion/annotate/{b529.id}", headers=headers)
        assert r.status_code == 200
        ann = r.json()
        assert ann["annotation_count"] <= 3
        assert ann["annotation_count"] == 3
        assert "<small" in ann["html"] and "<ins" in ann["html"] and "<sup" in ann["html"]
        assert len(ann["report_ids_preserved"]) == 8
        for rep in b529.reports:
            assert f'data-report-id="{rep.id}"' in ann["html"]
        assert ann["diff_status"] == "updated_since_read"
        assert_no_content_text(ann)
        r_cap = client.get(f"/api/companion/annotate/{b529.id}?max_annotations=1", headers=headers)
        assert r_cap.json()["annotation_count"] <= 1

        # QA: real openjiuwen tool-calling + verifier/critic + rails + memory
        r = client.post(
            "/api/companion/qa",
            headers=headers,
            json={"question": "GPT-6 Cyber 有什么新增？", "event_id": b529.id, "conversation_id": "e2e-conv"},
        )
        assert r.status_code == 200
        qa = r.json()
        assert qa["execution_mode"] == "openjiuwen_test_model"
        assert "948" in qa["answer"]
        assert qa["citations"] and qa["citations"][0]["evidence_id"] == "r-f453a925edc3f266cfcd1520"
        assert qa["rail_trace"]["rail_registered_on"] == "ReActAgent:companion-reader"
        assert qa["rail_trace"]["before_invoke_count"] >= 1
        assert qa["rail_trace"]["after_invoke_count"] >= 1
        assert qa["rail_trace"]["after_tool_call_count"] >= 4
        assert qa["team_audit"]["workflow_state"] == "COMPLETED"
        assert {t["tool"] for t in qa["team_audit"]["tool_calls"] if t["agent"] == "reader"} >= {
            "event_search", "event_version_diff", "evidence_lookup", "source_stats",
        }
        assert qa["team_audit"]["rails"]["verifier"]["before_invoke_count"] >= 1
        assert qa["team_audit"]["rails"]["critic"]["before_invoke_count"] >= 1
        assert any(t["class_name"] == "LongTermMemory" and t["method"] == "add_messages" for t in qa["memory_trace"])
        assert_no_content_text(qa)

        # MEMORY EXPORT includes cursor, qa history and episodic note
        r = client.get("/api/companion/memory/export", headers=headers)
        assert r.status_code == 200
        exported = r.json()
        assert len(exported["cursors"]) == 1
        assert len(exported["history_messages"]) == 2
        assert len(exported["notes"]) == 1
        assert "GPT-6 Cyber 有什么新增？" in exported["history_messages"][0]["content"]
        trace_methods = {(t["class_name"], t["method"]) for t in exported["memory_trace"]}
        assert ("LongTermMemory", "get_variables") in trace_methods
        assert ("LongTermMemory", "get_user_mem_by_page") in trace_methods

        # SYNC consent-based import of auratracer-reading-v1
        no_consent = client.post(
            "/api/companion/read/sync",
            headers=headers,
            json={"consent": False, "payload": {"version": "auratracer-reading-v1", "cursors": []}},
        )
        assert no_consent.status_code == 400
        other_event = "ce-78e822b168b7"
        sync_payload = {
            "version": "auratracer-reading-v1",
            "cursors": [
                {
                    "event_id": other_event,
                    "content_revision": "manual-v1",
                    "seen_report_ids": [
                        r.id for r in corpus.get_event(other_event).reports[:4]
                    ],
                    "read_at": "2026-12-16T00:00:00+00:00",
                    "source_name": "测试同步来源",
                },
                {"event_id": "unknown-event-id", "seen_report_ids": []},
            ],
        }
        synced = client.post(
            "/api/companion/read/sync",
            headers=headers,
            json={"consent": True, "payload": sync_payload},
        )
        assert synced.status_code == 200
        sjson = synced.json()
        assert sjson["consent"] is True
        assert sjson["imported_count"] == 1
        assert len(sjson["skipped"]) == 1
        assert sjson["cursors"][0]["event_id"] == other_event
        assert sjson["cursors"][0]["user_id"] == "e2e-user"
        assert sjson["memory_trace"]
        exported2 = client.get("/api/companion/memory/export", headers=headers).json()
        assert len(exported2["cursors"]) == 2

        # OPML audit JSON + multipart + raw XML
        opml_text = (Path(__file__).resolve().parents[1] / "data" / "sample_feeds.opml").read_text(encoding="utf-8")
        r = client.post("/api/companion/opml-audit", headers=headers, json={"opml_xml": opml_text})
        assert r.status_code == 200
        opml = r.json()
        assert opml["feed_count"] == 10
        assert opml["duplicates_removed"] == 1
        by_domain = {m["domain"]: m for m in opml["metrics"]}
        assert by_domain["ithome.com"]["match_count"] == 17
        assert by_domain["ithome.com"]["sample_size"] == 59
        assert by_domain["bleepingcomputer.com"]["rating"] == "insufficient_sample"
        assert by_domain["bleepingcomputer.com"]["median_lag_minutes"] is None
        assert "只列出、不评价" in by_domain["bleepingcomputer.com"]["note"]
        assert_no_content_text(opml)

        upload = client.post(
            "/api/companion/opml-audit",
            headers=headers,
            files={"file": ("feeds.opml", opml_text.encode("utf-8"), "text/xml")},
            data={"window_days": "30", "min_sample": "3"},
        )
        assert upload.status_code == 200
        assert upload.json()["feed_count"] == 10

        # OPML error handling
        assert client.post(
            "/api/companion/opml-audit",
            headers=headers,
            json={"opml_xml": '<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><opml/>'},
        ).status_code == 400
        assert client.post(
            "/api/companion/opml-audit",
            headers=headers,
            json={"opml_xml": "<opml><body><outline"},
        ).status_code == 400
        assert client.post(
            "/api/companion/opml-audit",
            headers=headers,
            json={"opml_xml": "x" * 1_000_001},
        ).status_code == 413
        assert client.post(
            "/api/companion/opml-audit",
            headers=headers,
            json={},
        ).status_code == 400

        # DELETE all user memory -> subsequent export is empty
        deleted = client.delete("/api/companion/memory", headers=headers)
        assert deleted.status_code == 200
        djson = deleted.json()
        assert djson["deleted"] is True
        assert djson["deleted_variables"] == 2
        assert djson["deleted_messages"] == 2
        assert djson["deleted_notes"] == 1
        after = client.get("/api/companion/memory/export", headers=headers).json()
        assert after["cursors"] == []
        assert after["history_messages"] == []
        assert after["notes"] == []
        assert after["variables"] == {}


def test_qa_fails_closed_when_llm_not_configured(corpus, tmp_path, monkeypatch):
    monkeypatch.delenv("MAAS_API_KEY", raising=False)
    monkeypatch.delenv("SUBQ_API_KEY", raising=False)
    app = create_app(
        corpus=corpus,
        memory_db_path=tmp_path / "nollm.db",
        model=None,
        llm_config=LLMConfig(api_key=""),
    )
    with TestClient(app) as client:
        assert client.get("/health").json()["llm_configured"] is False
        r = client.post(
            "/api/companion/qa",
            headers={"X-Companion-User": "demo"},
            json={"question": "GPT-6 Cyber 有什么新增？", "event_id": "ce-b529285c262b"},
        )
        assert r.status_code == 503
        assert "LLM_NOT_CONFIGURED" in r.json()["detail"]
        # deterministic endpoints still work without any LLM
        assert client.get(
            "/api/companion/briefing", headers={"X-Companion-User": "demo"}
        ).status_code == 200
        assert client.get(
            "/api/companion/annotate/ce-b529285c262b", headers={"X-Companion-User": "demo"}
        ).status_code == 200
