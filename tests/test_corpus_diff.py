from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import httpx

from auratracer_companion.corpus import (
    AuraTracerCorpus,
    canonicalize_url,
    extract_domain,
    normalize_event,
    sanitize_public_payload,
)
from auratracer_companion.diff_engine import (
    annotate_event,
    compute_version_diff,
    count_annotation_elements,
    extract_claims,
    primary_sources_for_event,
)
from auratracer_companion.rails import CompanionHarnessRail
from auratracer_companion.schema import InlineAnnotation, ReadCursor, SourceRole
from conftest import assert_no_content_text


def test_seed_corpus_loading_and_public_safety(corpus, b529, seed_raw_payload):
    assert corpus.build_id == seed_raw_payload["build_id"]
    assert corpus.event_count() == 21
    assert corpus.source_bodies_included is False
    assert b529.report_count == 8
    assert len(b529.reports) == 8
    assert len(b529.event_versions) == 8
    assert all(r.source_role == SourceRole.unconfirmed for r in b529.reports)
    # every public event dump must be free of content_text/private body fields
    for ev in corpus.list_events(limit=100):
        assert_no_content_text(corpus.public_event_dict(ev))
    # sanitizer strips nested content_text defense-in-depth
    dirty = {
        "id": "ce-dirty",
        "content_text": "SECRET BODY",
        "structured": {"article": [{"content_text": "nested secret", "sentences": []}]},
        "reports": [{"id": "r1", "title": "t", "content_text": "private body", "raw_content_text": "x"}],
    }
    clean = sanitize_public_payload(dirty)
    assert_no_content_text(clean)
    assert clean["structured"]["article"][0] == {"sentences": []}


def test_url_normalization_and_search(corpus, b529):
    raw = (
        "https://www.theverge.com/ai-artificial-intelligence/1027599/"
        "openai-gpt-6-cyber-launch?utm_source=x&utm_medium=y&fbclid=abc&spm=1"
    )
    norm = canonicalize_url(raw)
    assert norm == "https://theverge.com/ai-artificial-intelligence/1027599/openai-gpt-6-cyber-launch"
    assert "keep=1" in canonicalize_url(
        "https://www.theverge.com/ai-artificial-intelligence/1027599/openai-gpt-6-cyber-launch?keep=1&utm_source=x"
    )
    assert "utm_source" not in norm and "fbclid" not in norm and "spm=" not in norm
    assert canonicalize_url("http://WWW.TheVerge.com/path/?b=2&a=1") == (
        "https://theverge.com/path?a=1&b=2"
    )
    assert extract_domain("https://www.ithome.com/1/023/038.htm") == "ithome.com"

    hits = corpus.search_events(url=raw, limit=3)
    assert hits and hits[0].id == b529.id
    hits_q = corpus.search_events(query="GPT-6 Cyber OpenAI", limit=5)
    assert any(ev.id == b529.id for ev in hits_q)


def test_progressive_event_versions_and_delta_after_read_up_to_ithome(corpus, b529, it_home_version):
    assert it_home_version["version_id"] == "ce-b529285c262b@r5"
    assert it_home_version["up_to_source_name"] == "IT之家"
    assert it_home_version["report_ids"] and len(it_home_version["report_ids"]) == 5
    assert b529.content_revision[:12] in it_home_version["revision_id"]
    report_ids = [r.id for r in b529.reports]
    assert it_home_version["report_ids"] == report_ids[:5]

    cursor = ReadCursor(
        user_id="demo-reader",
        event_id=b529.id,
        seen_revision=it_home_version["revision_id"],
        seen_report_ids=it_home_version["report_ids"],
        read_at="2026-11-06T12:00:00+00:00",
        source_name="IT之家",
        up_to_report_id=it_home_version["up_to_report_id"],
    )
    diff = compute_version_diff(b529, cursor)
    assert diff.status == "updated_since_read"
    assert diff.cursor_invalidated is False
    assert diff.last_read_source == "IT之家"
    assert diff.read_report_ids == report_ids[:5]
    assert "r-f453a925edc3f266cfcd1520" in diff.new_report_ids  # Bleeping Computer
    assert "r-fac124ac598deb33d8563963" in diff.new_report_ids  # 界面新闻

    new_texts = " ".join(f.text for f in diff.new_facts)
    new_sources = {f.source_name for f in diff.new_facts}
    assert "Bleeping Computer" in new_sources
    assert "界面新闻·科技早报" in new_sources
    assert "948" in new_texts
    assert "Anthropic IPO" in new_texts
    # old facts from IT之家 must not be counted as new
    assert "51%" not in new_texts
    assert "Firefox 81 个漏洞" not in [f.text for f in diff.new_facts]
    excluded_texts = [f.text for f in diff.excluded_already_read]
    assert any("51%" in t and "Firefox 81" in t for t in excluded_texts)
    assert any(f.exclusion_reason == "in_read_report" for f in diff.excluded_already_read)
    assert any(
        f.text == "Firefox 81 个漏洞"
        and f.exclusion_reason == "duplicate_of_already_read"
        and f.matched_report_id in report_ids[:5]
        for f in diff.excluded_already_read
    )
    # all read facts are explicitly listed and never counted as new
    assert len(diff.excluded_already_read) >= 9
    # primary_sources transparently reports earliest unconfirmed report
    assert diff.primary_sources and diff.primary_sources[0]["is_primary"] is False
    assert diff.primary_sources[0]["basis"] == "earliest_report_unconfirmed"


def test_unread_diff_has_caveats_and_primary_sources(corpus, b529):
    diff_unread = compute_version_diff(b529, None)
    assert diff_unread.status == "new_event"
    assert len(diff_unread.new_facts) >= 6
    assert any(f.is_self_reported for f in diff_unread.caveats)
    assert any("Daybreak Red" in f.text for f in diff_unread.caveats)

    ev_primary = corpus.get_event("76228821e504")
    diff_primary = compute_version_diff(ev_primary, None)
    assert diff_primary.primary_sources
    assert all(p["is_primary"] and p["source_role"] == "primary" for p in diff_primary.primary_sources)
    assert all(p["basis"] == "source_role_primary" for p in diff_primary.primary_sources)
    claims = extract_claims(ev_primary)
    assert claims and all(c.evidence_id and c.source_url.startswith("http") for c in claims)


def test_content_revision_cursor_invalidation_when_reports_stay_constant(b529):
    all_ids = [r.id for r in b529.reports]
    # valid cursor at current revision -> unchanged
    cursor = ReadCursor(
        user_id="demo-reader",
        event_id=b529.id,
        seen_revision=b529.content_revision,
        seen_report_ids=all_ids,
        read_at="2026-11-07T02:00:00+00:00",
        source_name="界面新闻·科技早报",
        up_to_report_id=all_ids[-1],
    )
    diff_same = compute_version_diff(b529, cursor)
    assert diff_same.status == "unchanged_since_read"
    assert diff_same.new_facts == []
    assert diff_same.cursor_invalidated is False
    assert diff_same.unchanged_summary

    # content_revision changes while reports stay identical -> invalidated
    changed = b529.model_copy(update={"content_revision": "f" * 64})
    assert [r.id for r in changed.reports] == all_ids
    diff_changed = compute_version_diff(changed, cursor)
    assert diff_changed.cursor_invalidated is True
    assert diff_changed.cursor_invalidation_reason == "content_revision_mismatch"
    assert diff_changed.status == "updated_since_read"
    assert diff_changed.new_report_ids == []
    assert diff_changed.unchanged_summary

    # snapshot revision cursor also invalidated after content_revision change
    it_ver = [v for v in b529.event_versions if v["up_to_source_name"] == "IT之家"][0]
    snap_cursor = ReadCursor(
        user_id="demo-reader",
        event_id=b529.id,
        seen_revision=it_ver["revision_id"],
        seen_report_ids=it_ver["report_ids"],
        read_at="2026-11-06T12:00:00+00:00",
        source_name="IT之家",
        up_to_report_id=it_ver["up_to_report_id"],
    )
    diff_snap = compute_version_diff(changed, snap_cursor)
    assert diff_snap.cursor_invalidated is True


def test_annotations_semantic_tags_max_three_and_report_preservation(corpus, b529):
    verge = [v for v in b529.event_versions if v["up_to_source_name"] == "The Verge"][0]
    cursor = ReadCursor(
        user_id="demo-reader",
        event_id=b529.id,
        seen_revision=verge["revision_id"],
        seen_report_ids=verge["report_ids"],
        read_at="2026-11-05T18:00:00+00:00",
        source_name="The Verge",
        up_to_report_id=verge["up_to_report_id"],
    )
    result = annotate_event(b529, cursor)
    assert result["annotation_count"] == 3
    assert result["max_annotations"] == 3
    assert count_annotation_elements(result["html"]) == 3
    kinds = {a["kind"] for a in result["annotations"]}
    tags = {a["tag"] for a in result["annotations"]}
    assert kinds == {"already_read", "new_fact", "caveat"}
    assert tags == {"small", "ins", "sup"}
    html = result["html"]
    assert "<small" in html and "<ins" in html and "<sup" in html
    for ann in result["annotations"]:
        assert ann["evidence_id"] in [r.id for r in b529.reports]
        assert ann["source_url"].startswith("http")
        assert f'data-evidence-id="{ann["evidence_id"]}"' in html
    for rep in b529.reports:
        assert f'data-report-id="{rep.id}"' in html
    assert result["all_reports_preserved"] is True
    assert len(result["report_ids_preserved"]) == 8

    capped = annotate_event(b529, cursor, max_annotations=2)
    assert capped["annotation_count"] <= 2
    assert count_annotation_elements(capped["html"]) <= 2

    # direct rail enforcement of R2 (drop uncited) + R3 (cap to 3)
    rail = CompanionHarnessRail(max_annotations=3)
    valid_id = b529.reports[0].id
    valid_url = b529.reports[0].url
    candidates = [
        InlineAnnotation(
            kind="new_fact", tag="ins", text=f"fact {i}",
            evidence_id=valid_id, source_name="The Verge", source_url=valid_url,
        )
        for i in range(5)
    ] + [
        InlineAnnotation(
            kind="new_fact", tag="ins", text="uncited",
            evidence_id="r-missing", source_name="?", source_url="javascript:alert(1)",
        )
    ]
    kept, violations = rail.enforce_annotations(
        candidates, valid_report_ids={r.id for r in b529.reports}
    )
    assert len(kept) == 3
    assert rail.blocked_annotations == 1
    assert rail.truncated_annotations == 2
    assert any(v.startswith("R2:") for v in violations)
    assert any(v.startswith("R3:") for v in violations)
    assert rail.validate_report_preservation(
        [r.id for r in b529.reports], [b529.reports[0].id]
    ) is False
    assert any(v.startswith("R1:") for v in rail.violations)


def test_sqlite_and_remote_corpus_loaders_with_sanitizer(tmp_path, seed_raw_payload):
    raw = json.loads(json.dumps(seed_raw_payload["events"][0]))
    raw["content_text"] = "SECRET BODY SHOULD NEVER APPEAR"
    raw["reports"][0]["content_text"] = "PRIVATE REPORT BODY"
    raw["structured"] = {"article": [{"content_text": "nested", "sentences": []}]}

    db_path = tmp_path / "public.sqlite"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE public_event_projection (event_id TEXT, payload TEXT)")
    conn.execute(
        "INSERT INTO public_event_projection VALUES (?, ?)",
        (raw["id"], json.dumps(raw, ensure_ascii=False)),
    )
    conn.commit()
    conn.close()
    loaded = AuraTracerCorpus(corpus_db_path=db_path)
    assert loaded.event_count() == 1
    assert loaded.get_event(raw["id"]) is not None
    assert_no_content_text(loaded.public_event_dict(loaded.get_event(raw["id"])))

    hist_db = tmp_path / "history.sqlite"
    conn = sqlite3.connect(hist_db)
    conn.execute("CREATE TABLE historical_event_projection (event_id TEXT, payload TEXT)")
    conn.execute(
        "INSERT INTO historical_event_projection VALUES (?, ?)",
        (raw["id"], json.dumps(raw, ensure_ascii=False)),
    )
    conn.commit()
    conn.close()
    loaded_hist = AuraTracerCorpus(corpus_db_path=hist_db)
    assert loaded_hist.event_count() == 1

    remote_payload = {
        "schema": "auratracer-public-api-v1",
        "build_id": "remote-test-build",
        "data_as_of": seed_raw_payload["data_as_of"],
        "events": [raw],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url).endswith("/api/public/events")
        return httpx.Response(200, json=remote_payload)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    try:
        remote = AuraTracerCorpus(api_base_url="https://public.example.test", api_client=client)
    finally:
        client.close()
    assert remote.build_id == "remote-test-build"
    assert remote.event_count() == 1
    assert_no_content_text(remote.public_event_dict(remote.get_event(raw["id"])))
