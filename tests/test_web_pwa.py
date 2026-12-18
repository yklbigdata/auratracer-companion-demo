from __future__ import annotations

import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from auratracer_companion.llm_config import ScriptedCompanionModel
from auratracer_companion.server import create_app
from conftest import assert_no_content_text

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "src" / "auratracer_companion" / "web"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _client(corpus, tmp_path, *, model=None):
    app = create_app(
        corpus=corpus,
        memory_db_path=tmp_path / "web_pwa.db",
        model=model,
    )
    return TestClient(app)


def test_root_html_has_four_views_tour_and_manifest_link(corpus, tmp_path):
    with _client(corpus, tmp_path) as client:
        res = client.get("/")
        assert res.status_code == 200
        assert "text/html" in res.headers["content-type"]
        html = res.text
        # PWA wiring
        assert 'rel="manifest"' in html
        assert "/manifest.json" in html
        assert "/static/app.css" in html
        assert "/static/app.js" in html
        assert "/sw.js" in html or "sw.js" in (WEB_DIR / "app.js").read_text(encoding="utf-8")
        # Four core views
        for view in ("view-briefing", "view-reader", "view-qa", "view-audit"):
            assert f'id="{view}"' in html
        for label in ("今日简报", "阅读与标注", "事件追问", "信源体检"):
            assert label in html
        # Judge quick-tour bar
        assert "Judge Quick-Tour" in html
        assert "体验完整闭环" in html
        assert "模拟小林 11-06 读完 IT之家" in html
        assert "重置已读记忆" in html
        assert "追问出处" in html
        assert "示例 OPML 体检" in html
        # No external CDN dependencies
        for forbidden in ("cdn.jsdelivr", "unpkg.com", "cdnjs.cloudflare", "fonts.googleapis"):
            assert forbidden not in html
        # Root did not break existing health/API routes
        assert client.get("/health").status_code == 200
        assert client.get("/api/companion/events?limit=1").status_code == 200


def test_static_assets_and_manifest_and_png_icons(corpus, tmp_path):
    with _client(corpus, tmp_path) as client:
        css = client.get("/static/app.css")
        assert css.status_code == 200
        assert "text/css" in css.headers["content-type"]
        for selector in (".companion-ann", "companion-ann-already_read", "companion-ann-new_fact", "companion-ann-caveat"):
            assert selector in css.text

        js = client.get("/static/app.js")
        assert js.status_code == 200
        assert "javascript" in js.headers["content-type"]
        for endpoint in (
            "/api/companion/briefing",
            "/api/companion/read",
            "/api/companion/annotate/",
            "/api/companion/qa",
            "/api/companion/opml-audit",
            "/api/companion/memory/export",
            "/api/companion/read/sync",
            "/api/companion/eval-summary",
        ):
            assert endpoint in js.text
        assert "serviceWorker.register" in js.text
        for forbidden in ("cdn.jsdelivr", "unpkg.com", "cdnjs.cloudflare", "fonts.googleapis"):
            assert forbidden not in js.text

        manifest_res = client.get("/manifest.json")
        assert manifest_res.status_code == 200
        assert "json" in manifest_res.headers["content-type"]
        manifest = manifest_res.json()
        assert manifest["name"]
        assert manifest["short_name"]
        assert manifest["start_url"] == "/"
        assert manifest["display"] == "standalone"
        assert manifest["theme_color"]
        assert manifest["background_color"]
        icons = {i["sizes"]: i for i in manifest["icons"]}
        assert "192x192" in icons and "512x512" in icons
        assert icons["192x192"]["src"] == "/icons/icon-192.png"
        assert icons["512x512"]["src"] == "/icons/icon-512.png"

        for size, src in ((192, "/icons/icon-192.png"), (512, "/icons/icon-512.png")):
            icon_res = client.get(src)
            assert icon_res.status_code == 200
            assert icon_res.headers["content-type"].startswith("image/png")
            assert icon_res.content[:8] == PNG_MAGIC
            img = Image.open(io.BytesIO(icon_res.content))
            assert img.size == (size, size)


def test_service_worker_network_only_for_private_api(corpus, tmp_path):
    with _client(corpus, tmp_path) as client:
        res = client.get("/sw.js")
        assert res.status_code == 200
        assert "javascript" in res.headers["content-type"]
        assert res.headers.get("service-worker-allowed") == "/"
        sw = res.text
        assert "CACHE_VERSION" in sw
        assert "APP_SHELL" in sw
        assert "/api/" in sw
        assert "isPrivateOrDynamic" in sw
        # Network-first branch must never cache private API responses.
        assert "never cached" in sw.lower()
        assert "event.respondWith(" in sw and "fetch(request).catch" in sw
        # No CacheStorage write inside the private/API branch.
        private_branch = sw.split("if (isPrivateOrDynamic(url))", 1)[1].split("return;", 1)[0]
        assert "cache.put" not in private_branch.lower()
        assert "caches.open" not in private_branch.lower()
        assert "caches.match" not in private_branch.lower()


def test_eval_summary_endpoint_returns_real_report_metrics(corpus, tmp_path):
    report_path = ROOT / "data" / "eval_report.json"
    assert report_path.is_file(), "run scripts/run_eval_rsi.py before tests"
    expected = json.loads(report_path.read_text(encoding="utf-8"))
    with _client(corpus, tmp_path) as client:
        res = client.get("/api/companion/eval-summary")
        assert res.status_code == 200
        data = res.json()
        assert_no_content_text(data)
        assert data["dataset"]["case_count"] == expected["dataset"]["case_count"]
        assert data["dataset"]["case_count"] >= 60
        assert data["dataset"]["test_cases"] >= 20
        assert data["dataset"]["leakage_verified"] is True
        assert data["dataset"]["event_id_overlap"] == []
        assert data["dataset"]["split_by_event_id"] is True
        assert data["evaluator"]["class"].endswith("MetricEvaluator")
        assert "openjiuwen.agent_evolving" in data["evaluator"]["class"]
        assert data["thresholds"]["baseline"]
        assert data["thresholds"]["tuned"]
        for split in ("train", "test"):
            metrics = data["splits"][split]["tuned"]["metrics"]
            for name in (
                "match_accuracy",
                "substantive_false_dup_rate",
                "correction_miss_rate",
                "repeat_open_reduction",
            ):
                assert name in metrics
                assert 0.0 <= metrics[name]["value"] <= 1.0
        assert data["splits"]["test"]["tuned"]["metrics"] == expected["splits"]["test"]["tuned"]["metrics"]


def test_sample_opml_endpoint_and_web_workflow_end_to_end(corpus, tmp_path):
    model = ScriptedCompanionModel()
    headers = {"X-Companion-User": "web-e2e"}
    with _client(corpus, tmp_path, model=model) as client:
        # sample OPML endpoint used by "加载内置示例 OPML"
        sample = client.get("/api/companion/sample-opml")
        assert sample.status_code == 200
        assert "<opml" in sample.text
        assert "ithome.com" in sample.text

        # Mark read up to IT之家 11-06 through the same API the UI calls.
        detail = client.get("/api/companion/events/ce-b529285c262b").json()
        it_home = next(v for v in detail["event_versions"] if v["up_to_source_name"] == "IT之家")
        read_res = client.post(
            "/api/companion/read",
            headers=headers,
            json={
                "event_id": "ce-b529285c262b",
                "up_to_report_id": it_home["up_to_report_id"],
                "seen_revision": it_home["revision_id"],
                "read_at": "2026-11-06T12:00:00+00:00",
            },
        )
        assert read_res.status_code == 200

        # Briefing now exposes incremental fields + primary_sources/top_caveats used by UI.
        briefing = client.get("/api/companion/briefing", headers=headers).json()
        entry = next(e for e in briefing["entries"] if e["event_id"] == "ce-b529285c262b")
        assert entry["status"] == "updated_since_read"
        assert entry["primary_sources"]
        assert entry["top_new_facts"]
        assert isinstance(entry["top_caveats"], list)
        assert entry["excluded_already_read_count"] >= 9
        # Unread new events in the same briefing payload expose primary sources and caveats.
        unread = [e for e in briefing["entries"] if e["status"] == "new_event"]
        assert unread
        assert all(e["primary_sources"] for e in unread)
        assert any(e["top_caveats"] for e in unread)
        assert_no_content_text(briefing)

        # Annotation response contains real semantic tags + rail trace used by Reader view.
        ann = client.get("/api/companion/annotate/ce-b529285c262b", headers=headers).json()
        assert "<small" in ann["html"] and "<ins" in ann["html"] and "<sup" in ann["html"]
        assert ann["rail_trace"]["rail_class"] == "CompanionHarnessRail"
        assert len(ann["report_ids_preserved"]) == 8
        assert ann["all_reports_preserved"] is True

        # OPML audit JSON path (paste / sample path used by UI)
        opml = client.post(
            "/api/companion/opml-audit",
            headers=headers,
            json={"opml_xml": sample.text, "window_days": 30, "min_sample": 3},
        )
        assert opml.status_code == 200
        ojson = opml.json()
        assert ojson["feed_count"] == 10
        assert any(m["domain"] == "ithome.com" and m["match_count"] == 17 for m in ojson["metrics"])

        # Q&A response shape consumed by Q&A view / audit panel
        qa = client.post(
            "/api/companion/qa",
            headers=headers,
            json={"question": "51% 的提升靠谱吗？", "event_id": "ce-b529285c262b"},
        )
        assert qa.status_code == 200
        qjson = qa.json()
        assert qjson["execution_mode"] == "openjiuwen_test_model"
        assert qjson["team_audit"]["workflow_state"] == "COMPLETED"
        assert qjson["rail_trace"]["before_invoke_count"] >= 1
        assert_no_content_text(qjson)


def test_packaging_ledger_and_workflow_timeout_guards():
    import tomllib

    from auratracer_companion.llm_config import load_llm_config

    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pkg_data = pyproject["tool"]["setuptools"]["package-data"]["auratracer_companion"]
    assert "web/*" in pkg_data and "web/icons/*" in pkg_data

    cfg = load_llm_config(env={"COMPANION_DATA_DIR": "/opt/auratracer-companion/data/runtime"})
    assert cfg.usage_ledger_path.replace("\\", "/").endswith(
        "/opt/auratracer-companion/data/runtime/demo-usage.jsonl"
    )

    team_src = (ROOT / "src" / "auratracer_companion" / "team.py").read_text(encoding="utf-8")
    assert "WORKFLOW_EXECUTE_TIMEOUT: 300.0" in team_src
    assert "timeout=120.0" in team_src
