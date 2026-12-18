from __future__ import annotations

from pathlib import Path

import pytest

from auratracer_companion.opml_audit import (
    MAX_OPML_BYTES,
    OpmlParseError,
    audit_opml,
    parse_opml,
)


def test_sample_opml_metrics_and_match_sample_separation(corpus):
    xml = Path(__file__).resolve().parents[1] / "data" / "sample_feeds.opml"
    text = xml.read_text(encoding="utf-8")
    result = audit_opml(text, corpus)
    assert result.window_days == 30
    assert result.min_sample == 3
    assert result.duplicates_removed == 1  # utm duplicate of IT之家 collapsed
    assert result.feed_count == 10
    by_domain = {m.domain: m for m in result.metrics}
    assert "ithome.com" in by_domain
    ith = by_domain["ithome.com"]
    assert ith.match_count == 17
    assert ith.sample_size == 59
    assert ith.match_count != ith.sample_size
    assert ith.rating == "rated"
    assert ith.median_lag_minutes is not None and ith.median_lag_minutes >= 0
    assert len(ith.matched_event_ids) == ith.match_count
    assert result.contract["match_count"] != result.contract["sample_size"]

    # insufficient sample: listed but not evaluated
    for domain in ("bleepingcomputer.com", "cyberscoop.com", "example-unknown-blog.example"):
        m = by_domain[domain]
        assert m.sample_size < 3
        assert m.median_lag_minutes is None
        assert m.rating == "insufficient_sample"
        assert "只列出、不评价" in m.note
    assert by_domain["example-unknown-blog.example"].match_count == 0
    assert by_domain["example-unknown-blog.example"].sample_size == 0
    assert by_domain["bleepingcomputer.com"].match_count == 1
    assert by_domain["bleepingcomputer.com"].sample_size == 1

    # raising min_sample makes every metric unrated without changing match_count
    strict = audit_opml(text, corpus, min_sample=100)
    strict_by_domain = {m.domain: m for m in strict.metrics}
    assert strict_by_domain["ithome.com"].match_count == 17
    assert strict_by_domain["ithome.com"].sample_size == 59
    assert strict_by_domain["ithome.com"].rating == "insufficient_sample"
    assert strict_by_domain["ithome.com"].median_lag_minutes is None


def test_opml_window_configurable(corpus, b529):
    # 30 days from 2026-12-18 excludes the Nov 5-7 b529 event; 60 days includes it
    text = f"""<?xml version="1.0"?><opml version="2.0"><body>
    <outline text="Bleeping" xmlUrl="https://www.bleepingcomputer.com/feed/"/>
    <outline text="IT之家" xmlUrl="https://www.ithome.com/rss/"/>
    </body></opml>"""
    d30 = {m.domain: m for m in audit_opml(text, corpus, window_days=30).metrics}
    d60 = {m.domain: m for m in audit_opml(text, corpus, window_days=60).metrics}
    assert d30["bleepingcomputer.com"].match_count == 1
    assert d60["bleepingcomputer.com"].match_count >= 2
    assert d60["bleepingcomputer.com"].sample_size > d30["bleepingcomputer.com"].sample_size
    assert d30["ithome.com"].match_count == 17
    assert d60["ithome.com"].match_count >= 17


def test_opml_parser_safety_and_dedup():
    with pytest.raises(OpmlParseError) as exc:
        parse_opml('<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><opml/>')
    assert exc.value.code == "OPML_UNSAFE_XML_DECLARATION"

    with pytest.raises(OpmlParseError) as exc:
        parse_opml("x" * (MAX_OPML_BYTES + 1))
    assert exc.value.code == "OPML_TOO_LARGE"

    with pytest.raises(OpmlParseError) as exc:
        parse_opml("<notopml/>")
    assert exc.value.code == "OPML_INVALID_ROOT"

    with pytest.raises(OpmlParseError) as exc:
        parse_opml("<opml><body><outline></body></opml>")
    assert exc.value.code == "OPML_INVALID_XML"

    with pytest.raises(OpmlParseError) as exc:
        parse_opml("")
    assert exc.value.code == "OPML_EMPTY"

    xml = """<opml version="2.0"><body>
      <outline text="folder">
        <outline text="A" xmlUrl="https://www.example.com/rss?utm_source=a" htmlUrl="https://example.com"/>
        <outline text="A dup" xmlUrl="https://example.com/rss?fbclid=zzz"/>
        <outline text="Bad" xmlUrl="javascript:alert(1)"/>
        <outline text="No url"/>
      </outline>
    </body></opml>"""
    feeds, duplicates, warnings = parse_opml(xml)
    assert len(feeds) == 1
    assert duplicates == 1
    assert feeds[0]["domain"] == "example.com"
    assert any("non-http" in w for w in warnings)


def test_opml_audit_accepts_bytes_and_handles_no_match(corpus):
    xml = b"""<opml version="2.0"><body>
      <outline text="Unknown" xmlUrl="https://never-in-corpus.example/feed.xml"/>
    </body></opml>"""
    result = audit_opml(xml, corpus)
    assert result.feed_count == 1
    m = result.metrics[0]
    assert m.match_count == 0
    assert m.sample_size == 0
    assert m.rating == "insufficient_sample"
    assert m.median_lag_minutes is None
