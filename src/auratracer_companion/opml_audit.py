"""Safe OPML parsing and source-lag audit against the public corpus."""

from __future__ import annotations

import re
import statistics
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any

from .corpus import AuraTracerCorpus, canonicalize_url, extract_domain, parse_iso
from .schema import OPMLAuditResponse, OPMLSourceMetric

MAX_OPML_BYTES = 1_000_000
_UNSAFE_XML_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.I)


class OpmlParseError(ValueError):
    """Raised when OPML input is too large, unsafe, or malformed."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _local_name(tag: str) -> str:
    return str(tag or "").split("}", 1)[-1].lower()


def parse_opml(opml_xml: str | bytes) -> tuple[list[dict[str, Any]], int, list[str]]:
    """Parse OPML safely with stdlib ElementTree.

    Safety controls: byte-size cap, explicit DTD/ENTITY rejection (XXE / billion
    laughs), strict UTF-8 decoding, and canonical URL de-duplication.
    """
    raw_bytes = (
        opml_xml.encode("utf-8") if isinstance(opml_xml, str) else bytes(opml_xml or b"")
    )
    if not raw_bytes.strip():
        raise OpmlParseError("OPML_EMPTY", "OPML input is empty")
    if len(raw_bytes) > MAX_OPML_BYTES:
        raise OpmlParseError(
            "OPML_TOO_LARGE",
            f"OPML input is {len(raw_bytes)} bytes, exceeds cap {MAX_OPML_BYTES}",
        )
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise OpmlParseError("OPML_INVALID_ENCODING", "OPML must be UTF-8") from exc
    if _UNSAFE_XML_RE.search(text):
        raise OpmlParseError(
            "OPML_UNSAFE_XML_DECLARATION",
            "DOCTYPE/ENTITY declarations are rejected for XXE safety",
        )
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise OpmlParseError("OPML_INVALID_XML", str(exc)) from exc
    root_name = _local_name(root.tag)
    if root_name not in ("opml", "outline"):
        raise OpmlParseError("OPML_INVALID_ROOT", f"unexpected root element <{root_name}>")

    feeds: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    duplicates = 0
    warnings: list[str] = []
    for elem in root.iter():
        if _local_name(elem.tag) != "outline":
            continue
        attrs = {str(k).lower(): v for k, v in elem.attrib.items()}
        xml_url = str(attrs.get("xmlurl") or "").strip()
        html_url = str(attrs.get("htmlurl") or "").strip()
        if not xml_url and not html_url:
            continue
        feed_url = xml_url or html_url
        if not feed_url.lower().startswith(("http://", "https://")):
            warnings.append(f"skipped non-http(s) feed url: {feed_url[:120]}")
            continue
        domain = extract_domain(feed_url) or extract_domain(html_url)
        if not domain:
            warnings.append(f"skipped feed without host: {feed_url[:120]}")
            continue
        canonical = canonicalize_url(feed_url)
        dedup_key = canonical if xml_url else f"domain://{domain}"
        if dedup_key in seen_urls:
            duplicates += 1
            continue
        seen_urls.add(dedup_key)
        title = str(attrs.get("title") or attrs.get("text") or domain).strip() or domain
        feeds.append({
            "feed_title": title,
            "feed_url": feed_url,
            "canonical_url": canonical,
            "html_url": html_url,
            "domain": domain,
        })
    if not feeds:
        warnings.append("no usable feed outlines found in OPML")
    return feeds, duplicates, warnings


def _clamp_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, n))


def audit_opml(
    opml_xml: str | bytes,
    corpus: AuraTracerCorpus,
    *,
    window_days: int = 30,
    min_sample: int = 3,
    anchor: datetime | None = None,
    generated_at: str | None = None,
) -> OPMLAuditResponse:
    """Audit OPML feeds; strictly separate match_count from sample_size.

    - ``match_count``: matched articles (events) in the corpus window.
    - ``sample_size``: source reports from the feed's domain inside the window.
    - ``min_sample`` (default 3): when ``sample_size < min_sample`` the metric
      is listed without evaluation: ``median_lag_minutes=None`` and
      ``rating="insufficient_sample"`` ("只列出、不评价").
    """
    window_days = _clamp_int(window_days, 30, 1, 365)
    min_sample = _clamp_int(min_sample, 3, 1, 1000)
    anchor_dt = anchor or corpus.anchor_now
    if anchor_dt.tzinfo is None:
        anchor_dt = anchor_dt.replace(tzinfo=timezone.utc)
    anchor_dt = anchor_dt.astimezone(timezone.utc)
    cutoff = anchor_dt - timedelta(days=window_days)

    feeds, duplicates, warnings = parse_opml(opml_xml)
    rows = corpus.list_reports_window(days=window_days, anchor=anchor_dt)

    metrics: list[OPMLSourceMetric] = []
    for feed in feeds:
        domain = feed["domain"]
        matched_rows: list[dict[str, Any]] = []
        sample_size = 0
        for row in rows:
            window_domain_reports = [
                (dt, rep) for dt, rep in row["window_reports"] if rep.domain == domain
            ]
            sample_size += len(window_domain_reports)
            if window_domain_reports:
                matched_rows.append(row)

        match_count = len(matched_rows)
        lags: list[float] = []
        examples: list[dict[str, Any]] = []
        for row in matched_rows:
            earliest_dt: datetime = row["earliest_at"]
            domain_timed = [
                (dt, rep) for dt, rep in row["timed_reports"] if rep.domain == domain
            ]
            if not domain_timed:
                continue
            first_dt, first_rep = min(domain_timed, key=lambda x: (x[0], x[1].id))
            lag_minutes = max(0.0, (first_dt - earliest_dt).total_seconds() / 60.0)
            lags.append(lag_minutes)
            examples.append({
                "event_id": row["event_id"],
                "event_title": row["event_title"],
                "source_name": first_rep.source_name,
                "url": first_rep.url,
                "published": first_rep.published,
                "lag_minutes": round(lag_minutes, 2),
            })
        examples.sort(key=lambda e: (e["lag_minutes"], e["event_id"]))
        examples = examples[:5]

        if sample_size < min_sample:
            median_lag: float | None = None
            rating = "insufficient_sample"
            note = (
                f"只列出、不评价：{window_days} 天窗口内样本量 {sample_size} "
                f"< {min_sample}，不计算首发滞后中位数。"
            )
        elif not matched_rows:
            median_lag = None
            rating = "no_match"
            note = f"窗口内未匹配到语料文章（样本量 {sample_size}）。"
        elif not lags:
            median_lag = None
            rating = "insufficient_sample"
            note = "匹配文章缺少可用时间戳，只列出、不评价。"
        else:
            median_lag = round(float(statistics.median(lags)), 2)
            rating = "rated"
            note = (
                f"样本量 {sample_size}（匹配文章 {match_count}），"
                f"相对最早确认报道滞后中位数 {median_lag} 分钟。"
            )

        metrics.append(OPMLSourceMetric(
            feed_title=feed["feed_title"],
            feed_url=feed["feed_url"],
            domain=domain,
            match_count=match_count,
            sample_size=sample_size,
            median_lag_minutes=median_lag,
            rating=rating,  # type: ignore[arg-type]
            min_sample=min_sample,
            window_days=window_days,
            note=note,
            matched_event_ids=[row["event_id"] for row in matched_rows],
            examples=examples,
        ))

    return OPMLAuditResponse(
        generated_at=generated_at or datetime.now(timezone.utc).isoformat(),
        anchor_time=anchor_dt.isoformat(),
        window_days=window_days,
        min_sample=min_sample,
        feed_count=len(metrics),
        duplicates_removed=duplicates,
        warnings=warnings,
        metrics=metrics,
        total_match_count=sum(m.match_count for m in metrics),
        total_sample_size=sum(m.sample_size for m in metrics),
        contract={
            "match_count": "matched corpus articles (events) in the window",
            "sample_size": "source reports from the feed domain in the window",
            "min_sample": min_sample,
            "unrated_when_insufficient_sample": True,
            "lag_reference": "earliest confirmed event report timestamp",
        },
    )
