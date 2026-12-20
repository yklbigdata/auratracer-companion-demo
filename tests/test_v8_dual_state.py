from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from auratracer_companion.server import create_app
from conftest import assert_no_content_text

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "src" / "auratracer_companion" / "web"

UNIFIED_BILLING_LINE = (
    "阅读与预置公共缓存问答免费。仅实时追问调用模型："
    "网站默认模型按量计费，自有渠道 BYOK 平台 0 功能费（供应商可能另收费）。"
)


def _client(corpus, tmp_path):
    app = create_app(corpus=corpus, memory_db_path=tmp_path / "v8_dual.db")
    return TestClient(app)


def test_cached_qa_is_zero_llm_grounded_and_sanitized(corpus, tmp_path):
    with _client(corpus, tmp_path) as client:
        res = client.get("/api/companion/events/ce-b529285c262b/cached-qa")
        assert res.status_code == 200
        data = res.json()
        assert data["cached"] is True
        assert data["llm_invoked"] is False
        assert data["cost_note"] == "free_public_cache"
        assert len(data["items"]) == 2
        assert all(item["answer"] and isinstance(item["citations"], list) for item in data["items"])
        assert_no_content_text(data)


def test_cached_qa_and_detail_respect_review_state_gate(corpus, tmp_path, monkeypatch):
    from auratracer_companion.corpus import normalize_event

    # P0-2: raw ingestion must preserve review_state
    raw_gated = normalize_event({
        "id": "ce-raw-gated",
        "title": "已退收测试事件",
        "summary": "不应外泄的摘要",
        "category": "models",
        "review_state": "reviewed_out_of_scope",
        "reports": [{"id": "r-g1", "title": "来源", "url": "https://example.com/g1", "source_name": "Example", "published": "2026-11-06T00:00:00+00:00"}],
    })
    assert raw_gated.review_state == "reviewed_out_of_scope"

    ev = corpus.get_event("ce-b529285c262b")
    assert ev is not None
    with _client(corpus, tmp_path) as client:
        monkeypatch.setattr(ev, "review_state", "reviewed_out_of_scope", raising=False)
        lst = client.get("/api/companion/events?limit=50").json()["events"]
        gated_row = next(r for r in lst if r["id"] == "ce-b529285c262b")
        assert gated_row["review_state"] == "reviewed_out_of_scope"
        assert "summary" not in gated_row and "entities" not in gated_row

        cqa = client.get("/api/companion/events/ce-b529285c262b/cached-qa")
        assert cqa.status_code == 200
        assert cqa.json()["review_state"] == "reviewed_out_of_scope"
        assert cqa.json()["items"] == []

        detail = client.get("/api/companion/events/ce-b529285c262b")
        assert detail.status_code == 200
        dj = detail.json()
        assert dj["review_state"] == "reviewed_out_of_scope"
        assert dj["claims"] == []
        assert dj["event_versions"] == []
        assert "summary" not in dj and "article_sections" not in dj

        ann = client.get("/api/companion/annotate/ce-b529285c262b", headers={"X-Companion-User": "gate-alice"})
        assert ann.status_code == 200
        assert ann.json()["html"] == "" and ann.json()["claims"] == []

        assert client.post("/api/companion/read", headers={"X-Companion-User": "gate-alice"}, json={"event_id": "ce-b529285c262b"}).status_code == 409
        assert client.post("/api/companion/read/undo", headers={"X-Companion-User": "gate-alice"}, json={"event_id": "ce-b529285c262b"}).status_code == 409
        assert client.post("/api/companion/qa", headers={"X-Companion-User": "gate-alice"}, json={"question": "test", "event_id": "ce-b529285c262b"}).status_code == 409

        sync_res = client.post(
            "/api/companion/read/sync",
            headers={"X-Companion-User": "gate-alice"},
            json={"consent": True, "payload": {"cursors": [{"event_id": "ce-b529285c262b"}]}},
        ).json()
        assert sync_res["imported_count"] == 0
        assert sync_res["skipped"][0]["reason"] == "review_gated"

        br = client.get("/api/companion/briefing?limit=50", headers={"X-Companion-User": "gate-alice"}).json()
        assert all(e["event_id"] != "ce-b529285c262b" for e in br["entries"])


def test_first_undo_preserves_other_events_and_uses_canonical_latest(corpus, tmp_path):
    headers = {"X-Companion-User": "undo-preserve-alice"}
    with _client(corpus, tmp_path) as client:
        all_evs = client.get("/api/companion/events?limit=5").json()["events"]
        assert len(all_evs) >= 2
        ev1, ev2 = all_evs[0]["id"], all_evs[1]["id"]

        r1 = client.post("/api/companion/read", headers=headers, json={"event_id": ev1})
        assert r1.status_code == 200
        # Verify canonical latest version matches event_versions[-1]
        ev1_detail = client.get(f"/api/companion/events/{ev1}").json()
        if ev1_detail["event_versions"]:
            assert r1.json()["cursor"]["up_to_report_id"] == ev1_detail["event_versions"][-1]["up_to_report_id"]

        # First write to ev2 (prev_raw is None), then undo ev2 -> ev1 MUST survive!
        r2 = client.post("/api/companion/read", headers=headers, json={"event_id": ev2})
        assert r2.status_code == 200
        u2 = client.post("/api/companion/read/undo", headers=headers, json={"event_id": ev2})
        assert u2.status_code == 200
        assert u2.json()["cursor"] is None

        exp = client.get("/api/companion/memory/export", headers=headers).json()
        kept_ids = {c["event_id"] for c in exp["cursors"]}
        assert ev1 in kept_ids
        assert ev2 not in kept_ids


def test_read_cursor_and_undo_restore_previous_snapshot(corpus, tmp_path):
    headers = {"X-Companion-User": "undo-alice"}
    with _client(corpus, tmp_path) as client:
        detail = client.get("/api/companion/events/ce-b529285c262b").json()
        it_home = next(v for v in detail["event_versions"] if v["up_to_source_name"] == "IT之家")

        first = client.post(
            "/api/companion/read",
            headers=headers,
            json={
                "event_id": "ce-b529285c262b",
                "up_to_report_id": it_home["up_to_report_id"],
                "seen_revision": it_home["revision_id"],
            },
        )
        assert first.status_code == 200
        assert first.json()["undo_available"] is True
        assert first.json()["previous_cursor"] is None
        assert first.json()["diff_status"] == "updated_since_read"

        ann = client.get("/api/companion/annotate/ce-b529285c262b", headers=headers)
        assert ann.status_code == 200
        assert ann.json()["cursor"]["up_to_report_id"] == it_home["up_to_report_id"]

        latest = client.post(
            "/api/companion/read",
            headers=headers,
            json={"event_id": "ce-b529285c262b"},
        )
        assert latest.status_code == 200
        assert latest.json()["undo_available"] is True
        assert latest.json()["previous_cursor"]["up_to_report_id"] == it_home["up_to_report_id"]
        assert latest.json()["diff_status"] == "unchanged_since_read"

        undone = client.post(
            "/api/companion/read/undo",
            headers=headers,
            json={"event_id": "ce-b529285c262b"},
        )
        assert undone.status_code == 200
        assert undone.json()["restored"] is True
        assert undone.json()["cursor"]["up_to_report_id"] == it_home["up_to_report_id"]
        assert undone.json()["diff_status"] == "updated_since_read"

        # Second undo without snapshot fails cleanly
        missing = client.post(
            "/api/companion/read/undo",
            headers=headers,
            json={"event_id": "ce-b529285c262b"},
        )
        assert missing.status_code == 404


def test_v8_web_tokens_dual_state_and_redlines():
    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    css = (WEB_DIR / "app.css").read_text(encoding="utf-8")
    js = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    manifest = (WEB_DIR / "manifest.json").read_text(encoding="utf-8")

    # v8 palette + dark theme + natural scroll
    for token in ("#F7F5F0", "#1E3A8A", "#A63429", "#1F6B48", 'html[data-theme="dark"]'):
        assert token in css
    assert "--mast-h: 58px;" in css
    assert "--foot-h: 46px;" in css
    assert "height: 900px; overflow: hidden" not in css

    # Manifest updated to v8 cobalt/paper
    assert "#1E3A8A" in manifest
    assert "#F7F5F0" in manifest

    # Zero external CDN links across all web assets
    for blob in (html, css, js):
        for forbidden in ("cdn.jsdelivr", "unpkg.com", "cdnjs.cloudflare", "fonts.googleapis"):
            assert forbidden not in blob

    # Unified pay-only-for-model / BYOK sentence in all 4 surfaces (G6, A6, QA view, Event inline)
    combined_plain = (html + "\n" + js).replace("<br>", "")
    assert combined_plain.count(UNIFIED_BILLING_LINE) >= 4

    # Dual-state anti-cross-account & P0-1/P0-2/8-of-8 official status guards
    assert "auratracer_migrated_v1" in js
    assert "data-set-cursor-report" in js
    assert "/api/companion/read/undo" in js
    assert "/cached-qa" in js
    assert "reviewed_out_of_scope" in js
    assert "仅看已关注" in html and "仅看已关注" in js
    assert "Cohere API" in js and "Groq Cloud" in js
    assert "reading_cursor_id" not in html and "reading_cursor_id" not in js
    assert "companion-shell-v8-3" in (WEB_DIR / "sw.js").read_text(encoding="utf-8")
    assert "?v=v8-3" in html
    # Native 11-block hooks & safe bold escaping
    for needle in (
        "function fmtInlineText(",
        "detail.article_takeaways",
        "detail.structured?.key_figures",
        "detail.article_sections",
        "detail.article_tables",
        "detail.disagreements",
        "detail.corrections",
        "ev-article-bullets",
        "ev-article-quote",
        "ev-data-table",
    ):
        assert needle in js, f"缺失原生 11 区块渲染钩子: {needle}"
