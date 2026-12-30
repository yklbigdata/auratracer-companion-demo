"""Deterministic evidence-grounded version diff and inline annotation engine."""

from __future__ import annotations

import hashlib
import html as html_lib
import re
from dataclasses import dataclass
from typing import Any

from .corpus import canonicalize_url
from .schema import (
    SOURCE_ROLE_LABELS,
    DiffFact,
    EventRecord,
    InlineAnnotation,
    ReadCursor,
    ReportRecord,
    SourceRole,
    VersionDiff,
)

_CAVEAT_RE = re.compile(
    r"自测|内部(?:测试|基准|环境)|自报|未披露|尚未(?:公布|披露)|闭源|有限|待核|传闻|据称|爆料|疑似|或为|"
    r"以.{0,12}为准|基准测试|self-reported|internal benchmark|unpublished|closed judge|caveat",
    re.I,
)
_SELF_REPORT_RE = re.compile(
    r"自报|自测|内部测试|内部基准|基准测试|ExploitGym|相对提升|得分|官方建议|self-reported|benchmark",
    re.I,
)
_SCOPE_RE = re.compile(
    r"仅向|仅限|受限|经批准|批准客户|逐步扩大|未公开|不对外|restricted|approved|limited access|"
    r"Daybreak Red",
    re.I,
)
_UNCONFIRMED_RE = re.compile(
    r"传闻|据称|爆料|疑似|或为|待核|尚未披露|未披露|rumor|unconfirmed",
    re.I,
)
_CORRECTION_RE = re.compile(
    r"更正|修正|撤回|澄清|勘误|辟谣|改口|下调为|实为|correction|corrected|retract|clarify|erratum|updated to",
    re.I,
)
_SENT_SPLIT_RE = re.compile(r"(?<=[。！？!?；;\n])\s*")
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?%?|[\u4e00-\u9fff]{2,}", re.I)
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?%?")
_SLUG_FINDINGS_RE = re.compile(
    r"finds-(\d+)-([a-z0-9]+)-flaws-(\d+)-([a-z0-9-]+)-bugs", re.I
)

_CLAIMS_CACHE: dict[str, list[DiffFact]] = {}


@dataclass(frozen=True)
class DiffThresholds:
    """Tunable parameters for claim novelty and duplicate detection."""

    novelty_threshold: float = 0.38
    fact_overlap_threshold: float = 0.62
    correction_boost: float = 0.25
    max_annotations: int = 3
    # When True, candidate-specific numbers cannot be suppressed by priors that
    # only contain vague word counts ("近千"/"数百"). Runtime defaults enable
    # this; offline RSI evaluation leaves it False to preserve report repro.
    strict_numeric_grounding: bool = False


def _tokens(text: str) -> set[str]:
    low = str(text or "").lower()
    raw = _TOKEN_RE.findall(low)
    out: set[str] = set()
    for tok in raw:
        if any("\u4e00" <= ch <= "\u9fff" for ch in tok):
            if len(tok) == 2:
                out.add(tok)
            else:
                # CJK bigrams match reliably across paraphrases without
                # inflating token counts with the full chunk.
                for i in range(len(tok) - 1):
                    out.add(tok[i : i + 2])
        else:
            out.add(tok)
    return out


def _numbers(text: str) -> set[str]:
    return {
        n.replace(",", "")
        for n in _NUMBER_RE.findall(str(text or ""))
    }


def fact_similarity(candidate: str, prior_texts: list[str]) -> float:
    """Bounded token + numeric overlap score in [0.0, 1.0]."""
    cand_toks = _tokens(candidate)
    if not cand_toks:
        return 0.0
    cand_nums = _numbers(candidate)
    best = 0.0
    for prior in prior_texts:
        prior_toks = _tokens(prior)
        if not prior_toks:
            continue
        inter = len(cand_toks & prior_toks)
        token_cover = inter / max(1, len(cand_toks))
        jaccard = inter / max(1, len(cand_toks | prior_toks))
        score = max(token_cover, jaccard + 0.15)
        if cand_nums:
            prior_nums = _numbers(prior)
            num_inter = len(cand_nums & prior_nums) / max(1, len(cand_nums))
            score = 0.7 * score + 0.3 * num_inter
        best = max(best, min(1.0, score))
    return min(1.0, best)


def evidence_support_check(
    candidate: str,
    evidence_texts: list[str],
    *,
    min_similarity: float = 0.30,
    min_token_cover: float = 0.45,
) -> dict[str, Any]:
    """Check whether a candidate sentence is factually supported by cited evidence.

    Uses public extracted claim sentences and report titles (never ``content_text``)
    and enforces both topical overlap and numeric grounding so a fabricated
    number or unrelated assertion cannot pass merely by citing a valid report id.
    """
    clean = re.sub(r"\s+", " ", str(candidate or "")).strip()
    pool = [
        re.sub(r"\s+", " ", str(t or "")).strip()
        for t in (evidence_texts or [])
        if str(t or "").strip()
    ]
    cand_toks = _tokens(clean)
    if not clean or not cand_toks:
        return {
            "ok": False,
            "reason": "empty_sentence",
            "similarity": 0.0,
            "token_cover": 0.0,
            "missing_numbers": [],
        }
    if not pool:
        return {
            "ok": False,
            "reason": "no_cited_evidence_text",
            "similarity": 0.0,
            "token_cover": 0.0,
            "missing_numbers": sorted(_numbers(clean)),
        }
    sim = fact_similarity(clean, pool)
    pool_toks: set[str] = set()
    pool_nums: set[str] = set()
    for text in pool:
        pool_toks |= _tokens(text)
        pool_nums |= _numbers(text)
    cover = len(cand_toks & pool_toks) / max(1, len(cand_toks))
    # Ignore single-digit ordinals (e.g. "第1点"); multi-digit / decimal / percent
    # numbers absent from the cited evidence are strong fabrication signals.
    missing_numbers = sorted(
        n for n in (_numbers(clean) - pool_nums)
        if len(n.replace("%", "").replace(".", "")) > 1 or "." in n or "%" in n
    )
    if missing_numbers:
        return {
            "ok": False,
            "reason": "unsupported_number_in_candidate",
            "similarity": round(sim, 4),
            "token_cover": round(cover, 4),
            "missing_numbers": missing_numbers,
        }
    if sim < min_similarity and cover < min_token_cover:
        return {
            "ok": False,
            "reason": "claim_not_supported_by_cited_evidence",
            "similarity": round(sim, 4),
            "token_cover": round(cover, 4),
            "missing_numbers": [],
        }
    return {
        "ok": True,
        "reason": "evidence_supported",
        "similarity": round(sim, 4),
        "token_cover": round(cover, 4),
        "missing_numbers": [],
    }


def fact_is_covered(
    candidate: str,
    prior_texts: list[str],
    thresholds: DiffThresholds,
) -> tuple[bool, str | None]:
    """Return (covered, matched_prior_text) using token + numeric novelty checks."""
    cand_toks = _tokens(candidate)
    if not cand_toks:
        return False, None
    cand_nums = _numbers(candidate)
    best_text: str | None = None
    best_score = 0.0
    for prior in prior_texts:
        prior_toks = _tokens(prior)
        if not prior_toks:
            continue
        inter = len(cand_toks & prior_toks)
        token_cover = inter / max(1, len(cand_toks))
        jaccard = inter / max(1, len(cand_toks | prior_toks))
        prior_nums = _numbers(prior)
        novel_toks = cand_toks - prior_toks
        novel_ascii = {
            tok for tok in novel_toks
            if re.match(r"^[a-z]", tok) and len(tok) >= 3 and not tok.isdigit()
        }
        novel_cjk = {
            tok for tok in novel_toks
            if any("\u4e00" <= ch <= "\u9fff" for ch in tok)
        }
        novel_significant = bool(novel_ascii) or len(novel_cjk) >= 2
        # A candidate containing numbers that never appeared in the prior
        # claim carries new numeric information unless wording is nearly
        # identical. Under strict_numeric_grounding this also applies when the
        # prior only used vague words ("近千"/"数百") with an empty prior_nums.
        missing_num = (
            not cand_nums.issubset(prior_nums)
            if thresholds.strict_numeric_grounding
            else (bool(prior_nums) and not cand_nums.issubset(prior_nums))
        )
        if cand_nums and missing_num:
            if jaccard >= 0.8 and token_cover >= 0.9 and not novel_ascii:
                if token_cover > best_score:
                    best_score, best_text = token_cover, prior
            continue
        if novel_significant:
            continue
        if token_cover >= thresholds.fact_overlap_threshold or jaccard >= 0.42:
            if token_cover > best_score:
                best_score, best_text = token_cover, prior
            continue
        # A short number-anchored fact (e.g. "Firefox 81 个漏洞") whose
        # numbers all appear in the prior claim and which shares at least one
        # non-numeric entity token is already covered.
        if cand_nums and prior_nums and cand_nums.issubset(prior_nums):
            shared_non_num = any(
                tok in prior_toks and not tok.replace(".", "").replace("%", "").isdigit()
                for tok in cand_toks
            )
            if shared_non_num and (token_cover >= 0.30 or jaccard >= 0.22):
                if token_cover > best_score:
                    best_score, best_text = token_cover, prior
    return (best_text is not None, best_text)


def _claim_id(event_id: str, report_id: str, text: str, idx: int) -> str:
    digest = hashlib.sha1(
        f"{event_id}|{report_id}|{text}|{idx}".encode("utf-8")
    ).hexdigest()
    return f"clm_{digest[:16]}"


def _make_fact(
    event: EventRecord,
    report: ReportRecord,
    text: str,
    idx: int,
    *,
    correction_hint: bool = False,
    role_override: SourceRole | None = None,
) -> DiffFact:
    clean_text = re.sub(r"\s+", " ", str(text or "")).strip()
    role = role_override or report.source_role
    self_reported = bool(_SELF_REPORT_RE.search(clean_text))
    restricted = bool(_SCOPE_RE.search(clean_text))
    is_caveat = (
        self_reported
        or restricted
        or bool(_CAVEAT_RE.search(clean_text))
        or (role == SourceRole.unconfirmed and bool(_UNCONFIRMED_RE.search(clean_text)))
    )
    is_correction = bool(correction_hint or _CORRECTION_RE.search(clean_text))
    return DiffFact(
        claim_id=_claim_id(event.id, report.id, clean_text, idx),
        text=clean_text,
        evidence_id=report.id,
        evidence_ids=[report.id],
        source_name=report.source_name,
        source_url=report.url,
        source_role=role,
        source_role_label=report.role_label or SOURCE_ROLE_LABELS.get(role.value, ""),
        published_at=report.published,
        is_caveat=is_caveat,
        is_correction=is_correction,
        is_self_reported=self_reported,
    )


def _resolve_report_from_refs(
    report_by_id: dict[str, ReportRecord],
    item_to_report: dict[str, ReportRecord],
    *,
    cites: list[dict[str, Any]] | None = None,
    evidence_ids: list[str] | None = None,
) -> ReportRecord | None:
    for cite in cites or []:
        if not isinstance(cite, dict):
            continue
        rid = str(cite.get("report_id") or "")
        if rid in report_by_id:
            return report_by_id[rid]
    for ev_id in evidence_ids or []:
        prefix = str(ev_id).split(":", 1)[0]
        if prefix in item_to_report:
            return item_to_report[prefix]
    return None


def _slug_findings(report: ReportRecord) -> list[str]:
    """Extract explicitly-numbered findings encoded in a report URL slug."""
    url = report.url or ""
    path = url.split("?", 1)[0].rstrip("/")
    m = _SLUG_FINDINGS_RE.search(path)
    if not m:
        return []
    n1, target1, n2, target2 = m.groups()
    target1_label = "Firefox" if target1.lower().startswith("firefox") else target1.capitalize()
    target2_clean = target2.replace("-", " ").strip()
    if target2_clean.lower() in ("linux", "linux-kernel"):
        target2_label = "Linux 内核"
    else:
        target2_label = target2_clean.title()
    return [
        f"{target1_label} {n1} 个漏洞",
        f"{target2_label} {n2} 个漏洞",
    ]


def extract_claims(
    event: EventRecord | dict[str, Any],
    *,
    thresholds: DiffThresholds | None = None,
    use_cache: bool = True,
) -> list[DiffFact]:
    """Extract public, evidence-grounded claims from an event projection."""
    thresholds = thresholds or DiffThresholds()
    if not isinstance(event, EventRecord):
        event = EventRecord.model_validate(event)
    cache_key = hashlib.sha1(
        "|".join([
            event.id,
            event.content_revision,
            event.title,
            event.summary,
            ",".join(r.id for r in event.reports),
            str(len(event.article_sections)),
            str(thresholds.novelty_threshold),
            str(thresholds.fact_overlap_threshold),
        ]).encode("utf-8")
    ).hexdigest()
    if use_cache and cache_key in _CLAIMS_CACHE:
        return [c.model_copy(deep=True) for c in _CLAIMS_CACHE[cache_key]]

    report_by_id: dict[str, ReportRecord] = {r.id: r for r in event.reports}
    item_to_report: dict[str, ReportRecord] = {}
    for rep in event.reports:
        item_to_report[rep.id] = rep
        for iid in rep.item_ids:
            item_to_report[iid] = rep
        for link in rep.links:
            if isinstance(link, dict) and link.get("item_id"):
                item_to_report[str(link["item_id"])] = rep

    facts: list[DiffFact] = []
    seen_text: set[str] = set()

    def _add(report: ReportRecord, text: str, *, correction_hint: bool = False) -> None:
        clean = re.sub(r"\s+", " ", str(text or "")).strip()
        if len(clean) < 4:
            return
        dedup_key = clean.lower()
        if dedup_key in seen_text:
            return
        seen_text.add(dedup_key)
        facts.append(
            _make_fact(event, report, clean, len(facts), correction_hint=correction_hint)
        )

    blocks = list(event.article_sections or [])
    if not blocks and isinstance(event.structured, dict):
        blocks = list(event.structured.get("article") or [])

    for block in blocks:
        if not isinstance(block, dict):
            continue
        for sent in block.get("sentences") or []:
            if not isinstance(sent, dict):
                continue
            report = _resolve_report_from_refs(
                report_by_id,
                item_to_report,
                cites=sent.get("cites"),
                evidence_ids=sent.get("evidence_ids"),
            )
            if report is not None:
                _add(report, str(sent.get("text") or ""))
        for item in block.get("items") or []:
            if not isinstance(item, dict):
                continue
            report = _resolve_report_from_refs(
                report_by_id,
                item_to_report,
                cites=item.get("cites"),
                evidence_ids=item.get("evidence_ids"),
            )
            if report is not None:
                lead = str(item.get("lead") or "").strip()
                body = str(item.get("text") or "").strip()
                text = f"{lead}：{body}" if lead and body and not body.startswith(lead) else (body or lead)
                _add(report, text)

    # Structured-event corrections / substantive updates (if populated).
    for entry in event.corrections:
        if isinstance(entry, dict):
            report = _resolve_report_from_refs(
                report_by_id,
                item_to_report,
                cites=entry.get("cites"),
                evidence_ids=entry.get("evidence_ids"),
            )
            if report is None and entry.get("report_id") in report_by_id:
                report = report_by_id[str(entry["report_id"])]
            text = str(entry.get("text") or entry.get("summary") or "").strip()
            if report is not None and text:
                _add(report, text, correction_hint=True)

    if not facts:
        # Fallback for projections without structured article sections
        # (e.g. ce-b529285c262b): use public summary sentences, report titles,
        # and explicitly numbered findings encoded in report URLs.
        ordered_reports = sorted(
            event.reports,
            key=lambda r: (r.published or "9999", r.cite_num if r.cite_num is not None else 9999, r.id),
        )
        summary_sentences = [
            s.strip()
            for s in _SENT_SPLIT_RE.split(event.summary or "")
            if len(s.strip()) >= 6
        ]
        for sentence in summary_sentences:
            sent_nums = _numbers(sentence)
            sent_toks = _tokens(sentence)
            best_report: ReportRecord | None = None
            best_score = -1.0
            for rep in ordered_reports:
                rep_text = " ".join([rep.title, rep.url.replace("-", " "), rep.url.replace("/", " ")])
                rep_nums = _numbers(rep_text)
                rep_toks = _tokens(rep_text)
                num_hits = len(sent_nums & rep_nums)
                tok_hits = len(sent_toks & rep_toks)
                score = num_hits * 4.0 + tok_hits * 1.0
                if score > best_score:
                    best_score = score
                    best_report = rep
            if best_report is None and ordered_reports:
                best_report = ordered_reports[0]
            if best_report is not None:
                _add(best_report, sentence)
        for rep in ordered_reports:
            if rep.title:
                _add(rep, rep.title)
            for slug_text in _slug_findings(rep):
                _add(rep, slug_text)

    if use_cache:
        _CLAIMS_CACHE[cache_key] = [f.model_copy(deep=True) for f in facts]
    return facts


def primary_sources_for_event(event: EventRecord) -> list[dict[str, Any]]:
    if not event.reports:
        return []
    primary = [r for r in event.reports if r.source_role == SourceRole.primary]
    rows: list[dict[str, Any]] = []
    for rep in primary:
        rows.append({
            "report_id": rep.id,
            "source_name": rep.source_name,
            "url": rep.url,
            "canonical_url": rep.canonical_url or canonicalize_url(rep.url),
            "published": rep.published,
            "source_role": rep.source_role.value,
            "source_role_label": rep.role_label or SOURCE_ROLE_LABELS.get(rep.source_role.value, ""),
            "is_primary": True,
            "basis": "source_role_primary",
        })
    if rows:
        return rows
    earliest = sorted(event.reports, key=lambda r: (r.published or "9999", r.id))[0]
    return [{
        "report_id": earliest.id,
        "source_name": earliest.source_name,
        "url": earliest.url,
        "canonical_url": earliest.canonical_url or canonicalize_url(earliest.url),
        "published": earliest.published,
        "source_role": earliest.source_role.value,
        "source_role_label": earliest.role_label or SOURCE_ROLE_LABELS.get(earliest.source_role.value, ""),
        "is_primary": False,
        "basis": "earliest_report_unconfirmed",
    }]


def compute_version_diff(
    event: EventRecord | dict[str, Any],
    cursor: ReadCursor | dict[str, Any] | None,
    *,
    thresholds: DiffThresholds | None = None,
    claims: list[DiffFact] | None = None,
) -> VersionDiff:
    """Compute structured delta between a user's read cursor and latest event."""
    thresholds = thresholds or DiffThresholds()
    if not isinstance(event, EventRecord):
        event = EventRecord.model_validate(event)
    if cursor is not None and not isinstance(cursor, ReadCursor):
        cursor = ReadCursor.model_validate(cursor)
    all_claims = claims if claims is not None else extract_claims(event, thresholds=thresholds)
    current_ids = [r.id for r in event.reports]
    current_id_set = set(current_ids)
    primary_sources = primary_sources_for_event(event)

    if cursor is None:
        new_facts = [c.model_copy(deep=True) for c in all_claims if not c.is_correction]
        corrections = [c.model_copy(deep=True) for c in all_claims if c.is_correction]
        caveats = [c.model_copy(deep=True) for c in all_claims if c.is_caveat]
        return VersionDiff(
            event_id=event.id,
            event_title=event.title,
            event_summary=event.summary,
            status="new_event",
            current_revision=event.content_revision,
            new_facts=new_facts,
            corrections=corrections,
            caveats=caveats,
            primary_sources=primary_sources,
            new_report_ids=list(current_ids),
        )

    rev = (cursor.seen_revision or "").strip()
    revisions = list(event.event_versions or [])
    snapshot_by_revision = next(
        (
            s for s in revisions
            if rev
            and s.get("content_revision") == event.content_revision
            and (s.get("revision_id") == rev or s.get("version_id") == rev)
        ),
        None,
    )

    # Resolve the read report boundary.
    explicit_seen = [rid for rid in (cursor.seen_report_ids or []) if rid]
    seen_report_ids: list[str] = []
    up_to_report_id = cursor.up_to_report_id
    if explicit_seen:
        seen_report_ids = [rid for rid in explicit_seen if rid in current_id_set]
    elif snapshot_by_revision is not None:
        seen_report_ids = [
            rid for rid in snapshot_by_revision.get("report_ids", []) if rid in current_id_set
        ]
        up_to_report_id = up_to_report_id or snapshot_by_revision.get("up_to_report_id")
    elif rev and rev == event.content_revision:
        seen_report_ids = list(current_ids)
        if not up_to_report_id and event.reports:
            up_to_report_id = event.reports[-1].id

    invalidated = bool(rev) and snapshot_by_revision is None and rev != event.content_revision
    invalidation_reason: str | None = None
    if invalidated:
        invalidation_reason = "content_revision_mismatch"
    if explicit_seen and any(rid not in current_id_set for rid in explicit_seen):
        if not invalidated:
            invalidated = True
            invalidation_reason = "referenced_report_missing"
    if rev and rev.startswith(f"{event.id}@r") and rev != f"{event.id}@r{len(current_ids)}":
        # Version-id cursor for a progressive snapshot is valid while the
        # snapshot still exists; handled above via snapshot_by_revision.
        if snapshot_by_revision is None and not invalidated:
            invalidated = True
            invalidation_reason = "version_snapshot_not_found"

    seen_set = set(seen_report_ids)
    read_claims = [
        c.model_copy(deep=True) for c in all_claims if c.evidence_id in seen_set
    ]
    for fact in read_claims:
        fact.exclusion_reason = "in_read_report"
    excluded: list[DiffFact] = list(read_claims)
    excluded_keys = {
        (f.evidence_id, f.text.strip().lower()) for f in excluded
    }

    prior_texts: list[str] = [c.text for c in read_claims]
    for raw_fact in cursor.seen_facts or []:
        text = str(raw_fact or "").strip()
        if text and text.lower() not in {p.lower() for p in prior_texts}:
            prior_texts.append(text)

    new_facts: list[DiffFact] = []
    corrections: list[DiffFact] = []
    caveats: list[DiffFact] = []
    new_report_ids = [rid for rid in current_ids if rid not in seen_set]

    if not seen_report_ids and not snapshot_by_revision and rev and rev != event.content_revision:
        # Cursor revision invalidated and no report boundary could be inferred:
        # fail safe by re-checking every claim against seen_facts (if any).
        candidate_claims = [c.model_copy(deep=True) for c in all_claims]
    elif seen_report_ids:
        candidate_claims = [
            c.model_copy(deep=True) for c in all_claims if c.evidence_id not in seen_set
        ]
    else:
        candidate_claims = [c.model_copy(deep=True) for c in all_claims]

    for fact in candidate_claims:
        covered, matched_prior = fact_is_covered(fact.text, prior_texts, thresholds) if prior_texts else (False, None)
        if covered and matched_prior is not None:
            dup_key = (fact.evidence_id, fact.text.strip().lower())
            if dup_key not in excluded_keys:
                fact.exclusion_reason = "duplicate_of_already_read"
                fact.reason = f"matched_prior_fact:{matched_prior[:80]}"
                for prior_claim in read_claims:
                    if prior_claim.text == matched_prior:
                        fact.matched_claim_id = prior_claim.claim_id
                        fact.matched_report_id = prior_claim.evidence_id
                        break
                excluded.append(fact)
                excluded_keys.add(dup_key)
            continue
        if fact.is_correction:
            corrections.append(fact)
        else:
            new_facts.append(fact)
        if fact.is_caveat:
            caveats.append(fact)

    if corrections:
        status = "corrected_since_read"
    elif new_facts or new_report_ids or invalidated:
        status = "updated_since_read"
    else:
        status = "unchanged_since_read"

    read_up_to = up_to_report_id
    last_read_source = cursor.source_name or ""
    if snapshot_by_revision is not None:
        last_read_source = last_read_source or str(snapshot_by_revision.get("up_to_source_name") or "")
        read_up_to = read_up_to or snapshot_by_revision.get("up_to_report_id")
    elif seen_report_ids:
        lookup = {r.id: r for r in event.reports}
        if not last_read_source and seen_report_ids:
            last_read_source = lookup.get(seen_report_ids[-1], event.reports[-1]).source_name

    unchanged_summary = ""
    if status == "unchanged_since_read":
        source_hint = last_read_source or "上次已读版本"
        unchanged_summary = (
            f"相比已读版本（{source_hint}）暂无新增实质事实，原文仍保留在信息流。"
        )
    elif invalidated and not new_facts and not corrections:
        unchanged_summary = (
            "已读版本 revision 与当前 content_revision 不一致，游标已失效并触发复核；"
            "按已见事实比对暂未发现新增实质事实，原文仍保留在信息流。"
        )

    return VersionDiff(
        event_id=event.id,
        event_title=event.title,
        event_summary=event.summary,
        status=status,
        current_revision=event.content_revision,
        last_read_revision=rev,
        last_read_at=cursor.read_at,
        last_read_source=last_read_source,
        read_up_to_report_id=read_up_to,
        read_report_ids=list(seen_report_ids),
        new_report_ids=new_report_ids,
        cursor_invalidated=invalidated,
        cursor_invalidation_reason=invalidation_reason,
        new_facts=new_facts,
        corrections=corrections,
        caveats=caveats,
        primary_sources=primary_sources,
        excluded_already_read=excluded,
        unchanged_summary=unchanged_summary,
    )


def _valid_annotation_ref(evidence_id: str, source_url: str, valid_report_ids: set[str]) -> bool:
    return bool(evidence_id) and evidence_id in valid_report_ids and str(source_url or "").startswith(
        ("http://", "https://")
    )


def annotation_to_html(ann: InlineAnnotation) -> str:
    """Render a grounded annotation using one semantic tag: small/ins/sup."""
    tag = ann.tag
    eid = html_lib.escape(ann.evidence_id, quote=True)
    url = html_lib.escape(ann.source_url, quote=True)
    source = html_lib.escape(ann.source_name or "来源")
    body = html_lib.escape(ann.text or "")
    note = html_lib.escape(ann.note or "")
    note_part = f"<span class=\"companion-ann-note\">{note}</span>" if note else ""
    if ann.kind == "already_read":
        content = f"（已读：{body} <a href=\"{url}\" rel=\"noopener noreferrer\" target=\"_blank\">{source}</a>）"
    elif ann.kind == "new_fact":
        content = f"{body} <a href=\"{url}\" rel=\"noopener noreferrer\" target=\"_blank\">[{source}]</a>"
    else:
        content = f"[口径：{note or body} <a href=\"{url}\" rel=\"noopener noreferrer\" target=\"_blank\">{source}</a>]"
    return (
        f"<{tag} class=\"companion-ann companion-ann-{ann.kind}\" data-kind=\"{ann.kind}\" "
        f"data-evidence-id=\"{eid}\" data-source-url=\"{url}\">{content}{note_part}</{tag}>"
    )


def build_annotations(
    event: EventRecord | dict[str, Any],
    cursor: ReadCursor | dict[str, Any] | None = None,
    *,
    diff: VersionDiff | None = None,
    thresholds: DiffThresholds | None = None,
    max_annotations: int = 3,
    rail: Any | None = None,
) -> tuple[list[InlineAnnotation], dict[str, Any]]:
    """Build <=3 semantic inline annotations grounded in evidence ids + URLs."""
    thresholds = thresholds or DiffThresholds()
    if not isinstance(event, EventRecord):
        event = EventRecord.model_validate(event)
    if cursor is not None and not isinstance(cursor, ReadCursor):
        cursor = ReadCursor.model_validate(cursor)
    if diff is None:
        diff = compute_version_diff(event, cursor, thresholds=thresholds)
    max_annotations = max(1, min(3, int(max_annotations)))
    valid_ids = {r.id for r in event.reports}
    all_claims = extract_claims(event, thresholds=thresholds)

    candidates: list[InlineAnnotation] = []

    def _make(fact: DiffFact, kind: str, note: str = "") -> InlineAnnotation:
        tag = {"already_read": "small", "new_fact": "ins", "caveat": "sup"}[kind]
        return InlineAnnotation(
            kind=kind,  # type: ignore[arg-type]
            tag=tag,  # type: ignore[arg-type]
            text=fact.text,
            evidence_id=fact.evidence_id,
            source_name=fact.source_name,
            source_url=fact.source_url,
            note=note,
        )

    # 1) already read fact (faded <small>)
    for fact in diff.excluded_already_read:
        if _valid_annotation_ref(fact.evidence_id, fact.source_url, valid_ids):
            when = fact.published_at[:10] if fact.published_at else ""
            candidates.append(_make(fact, "already_read", f"{fact.source_name} {when}".strip()))
            break

    # 2) genuinely new fact after read version (<ins>)
    new_fact: DiffFact | None = None
    for fact in diff.new_facts:
        if _valid_annotation_ref(fact.evidence_id, fact.source_url, valid_ids):
            new_fact = fact
            candidates.append(_make(fact, "new_fact", "已读版本之后新增"))
            break
    if new_fact is None:
        for fact in diff.corrections:
            if _valid_annotation_ref(fact.evidence_id, fact.source_url, valid_ids):
                candidates.append(_make(fact, "new_fact", "更正"))
                break

    # 3) caveat marker (<sup>), preferring new caveats then any public caveat.
    caveat_fact: DiffFact | None = None
    for fact in diff.caveats:
        if _valid_annotation_ref(fact.evidence_id, fact.source_url, valid_ids):
            caveat_fact = fact
            break
    if caveat_fact is None:
        for fact in all_claims:
            if fact.is_caveat and _valid_annotation_ref(fact.evidence_id, fact.source_url, valid_ids):
                caveat_fact = fact
                break
    if caveat_fact is not None:
        if caveat_fact.is_self_reported and _SCOPE_RE.search(caveat_fact.text):
            note = "自报口径 + 受限访问范围，待独立核验"
        elif caveat_fact.is_self_reported:
            note = "自报/基准口径，待独立核验"
        elif _SCOPE_RE.search(caveat_fact.text):
            note = "受限访问范围"
        else:
            note = "未证实/待核"
        candidates.append(_make(caveat_fact, "caveat", note))

    violations: list[str] = []
    if rail is not None:
        annotations, violations = rail.enforce_annotations(candidates, valid_report_ids=valid_ids)
    else:
        annotations = []
        for ann in candidates:
            if not _valid_annotation_ref(ann.evidence_id, ann.source_url, valid_ids):
                violations.append(f"R2:stripped_uncited_annotation:{ann.text[:24]}")
                continue
            annotations.append(ann)
        if len(annotations) > max_annotations:
            violations.append(f"R3:truncated_annotations_{len(annotations)}_to_{max_annotations}")
            annotations = annotations[:max_annotations]
    for ann in annotations:
        ann.html = annotation_to_html(ann)

    meta = {
        "diff": diff,
        "violations": violations,
        "max_annotations": max_annotations,
    }
    return annotations[:max_annotations], meta


def render_annotated_html(
    event: EventRecord | dict[str, Any],
    annotations: list[InlineAnnotation],
) -> str:
    """Render an article projection with inline annotations and all reports kept."""
    if not isinstance(event, EventRecord):
        event = EventRecord.model_validate(event)
    esc_title = html_lib.escape(event.title or event.id)
    esc_summary = html_lib.escape(event.summary or "")
    ann_html = " ".join(a.html or annotation_to_html(a) for a in annotations)
    reports_html_parts: list[str] = []
    for rep in event.reports:
        url = html_lib.escape(rep.url or "", quote=True)
        title = html_lib.escape(rep.title or rep.id)
        source = html_lib.escape(rep.source_name or "")
        role = html_lib.escape(
            rep.role_label or SOURCE_ROLE_LABELS.get(rep.source_role.value, rep.source_role.value)
        )
        published = html_lib.escape(rep.published or "")
        reports_html_parts.append(
            f"<li class=\"companion-report\" data-report-id=\"{html_lib.escape(rep.id, quote=True)}\" "
            f"data-source-role=\"{rep.source_role.value}\">"
            f"<a href=\"{url}\" rel=\"noopener noreferrer\" target=\"_blank\">{title}</a> "
            f"<span class=\"companion-report-source\">{source}</span> "
            f"<span class=\"companion-report-role\">{role}</span> "
            f"<time>{published}</time></li>"
        )
    return (
        f"<article class=\"companion-article\" data-event-id=\"{html_lib.escape(event.id, quote=True)}\" "
        f"data-content-revision=\"{html_lib.escape(event.content_revision, quote=True)}\" "
        f"data-annotation-count=\"{len(annotations)}\">"
        f"<h1>{esc_title}</h1>"
        f"<p class=\"companion-summary\">{esc_summary}</p>"
        f"<div class=\"companion-annotations\" data-max-annotations=\"3\">{ann_html}</div>"
        f"<ul class=\"companion-source-list\" data-preserved-report-count=\"{len(event.reports)}\">"
        f"{''.join(reports_html_parts)}</ul>"
        f"</article>"
    )


def annotate_event(
    event: EventRecord | dict[str, Any],
    cursor: ReadCursor | dict[str, Any] | None = None,
    *,
    thresholds: DiffThresholds | None = None,
    max_annotations: int = 3,
    rail: Any | None = None,
) -> dict[str, Any]:
    """Compute diff + annotations + semantic HTML for an event/article."""
    if not isinstance(event, EventRecord):
        event = EventRecord.model_validate(event)
    if cursor is not None and not isinstance(cursor, ReadCursor):
        cursor = ReadCursor.model_validate(cursor)
    annotations, meta = build_annotations(
        event,
        cursor,
        thresholds=thresholds,
        max_annotations=max_annotations,
        rail=rail,
    )
    diff: VersionDiff = meta["diff"]
    html = render_annotated_html(event, annotations)
    return {
        "event_id": event.id,
        "title": event.title,
        "html": html,
        "annotations": [a.model_dump(mode="json") for a in annotations],
        "annotation_count": len(annotations),
        "max_annotations": meta["max_annotations"],
        "violations": meta["violations"],
        "diff_status": diff.status,
        "diff": diff,
        "report_ids_preserved": [r.id for r in event.reports],
        "all_reports_preserved": True,
    }


def count_annotation_elements(html_text: str) -> int:
    """Count annotation elements (small/ins/sup with companion-ann class)."""
    return len(re.findall(r"<(?:small|ins|sup)\b[^>]*class=\"companion-ann", html_text))
