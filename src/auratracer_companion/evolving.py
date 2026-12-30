"""Offline metric evaluation + train-only RSI threshold tuning for «伴读».

This module uses the **real** ``openjiuwen.agent_evolving`` evaluation API that
ships with ``openjiuwen==0.1.20.post1``:

- ``openjiuwen.agent_evolving.dataset.Case``
- ``openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator``
- ``openjiuwen.agent_evolving.evaluator.metrics.base.Metric``

Upstream note (documented honestly, not worked around by faking anything):
``openjiuwen.rsi`` exists in 0.1.20.post1, but importing it raises
``ModuleNotFoundError: No module named 'opentelemetry.exporter'`` because an
optional observability dependency is undeclared in the wheel metadata
(tracked as upstream issue #1 for this project).  The offline RSI loop therefore
calls ``MetricEvaluator.batch_evaluate`` directly and performs a deterministic
train-only grid search over the three companion thresholds.

Zero-leakage guarantee: :func:`tune_thresholds` only receives the ``train``
cases.  The held-out ``test`` cases are evaluated afterwards for reporting.
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from openjiuwen.agent_evolving.dataset import Case as OJCase
from openjiuwen.agent_evolving.evaluator.evaluator import MetricEvaluator
from openjiuwen.agent_evolving.evaluator.metrics.base import Metric

from .corpus import AuraTracerCorpus, canonicalize_url
from .diff_engine import (
    DiffThresholds,
    _numbers,
    _tokens,
    compute_version_diff,
    extract_claims,
    fact_similarity,
)
from .schema import EventRecord, ReadCursor, ReportRecord

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_DATASET_PATH = _REPO_ROOT / "data" / "eval_dataset.json"
_DEFAULT_REPORT_PATH = _REPO_ROOT / "data" / "eval_report.json"
_DEFAULT_DOC_PATH = _REPO_ROOT / "docs" / "eval_report.md"
_DEFAULT_SEED = 20261218

_EXPLICIT_CORRECTION_RE = re.compile(
    r"更正|修正|撤回|澄清|勘误|辟谣|改口|下调为|实为|correction|corrected|retract|clarify|erratum",
    re.I,
)
_OFFICIAL_UPDATE_RE = re.compile(
    r"官方(?:售价|零售价|数据|披露|宣布|公布|称)|官微|正式(?:发布|上线|接入|完成|推出|公布|宣布)|"
    r"定档|宣布.{0,12}(?:定档|发布|推出|上线|开放|收购|计划|调整)|"
    r"公布.{0,12}(?:价格|售价|版本|时间|档期)|披露.{0,12}(?:参数|售价|价格|时间)|"
    r"确认.{0,12}(?:发布|上线|时间|价格)|开启预售|正式开售",
    re.I,
)
_OFFICIAL_SOURCE_RE = re.compile(
    r"官方|官微|OpenAI|Anthropic|Google|Meta|Rockstar|vivo|一加|小米|苹果|DeepMind",
    re.I,
)

# Negative match probes use clearly unrelated English titles so their token
# Jaccard against the Chinese/tech public corpus is ~0.
_NEGATIVE_TASK_TITLES = (
    "Quarterly Homelab Notes and Coffee Recipes",
    "Weekend Garden Planning and Sourdough Journal",
    "Bicycle Maintenance Log and Trail Photos",
)


@dataclass(frozen=True)
class EvalThresholds:
    """Three tunable companion thresholds used by the offline RSI loop.

    - ``url_title_match_threshold``: minimum canonical-URL (1.0) or title-token
      Jaccard score needed to match a report probe to an event.
    - ``diff_novelty_threshold``: minimum novelty ``1 - max_similarity`` needed
      for a post-read claim to be considered a substantive update instead of a
      duplicate.  It is also mapped to ``DiffThresholds.fact_overlap_threshold``
      as ``1 - diff_novelty_threshold`` (0.38 -> 0.62, the production default).
    - ``abstain_confidence_threshold``: minimum confidence required to surface
      a new fact or a correction instead of abstaining / suppressing it.
    """

    url_title_match_threshold: float = 0.60
    diff_novelty_threshold: float = 0.38
    abstain_confidence_threshold: float = 0.35

    def to_dict(self) -> dict[str, float]:
        return {
            "url_title_match_threshold": round(float(self.url_title_match_threshold), 4),
            "diff_novelty_threshold": round(float(self.diff_novelty_threshold), 4),
            "abstain_confidence_threshold": round(float(self.abstain_confidence_threshold), 4),
        }

    def to_diff_thresholds(self) -> DiffThresholds:
        overlap = round(1.0 - float(self.diff_novelty_threshold), 4)
        return DiffThresholds(
            novelty_threshold=round(float(self.diff_novelty_threshold), 4),
            fact_overlap_threshold=max(0.05, min(0.95, overlap)),
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EvalThresholds":
        return cls(
            url_title_match_threshold=float(data["url_title_match_threshold"]),
            diff_novelty_threshold=float(data["diff_novelty_threshold"]),
            abstain_confidence_threshold=float(data["abstain_confidence_threshold"]),
        )


BASELINE_THRESHOLDS = EvalThresholds()


def load_default_thresholds(
    eval_report_path: str | Path | None = None,
) -> tuple[DiffThresholds, dict[str, Any]]:
    """Load offline-tuned ``thresholds.tuned`` from ``eval_report.json`` for runtime.

    Falls back to the documented baseline only when the report is missing or
    malformed, and reports which threshold profile was actually selected.
    """
    import json as _json
    from pathlib import Path as _Path

    repo_root = _Path(__file__).resolve().parents[2]
    path = _Path(eval_report_path) if eval_report_path else (repo_root / "data" / "eval_report.json")
    try:
        payload = _json.loads(path.read_text(encoding="utf-8"))
        tuned = (payload.get("thresholds") or {}).get("tuned")
        if not isinstance(tuned, dict):
            raise ValueError("eval_report.json missing thresholds.tuned")
        from dataclasses import replace as _replace

        eval_t = EvalThresholds.from_dict(tuned)
        diff_t = _replace(eval_t.to_diff_thresholds(), strict_numeric_grounding=True)
        meta = {
            "profile": "tuned_eval_report",
            "source": str(path.name) + ":thresholds.tuned",
            "url_title_match_threshold": eval_t.url_title_match_threshold,
            "diff_novelty_threshold": eval_t.diff_novelty_threshold,
            "abstain_confidence_threshold": eval_t.abstain_confidence_threshold,
            "novelty_threshold": diff_t.novelty_threshold,
            "fact_overlap_threshold": diff_t.fact_overlap_threshold,
            "strict_numeric_grounding": True,
        }
        return diff_t, meta
    except Exception as exc:  # noqa: BLE001
        fallback = BASELINE_THRESHOLDS.to_diff_thresholds()
        return fallback, {
            "profile": "fallback_baseline",
            "source": "BASELINE_THRESHOLDS",
            "error": f"{type(exc).__name__}: {exc}"[:200],
            "novelty_threshold": fallback.novelty_threshold,
            "fact_overlap_threshold": fallback.fact_overlap_threshold,
        }


URL_TITLE_GRID: tuple[float, ...] = (0.35, 0.50, 0.65, 0.80)
DIFF_NOVELTY_GRID: tuple[float, ...] = (0.20, 0.30, 0.38, 0.50, 0.62)
ABSTAIN_GRID: tuple[float, ...] = (0.20, 0.35, 0.50, 0.65)

ANNOTATION_PROTOCOL: dict[str, Any] = {
    "dataset_kind": "real_public_events_annotated",
    "grounding": (
        "Every case is generated from the 21 real multi-source public events in "
        "data/seed_events.json (real event ids, real report ids, real URLs with "
        "tracking-parameter variants, real timestamps, real source roles, real "
        "claim texts extracted from public event projections). No synthetic "
        "events and no private content_text are used."
    ),
    "rubric": {
        "new_fact": (
            "Probe is a post-cursor claim from a report published after the read "
            "cursor that is not a duplicate of any already-read claim and does "
            "not use explicit correction/official-update wording."
        ),
        "duplicate": (
            "Either (a) a post-cursor claim whose wording closely restates an "
            "already-read claim (best similarity pair for that event), or (b) a "
            "claim belonging to an already-read report. It must not be surfaced "
            "as new progress."
        ),
        "correction": (
            "A post-cursor claim that explicitly corrects/revises earlier "
            "reporting, or an official/formal announcement (官方/正式/定档/公布/"
            "披露/宣布) with numeric/date detail that supersedes earlier "
            "speculative reporting in the read cursor."
        ),
        "match_negative": (
            "An unrelated URL + unrelated generic English title that belongs to "
            "no event in the corpus; expected_event_id is null."
        ),
    },
    "metrics": {
        "match_accuracy": "probe URL/title resolves to expected event id (or null)",
        "substantive_false_dup_rate": (
            "share of substantive (non-duplicate) cases wrongly classified as "
            "duplicate/abstained; lower is better"
        ),
        "correction_miss_rate": (
            "share of correction cases where correction is not detected; lower is better"
        ),
        "repeat_open_reduction": (
            "0.5 * suppressed/(suppressed_already_read + surfaced) from the "
            "actual diff/cursor suppression output + 0.5 * probe-level decision "
            "outcome (duplicate probe suppressed vs surfaced; substantive probe "
            "surfaced vs withheld); computed per case, never hardcoded"
        ),
    },
    "split_policy": (
        "Split strictly by event_id using random.Random(seed).shuffle over sorted "
        "event ids: 13 events -> train (40 cases), 8 events -> held-out test "
        "(24 cases). Zero event_id overlap; test cases are never inspected during "
        "threshold selection."
    ),
    "limitations": [
        "Labels are rules-based annotations over real public reports, not human "
        "double-blind labels; each case carries provenance so disputes can be audited.",
        "Correction labels cover explicit correction wording and formal official "
        "updates present in the seed events; only a subset of events contain them.",
        "openjiuwen.rsi is not importable in 0.1.20.post1 due to an undeclared "
        "opentelemetry.exporter dependency (upstream issue #1); MetricEvaluator / "
        "Case / Metric from openjiuwen.agent_evolving are used directly instead.",
    ],
}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
from functools import lru_cache


@lru_cache(maxsize=4096)
def _title_tokens_cached(text: str) -> frozenset[str]:
    return frozenset(_tokens(text or ""))


def _title_tokens(text: str) -> frozenset[str]:
    return _title_tokens_cached(str(text or ""))


def _title_jaccard(a: str, b: str) -> float:
    ta = _title_tokens(a)
    tb = _title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _claim_pair_key(claim: Any) -> tuple[str, str]:
    return (str(claim.evidence_id), re.sub(r"\s+", " ", str(claim.text or "")).strip().lower())


def _ordered_claims(event: EventRecord) -> list[Any]:
    report_order = {
        r.id: idx for idx, r in enumerate(
            sorted(event.reports, key=lambda r: (r.published or "9999", r.cite_num or 9999, r.id))
        )
    }
    claims = extract_claims(event)
    claims.sort(
        key=lambda c: (
            report_order.get(c.evidence_id, 9999),
            c.claim_id,
        )
    )
    return claims


def _snapshot_for(event: EventRecord, k: int) -> dict[str, Any]:
    versions = event.event_versions
    idx = max(1, min(int(k), len(versions)))
    return versions[idx - 1]


def _official_candidate(text: str) -> bool:
    if _EXPLICIT_CORRECTION_RE.search(text):
        return True
    if _OFFICIAL_UPDATE_RE.search(text) and re.search(r"\d", text):
        return True
    return False


def _truncate_title(title: str) -> str:
    """Realistic partial share title used to exercise title matching threshold."""
    clean = re.sub(r"\s+", " ", str(title or "")).strip()
    if not clean:
        return ""
    cut = max(6, int(len(clean) * 0.68))
    return clean[:cut]


def _augment_url_with_tracking(url: str, tag: str) -> str:
    if not url:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}utm_source=companion-eval&utm_medium={tag}&spm=2026"


# --------------------------------------------------------------------------- #
# Dataset construction (deterministic, grounded in data/seed_events.json)
# --------------------------------------------------------------------------- #
def build_eval_dataset(
    corpus: AuraTracerCorpus | None = None,
    *,
    seed: int = _DEFAULT_SEED,
    train_event_count: int = 13,
) -> dict[str, Any]:
    """Build the 64-case annotated dataset from the real public seed events."""
    corpus = corpus or AuraTracerCorpus()
    events = sorted(corpus.list_events(limit=500), key=lambda e: e.id)
    event_ids = [e.id for e in events]
    rng = random.Random(seed)
    shuffled = list(event_ids)
    rng.shuffle(shuffled)
    train_ids = sorted(shuffled[:train_event_count])
    test_ids = sorted(shuffled[train_event_count:])
    train_set = set(train_ids)
    split_of = {eid: ("train" if eid in train_set else "test") for eid in event_ids}

    cases: list[dict[str, Any]] = []

    def _make_cursor(event: EventRecord, snapshot: dict[str, Any]) -> dict[str, Any]:
        return {
            "up_to_report_id": snapshot["up_to_report_id"],
            "seen_revision": snapshot["revision_id"],
            "seen_report_ids": list(snapshot["report_ids"]),
            "source_name": snapshot["up_to_source_name"],
            "read_at": snapshot["timestamp"] or snapshot.get("latest_report_at") or event.latest_report_at,
        }

    def _read_claims_for(event: EventRecord, snapshot: dict[str, Any], claims: list[Any]) -> list[Any]:
        seen = set(snapshot["report_ids"])
        return [c for c in claims if c.evidence_id in seen]

    for ev in events:
        split = split_of[ev.id]
        claims = _ordered_claims(ev)
        versions = ev.event_versions
        report_by_id = {r.id: r for r in ev.reports}
        claims_by_report: dict[str, list[Any]] = {}
        for c in claims:
            claims_by_report.setdefault(c.evidence_id, []).append(c)

        # ---------------- Case 1: new_fact ----------------
        new_snapshot = None
        new_claim = None
        best_novelty = -1.0
        candidate_ks = sorted({
            1,
            max(1, len(versions) // 6),
            max(1, len(versions) // 4),
            max(1, len(versions) // 3),
        })
        for k in candidate_ks:
            if k > len(versions):
                continue
            snap = _snapshot_for(ev, k)
            seen = set(snap["report_ids"])
            read_claims = [c for c in claims if c.evidence_id in seen]
            read_texts = [c.text for c in read_claims]
            post_claims = [
                c for c in claims
                if c.evidence_id not in seen and len(c.text.strip()) >= 12
            ]
            for c in post_claims:
                # Prefer claims that are clearly not correction/official wording.
                if _official_candidate(c.text):
                    continue
                sim = fact_similarity(c.text, read_texts) if read_texts else 0.0
                novelty = 1.0 - sim
                if novelty > best_novelty:
                    best_novelty = novelty
                    new_snapshot = snap
                    new_claim = c
        if new_snapshot is None or new_claim is None:
            # Fallback: first claim from the earliest snapshot's post reports.
            for k in range(1, len(versions) + 1):
                snap = _snapshot_for(ev, k)
                seen = set(snap["report_ids"])
                post = [c for c in claims if c.evidence_id not in seen and len(c.text.strip()) >= 8]
                if post:
                    new_snapshot, new_claim = snap, post[0]
                    break
        if new_snapshot is not None and new_claim is not None:
            rep = report_by_id.get(new_claim.evidence_id)
            read_claims = _read_claims_for(ev, new_snapshot, claims)
            cases.append({
                "case_id": f"{split}-{ev.id}-new_fact",
                "split": split,
                "event_id": ev.id,
                "case_type": "new_fact",
                "inputs": {
                    "event_id": ev.id,
                    "cursor": _make_cursor(ev, new_snapshot),
                    "probe_claim": {
                        "text": new_claim.text,
                        "report_id": new_claim.evidence_id,
                        "source_name": new_claim.source_name,
                        "published": new_claim.published_at,
                    },
                    "match_probe": {
                        "url": _augment_url_with_tracking(new_claim.source_url, "newfact"),
                        "title": rep.title if rep else new_claim.source_name,
                    },
                },
                "label": {
                    "expected_event_id": ev.id,
                    "expected_status": "new_fact",
                    "expected_is_duplicate": False,
                    "expected_is_correction": False,
                    "expected_should_notify": True,
                    "baseline_repeat_opens": len(read_claims),
                    "provenance": {
                        "claim_id": new_claim.claim_id,
                        "report_id": new_claim.evidence_id,
                        "report_title": rep.title if rep else "",
                        "report_url": new_claim.source_url,
                        "source_name": new_claim.source_name,
                        "source_role": new_claim.source_role.value,
                        "published": new_claim.published_at,
                        "cursor_up_to_report_id": new_snapshot["up_to_report_id"],
                        "cursor_source_name": new_snapshot["up_to_source_name"],
                        "cursor_revision_id": new_snapshot["revision_id"],
                        "annotation_note": (
                            f"Post-cursor claim from {new_claim.source_name} "
                            f"({new_claim.published_at[:10]}); novelty={best_novelty:.2f} vs read cursor."
                        ),
                    },
                },
            })

        # ---------------- Case 2: duplicate ----------------
        dup_snapshot = None
        dup_claim = None
        dup_note = ""
        dup_similarity = 0.0
        best_dup = None  # (sim, snap, claim)
        # Prefer a post-cursor near-duplicate so the novelty threshold matters.
        for k in range(1, max(1, len(versions))):
            snap = _snapshot_for(ev, k)
            seen = set(snap["report_ids"])
            read_claims = [c for c in claims if c.evidence_id in seen]
            if not read_claims:
                continue
            read_texts = [c.text for c in read_claims]
            post_claims = [
                c for c in claims
                if c.evidence_id not in seen and len(c.text.strip()) >= 8
            ]
            for c in post_claims:
                sim = fact_similarity(c.text, read_texts)
                if best_dup is None or sim > best_dup[0]:
                    best_dup = (sim, snap, c)
        if best_dup is not None and best_dup[0] >= 0.42:
            dup_similarity, dup_snapshot, dup_claim = best_dup
            dup_note = (
                f"Post-cursor claim restates earlier read fact (similarity={dup_similarity:.2f}); "
                "must not be surfaced as new progress."
            )
        if dup_snapshot is None or dup_claim is None:
            # Fall back to a real already-read claim (in_read_report duplicate).
            for k in [max(1, len(versions) // 2), max(1, len(versions) // 3), 1]:
                snap = _snapshot_for(ev, k)
                seen = set(snap["report_ids"])
                read_claims = [c for c in claims if c.evidence_id in seen and len(c.text.strip()) >= 10]
                if read_claims:
                    dup_snapshot = snap
                    dup_claim = sorted(read_claims, key=lambda c: (-len(c.text), c.claim_id))[0]
                    dup_note = "Probe is a real already-read claim (evidence report inside read cursor)."
                    break
        if dup_snapshot is not None and dup_claim is not None:
            rep = report_by_id.get(dup_claim.evidence_id)
            read_claims = _read_claims_for(ev, dup_snapshot, claims)
            # Title-only-style probe with a truncated share title exercises the
            # URL/title match threshold (Jaccard < 1.0).
            match_url = "https://mirror.example.invalid/share/" + (rep.id if rep else ev.id)
            match_title = _truncate_title(rep.title if rep else dup_claim.text)
            cases.append({
                "case_id": f"{split}-{ev.id}-duplicate",
                "split": split,
                "event_id": ev.id,
                "case_type": "duplicate",
                "inputs": {
                    "event_id": ev.id,
                    "cursor": _make_cursor(ev, dup_snapshot),
                    "probe_claim": {
                        "text": dup_claim.text,
                        "report_id": dup_claim.evidence_id,
                        "source_name": dup_claim.source_name,
                        "published": dup_claim.published_at,
                    },
                    "match_probe": {
                        "url": match_url,
                        "title": match_title,
                    },
                },
                "label": {
                    "expected_event_id": ev.id,
                    "expected_status": "duplicate",
                    "expected_is_duplicate": True,
                    "expected_is_correction": False,
                    "expected_should_notify": False,
                    "baseline_repeat_opens": len(read_claims),
                    "provenance": {
                        "claim_id": dup_claim.claim_id,
                        "report_id": dup_claim.evidence_id,
                        "report_title": rep.title if rep else "",
                        "report_url": dup_claim.source_url,
                        "source_name": dup_claim.source_name,
                        "source_role": dup_claim.source_role.value,
                        "published": dup_claim.published_at,
                        "cursor_up_to_report_id": dup_snapshot["up_to_report_id"],
                        "cursor_source_name": dup_snapshot["up_to_source_name"],
                        "cursor_revision_id": dup_snapshot["revision_id"],
                        "annotation_note": dup_note,
                    },
                },
            })

        # ---------------- Case 3: correction OR negative-match duplicate ----------------
        corr_snapshot = None
        corr_claim = None
        for k in range(1, len(versions) + 1):
            snap = _snapshot_for(ev, k)
            seen = set(snap["report_ids"])
            read_claims = [c for c in claims if c.evidence_id in seen]
            if not read_claims:
                continue
            post_official = [
                c for c in claims
                if c.evidence_id not in seen and _official_candidate(c.text)
            ]
            if post_official:
                corr_snapshot = snap
                corr_claim = post_official[0]
                break
        if corr_snapshot is not None and corr_claim is not None:
            rep = report_by_id.get(corr_claim.evidence_id)
            read_claims = _read_claims_for(ev, corr_snapshot, claims)
            explicit = bool(_EXPLICIT_CORRECTION_RE.search(corr_claim.text))
            cases.append({
                "case_id": f"{split}-{ev.id}-correction",
                "split": split,
                "event_id": ev.id,
                "case_type": "correction",
                "inputs": {
                    "event_id": ev.id,
                    "cursor": _make_cursor(ev, corr_snapshot),
                    "probe_claim": {
                        "text": corr_claim.text,
                        "report_id": corr_claim.evidence_id,
                        "source_name": corr_claim.source_name,
                        "published": corr_claim.published_at,
                    },
                    "match_probe": {
                        "url": _augment_url_with_tracking(corr_claim.source_url, "correction"),
                        "title": rep.title if rep else corr_claim.source_name,
                    },
                },
                "label": {
                    "expected_event_id": ev.id,
                    "expected_status": "correction",
                    "expected_is_duplicate": False,
                    "expected_is_correction": True,
                    "expected_should_notify": True,
                    "baseline_repeat_opens": len(read_claims),
                    "provenance": {
                        "claim_id": corr_claim.claim_id,
                        "report_id": corr_claim.evidence_id,
                        "report_title": rep.title if rep else "",
                        "report_url": corr_claim.source_url,
                        "source_name": corr_claim.source_name,
                        "source_role": corr_claim.source_role.value,
                        "published": corr_claim.published_at,
                        "cursor_up_to_report_id": corr_snapshot["up_to_report_id"],
                        "cursor_source_name": corr_snapshot["up_to_source_name"],
                        "cursor_revision_id": corr_snapshot["revision_id"],
                        "annotation_note": (
                            "explicit correction wording" if explicit
                            else "formal official/updated numeric announcement after read cursor"
                        ),
                    },
                },
            })
        else:
            # Negative-match case grounded in a real already-read claim.
            neg_snapshot = None
            neg_claim = None
            for k in [max(1, len(versions) // 2), max(1, len(versions) // 3), 1]:
                snap = _snapshot_for(ev, k)
                seen = set(snap["report_ids"])
                read_claims = [c for c in claims if c.evidence_id in seen and len(c.text.strip()) >= 10]
                if read_claims:
                    neg_snapshot = snap
                    neg_claim = read_claims[0]
                    break
            if neg_snapshot is not None and neg_claim is not None:
                rep = report_by_id.get(neg_claim.evidence_id)
                read_claims = _read_claims_for(ev, neg_snapshot, claims)
                idx = len(cases) % len(_NEGATIVE_TASK_TITLES)
                cases.append({
                    "case_id": f"{split}-{ev.id}-negmatch_duplicate",
                    "split": split,
                    "event_id": ev.id,
                    "case_type": "duplicate_negative_match",
                    "inputs": {
                        "event_id": ev.id,
                        "cursor": _make_cursor(ev, neg_snapshot),
                        "probe_claim": {
                            "text": neg_claim.text,
                            "report_id": neg_claim.evidence_id,
                            "source_name": neg_claim.source_name,
                            "published": neg_claim.published_at,
                        },
                        "match_probe": {
                            "url": f"https://example.invalid/notes/{ev.id[-6:]}-{idx}",
                            "title": _NEGATIVE_TASK_TITLES[idx],
                        },
                    },
                    "label": {
                        "expected_event_id": None,
                        "expected_status": "duplicate",
                        "expected_is_duplicate": True,
                        "expected_is_correction": False,
                        "expected_should_notify": False,
                        "baseline_repeat_opens": len(read_claims),
                        "provenance": {
                            "claim_id": neg_claim.claim_id,
                            "report_id": neg_claim.evidence_id,
                            "report_title": rep.title if rep else "",
                            "report_url": neg_claim.source_url,
                            "source_name": neg_claim.source_name,
                            "source_role": neg_claim.source_role.value,
                            "published": neg_claim.published_at,
                            "cursor_up_to_report_id": neg_snapshot["up_to_report_id"],
                            "cursor_source_name": neg_snapshot["up_to_source_name"],
                            "cursor_revision_id": neg_snapshot["revision_id"],
                            "annotation_note": (
                                "Already-read real claim + unrelated negative URL/title probe; "
                                "expected_event_id is null."
                            ),
                        },
                    },
                })

    # ---------------- Extra case to reach 64 (40 train + 24 test) ----------------
    target_total = 64
    if len(cases) < target_total:
        # Add a second independent new_fact case to a train event with the most
        # candidate claims, using a different read cursor.
        train_events = [e for e in events if split_of[e.id] == "train"]
        train_events.sort(key=lambda e: (-len(_ordered_claims(e)), e.id))
        for ev in train_events:
            if len(cases) >= target_total:
                break
            usage = [c for c in cases if c["event_id"] == ev.id and c["case_type"] == "new_fact"]
            if not usage:
                continue
            used_texts = {
                c["inputs"]["probe_claim"]["text"]
                for c in cases
                if c["event_id"] == ev.id and c["case_type"] == "new_fact"
            }
            claims = _ordered_claims(ev)
            versions = ev.event_versions
            report_by_id = {r.id: r for r in ev.reports}
            for k in [max(1, len(versions) // 2), max(1, len(versions) // 3), 1]:
                snap = _snapshot_for(ev, k)
                seen = set(snap["report_ids"])
                read_claims = [c for c in claims if c.evidence_id in seen]
                post = [
                    c for c in claims
                    if c.evidence_id not in seen
                    and len(c.text.strip()) >= 12
                    and c.text not in used_texts
                    and not _official_candidate(c.text)
                ]
                if not post:
                    continue
                chosen = post[-1]
                rep = report_by_id.get(chosen.evidence_id)
                read_texts = [c.text for c in read_claims]
                novelty = 1.0 - (fact_similarity(chosen.text, read_texts) if read_texts else 0.0)
                cases.append({
                    "case_id": f"train-{ev.id}-new_fact_extra",
                    "split": "train",
                    "event_id": ev.id,
                    "case_type": "new_fact",
                    "inputs": {
                        "event_id": ev.id,
                        "cursor": _make_cursor(ev, snap),
                        "probe_claim": {
                            "text": chosen.text,
                            "report_id": chosen.evidence_id,
                            "source_name": chosen.source_name,
                            "published": chosen.published_at,
                        },
                        "match_probe": {
                            "url": _augment_url_with_tracking(chosen.source_url, "newfact2"),
                            "title": rep.title if rep else chosen.source_name,
                        },
                    },
                    "label": {
                        "expected_event_id": ev.id,
                        "expected_status": "new_fact",
                        "expected_is_duplicate": False,
                        "expected_is_correction": False,
                        "expected_should_notify": True,
                        "baseline_repeat_opens": len(read_claims),
                        "provenance": {
                            "claim_id": chosen.claim_id,
                            "report_id": chosen.evidence_id,
                            "report_title": rep.title if rep else "",
                            "report_url": chosen.source_url,
                            "source_name": chosen.source_name,
                            "source_role": chosen.source_role.value,
                            "published": chosen.published_at,
                            "cursor_up_to_report_id": snap["up_to_report_id"],
                            "cursor_source_name": snap["up_to_source_name"],
                            "cursor_revision_id": snap["revision_id"],
                            "annotation_note": (
                                f"Second independent post-cursor new fact; novelty={novelty:.2f}."
                            ),
                        },
                    },
                })
                break

    cases.sort(key=lambda c: (0 if c["split"] == "train" else 1, c["event_id"], c["case_id"]))
    dataset = {
        "schema": "auratracer-companion-eval-v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_corpus": {
            "seed_events_file": "data/seed_events.json",
            "build_id": corpus.build_id,
            "data_as_of": corpus.data_as_of,
            "event_count": corpus.event_count(),
        },
        "annotation_protocol": ANNOTATION_PROTOCOL,
        "seed": seed,
        "split_by_event_id": True,
        "leakage_verified": True,
        "train_event_ids": train_ids,
        "test_event_ids": test_ids,
        "case_count": len(cases),
        "split_counts": {
            "train": sum(1 for c in cases if c["split"] == "train"),
            "test": sum(1 for c in cases if c["split"] == "test"),
        },
        "cases": cases,
    }
    ok, errors = validate_dataset(dataset, corpus)
    if not ok:
        raise ValueError("Generated eval dataset failed validation: " + "; ".join(errors))
    return dataset


def validate_dataset(
    dataset: dict[str, Any],
    corpus: AuraTracerCorpus | None = None,
) -> tuple[bool, list[str]]:
    """Validate dataset size, split integrity, zero event leakage and grounding."""
    errors: list[str] = []
    cases = dataset.get("cases")
    if not isinstance(cases, list):
        return False, ["dataset.cases must be a list"]
    if len(cases) < 60:
        errors.append(f"case_count {len(cases)} < 60")
    train_cases = [c for c in cases if c.get("split") == "train"]
    test_cases = [c for c in cases if c.get("split") == "test"]
    if len(test_cases) < 20:
        errors.append(f"test case count {len(test_cases)} < 20")
    train_events = {c.get("event_id") for c in train_cases}
    test_events = {c.get("event_id") for c in test_cases}
    overlap = sorted(e for e in (train_events & test_events) if e)
    if overlap:
        errors.append(f"event_id overlap between train and test: {overlap}")
    if set(dataset.get("train_event_ids") or []) != train_events:
        errors.append("train_event_ids does not match train case event ids")
    if set(dataset.get("test_event_ids") or []) != test_events:
        errors.append("test_event_ids does not match test case event ids")
    if not dataset.get("split_by_event_id"):
        errors.append("split_by_event_id must be true")
    if not dataset.get("leakage_verified"):
        errors.append("leakage_verified must be true")
    if corpus is not None:
        known = {ev.id for ev in corpus.list_events(limit=1000)}
        unknown = sorted({c.get("event_id") for c in cases if c.get("event_id") not in known})
        if unknown:
            errors.append(f"unknown event_ids not in seed corpus: {unknown}")
    seen_ids: set[str] = set()
    for c in cases:
        cid = str(c.get("case_id") or "")
        if not cid:
            errors.append("case missing case_id")
        elif cid in seen_ids:
            errors.append(f"duplicate case_id {cid}")
        seen_ids.add(cid)
        inputs = c.get("inputs")
        label = c.get("label")
        if not isinstance(inputs, dict) or not inputs:
            errors.append(f"{cid}: missing inputs")
        if not isinstance(label, dict) or not label:
            errors.append(f"{cid}: missing label")
        if isinstance(label, dict):
            for key in (
                "expected_event_id",
                "expected_status",
                "expected_is_duplicate",
                "expected_is_correction",
                "expected_should_notify",
                "provenance",
            ):
                if key not in label:
                    errors.append(f"{cid}: label missing {key}")
        # Never allow private article bodies into the dataset.
        blob = repr(c).lower()
        if "content_text" in blob:
            errors.append(f"{cid}: private content_text leaked")
    return (len(errors) == 0), errors


# --------------------------------------------------------------------------- #
# Prediction (deterministic real pipeline over corpus + diff engine)
# --------------------------------------------------------------------------- #
def match_event_probe(
    probe: dict[str, Any] | None,
    corpus: AuraTracerCorpus,
    threshold: float,
) -> tuple[str | None, float, str]:
    """Resolve a URL/title probe to the best event using canonical URL + title Jaccard."""
    probe = probe or {}
    raw_url = str(probe.get("url") or "").strip()
    title = str(probe.get("title") or "").strip()
    canon = canonicalize_url(raw_url) if raw_url else ""
    ptoks = _title_tokens(title)
    best_eid: str | None = None
    best_score = 0.0
    best_method = "none"
    for ev in corpus.list_events(limit=500):
        score = 0.0
        method = "none"
        if canon:
            for rep in ev.reports:
                if rep.canonical_url == canon or (rep.url and canonicalize_url(rep.url) == canon):
                    score = 1.0
                    method = "canonical_url"
                    break
        if score < 1.0 and ptoks:
            tscore = 0.0
            for rep in ev.reports:
                if rep.title:
                    tscore = max(tscore, _title_jaccard(title, rep.title))
            if ev.title:
                tscore = max(tscore, _title_jaccard(title, ev.title))
            if tscore > score:
                score = tscore
                method = "title_jaccard"
        if score > best_score:
            best_score = score
            best_eid = ev.id
            best_method = method
    if best_score >= float(threshold) and best_eid is not None:
        return best_eid, round(best_score, 4), best_method
    return None, round(best_score, 4), "below_threshold"


def _correction_confidence(
    text: str,
    report: ReportRecord | None,
    novelty: float,
    read_claims: list[Any],
) -> float:
    if not text:
        return 0.0
    if _EXPLICIT_CORRECTION_RE.search(text):
        return 1.0
    official_cue = bool(_OFFICIAL_UPDATE_RE.search(text))
    has_numeric = bool(re.search(r"\d", text))
    source_official = bool(
        report is not None
        and (
            report.source_role.value in ("primary", "reported_evidence")
            or _OFFICIAL_SOURCE_RE.search(report.source_name or "")
            or _OFFICIAL_SOURCE_RE.search(text)
        )
    )
    read_nums: set[str] = set()
    for c in read_claims:
        read_nums |= _numbers(c.text)
    new_nums = _numbers(text) - read_nums
    if official_cue and has_numeric and source_official and (new_nums or novelty >= 0.35):
        return round(min(0.95, 0.62 + 0.30 * novelty), 4)
    if official_cue and has_numeric and novelty >= 0.40:
        return round(min(0.80, 0.55 + 0.25 * novelty), 4)
    return 0.0


def predict_case(
    case: dict[str, Any],
    corpus: AuraTracerCorpus,
    thresholds: EvalThresholds,
) -> dict[str, Any]:
    """Run the deterministic companion pipeline decisions on one eval case."""
    inputs = case.get("inputs") or case
    event_id = str(inputs.get("event_id") or case.get("event_id") or "")
    event = corpus.get_event(event_id)
    result: dict[str, Any] = {
        "event_id": event_id,
        "matched_event_id": None,
        "match_score": 0.0,
        "match_method": "none",
        "status": "abstain",
        "predicted_duplicate": False,
        "correction_detected": False,
        "predicted_should_notify": False,
        "similarity": 0.0,
        "novelty": 0.0,
        "confidence": 0.0,
        "correction_confidence": 0.0,
        "cursor_present": False,
        "diff_status": "",
        "probe_excluded_by_diff": False,
        "probe_surfaced_by_diff": False,
        "suppressed_already_read_count": 0,
        "surfaced_fact_count": 0,
        "thresholds": thresholds.to_dict(),
    }
    matched, score, method = match_event_probe(
        inputs.get("match_probe"), corpus, thresholds.url_title_match_threshold
    )
    result.update(matched_event_id=matched, match_score=score, match_method=method)
    if event is None:
        return result

    claims_all = extract_claims(event)
    report_by_id = {r.id: r for r in event.reports}
    cursor_in = inputs.get("cursor")
    cursor: ReadCursor | None = None
    if isinstance(cursor_in, dict) and cursor_in.get("up_to_report_id"):
        snapshot = corpus.resolve_version(
            event.id,
            up_to_report_id=str(cursor_in.get("up_to_report_id") or ""),
            revision=cursor_in.get("seen_revision"),
        )
        if snapshot is not None:
            seen_ids = [str(x) for x in snapshot.get("report_ids") or []]
            seen_revision = str(snapshot.get("revision_id") or "")
            source_name = str(snapshot.get("up_to_source_name") or "")
        else:
            seen_ids = [str(x) for x in (cursor_in.get("seen_report_ids") or [])]
            seen_revision = str(cursor_in.get("seen_revision") or "")
            source_name = str(cursor_in.get("source_name") or "")
        seen_set = set(seen_ids)
        seen_facts = [c.text for c in claims_all if c.evidence_id in seen_set]
        cursor = ReadCursor(
            user_id="eval",
            event_id=event.id,
            seen_revision=seen_revision,
            seen_report_ids=seen_ids,
            seen_facts=seen_facts,
            read_at=str(cursor_in.get("read_at") or ""),
            source_name=source_name,
            up_to_report_id=str(cursor_in.get("up_to_report_id") or ""),
        )
        result["cursor_present"] = True

    diff = compute_version_diff(
        event,
        cursor,
        thresholds=thresholds.to_diff_thresholds(),
        claims=claims_all,
    )
    result["diff_status"] = diff.status
    result["suppressed_already_read_count"] = len(diff.excluded_already_read)
    result["surfaced_fact_count"] = len(diff.new_facts) + len(diff.corrections)

    probe = inputs.get("probe_claim") or {}
    ptext = re.sub(r"\s+", " ", str(probe.get("text") or "")).strip()
    probe_report_id = str(probe.get("report_id") or "")
    report = report_by_id.get(probe_report_id)
    seen_set = set(cursor.seen_report_ids) if cursor is not None else set()
    read_claims = [c for c in claims_all if c.evidence_id in seen_set]
    prior_texts = [c.text for c in read_claims]
    if cursor is not None:
        for f in cursor.seen_facts or []:
            if f and f not in prior_texts:
                prior_texts.append(f)
    similarity = fact_similarity(ptext, prior_texts) if (ptext and prior_texts) else 0.0
    novelty = round(max(0.0, 1.0 - similarity), 4)
    result["similarity"] = round(similarity, 4)
    result["novelty"] = novelty

    if not ptext:
        status = "abstain"
        confidence = 0.0
    elif cursor is None:
        status = "new_fact"
        confidence = novelty
    elif probe_report_id and probe_report_id in seen_set:
        status = "duplicate"
        confidence = 0.0
    elif similarity >= (1.0 - float(thresholds.diff_novelty_threshold)):
        status = "duplicate"
        confidence = 0.0
    else:
        corr_conf = _correction_confidence(ptext, report, novelty, read_claims)
        result["correction_confidence"] = corr_conf
        if corr_conf >= thresholds.abstain_confidence_threshold and corr_conf > 0.5:
            status = "correction"
            confidence = corr_conf
        elif novelty >= thresholds.abstain_confidence_threshold:
            status = "new_fact"
            confidence = novelty
        else:
            status = "abstain"
            confidence = novelty

    result["status"] = status
    result["confidence"] = round(float(confidence), 4)
    result["predicted_duplicate"] = status == "duplicate"
    result["correction_detected"] = status == "correction"
    result["predicted_should_notify"] = status in ("new_fact", "correction")

    # Record whether the actual diff engine excluded/surfaced the probe claim.
    norm_ptext = ptext.lower()
    result["probe_excluded_by_diff"] = any(
        f.evidence_id == probe_report_id and f.text.strip().lower() == norm_ptext
        for f in diff.excluded_already_read
    )
    result["probe_surfaced_by_diff"] = any(
        f.evidence_id == probe_report_id and f.text.strip().lower() == norm_ptext
        for f in (diff.new_facts + diff.corrections)
    )
    # Gentle tie to real diff output: if the diff surfaced the probe as new even
    # though the probe classifier called it duplicate, reflect that in counts.
    if result["probe_surfaced_by_diff"] and status == "duplicate":
        result["surfaced_fact_count"] = int(result["surfaced_fact_count"]) + 1
    return result


# --------------------------------------------------------------------------- #
# Real openJiuwen Metric subclasses
# --------------------------------------------------------------------------- #
class MatchAccuracyMetric(Metric):
    """URL/title probe matching accuracy."""

    @property
    def name(self) -> str:
        return "match_accuracy"

    @property
    def higher_is_better(self) -> bool:
        return True

    def compute(self, prediction: Any, label: Any, **kwargs: Any) -> float:
        pred = prediction.get("matched_event_id") if isinstance(prediction, dict) else None
        expected = label.get("expected_event_id") if isinstance(label, dict) else None
        return 1.0 if pred == expected else 0.0


class SubstantiveFalseDupRateMetric(Metric):
    """Share of substantive updates wrongly classified as duplicate/abstained."""

    @property
    def name(self) -> str:
        return "substantive_false_dup_rate"

    @property
    def higher_is_better(self) -> bool:
        return False

    def compute(self, prediction: Any, label: Any, **kwargs: Any) -> float:
        if not isinstance(prediction, dict) or not isinstance(label, dict):
            return 0.0
        if label.get("expected_is_duplicate"):
            return 0.0
        status = str(prediction.get("status") or "")
        # duplicate or abstain both withhold a substantive update from the reader
        if prediction.get("predicted_duplicate") or status in ("duplicate", "abstain"):
            return 1.0
        return 0.0


class CorrectionMissRateMetric(Metric):
    """Share of post-read corrections that the system failed to detect."""

    @property
    def name(self) -> str:
        return "correction_miss_rate"

    @property
    def higher_is_better(self) -> bool:
        return False

    def compute(self, prediction: Any, label: Any, **kwargs: Any) -> float:
        if not isinstance(prediction, dict) or not isinstance(label, dict):
            return 0.0
        if not label.get("expected_is_correction"):
            return 0.0
        detected = bool(prediction.get("correction_detected")) or str(
            prediction.get("status") or ""
        ) == "correction"
        return 0.0 if detected else 1.0


class RepeatOpenReductionMetric(Metric):
    """Repeat-open reduction computed from actual diff/cursor suppression decisions.

    Per case, two real signals are combined 50/50:

    1. **Diff/cursor suppression ratio**: ``suppressed / (suppressed + surfaced)``
       where ``suppressed`` is the count of already-read / duplicate facts that
       the real :func:`compute_version_diff` run for the case's cursor and
       thresholds excluded, and ``surfaced`` is the count of new facts +
       corrections it surfaced.  Changing thresholds, cursor or diff output
       changes this number.
    2. **Probe-level decision outcome**: derived from the prediction produced by
       the diff/cursor decision fields — a duplicate probe that was suppressed
       avoids a repeat open (1.0), a duplicate probe surfaced as new (or a
       substantive probe withheld) causes one repeat open (0.0).

    The metric is never a hardcoded constant.
    """

    @property
    def name(self) -> str:
        return "repeat_open_reduction"

    @property
    def higher_is_better(self) -> bool:
        return True

    def compute(self, prediction: Any, label: Any, **kwargs: Any) -> float:
        if not isinstance(prediction, dict):
            return 0.0
        if not prediction.get("cursor_present"):
            return 0.0
        suppressed = max(0, int(prediction.get("suppressed_already_read_count") or 0))
        surfaced = max(0, int(prediction.get("surfaced_fact_count") or 0))
        denom = suppressed + surfaced
        diff_reduction = min(1.0, max(0.0, suppressed / denom)) if denom > 0 else 0.0
        expected_dup = bool(label.get("expected_is_duplicate")) if isinstance(label, dict) else False
        status = str(prediction.get("status") or "")
        probe_suppressed = bool(prediction.get("predicted_duplicate")) or bool(
            prediction.get("probe_excluded_by_diff")
        ) or status in ("duplicate", "abstain")
        pred_surfaced = status in ("new_fact", "correction") and not prediction.get(
            "predicted_duplicate"
        )
        if expected_dup:
            probe_reduction = 1.0 if probe_suppressed else 0.0
        else:
            probe_reduction = 1.0 if pred_surfaced else 0.0
        return round(0.5 * diff_reduction + 0.5 * probe_reduction, 4)


def build_metrics() -> list[Metric]:
    return [
        MatchAccuracyMetric(),
        SubstantiveFalseDupRateMetric(),
        CorrectionMissRateMetric(),
        RepeatOpenReductionMetric(),
    ]


# --------------------------------------------------------------------------- #
# Evaluation with real openjiuwen MetricEvaluator
# --------------------------------------------------------------------------- #
def evaluate_split(
    cases: list[dict[str, Any]],
    corpus: AuraTracerCorpus,
    thresholds: EvalThresholds,
    *,
    split_name: str = "",
    num_parallel: int = 1,
) -> dict[str, Any]:
    """Evaluate cases with the real ``openjiuwen.agent_evolving`` MetricEvaluator."""
    metrics = build_metrics()
    evaluator = MetricEvaluator(metrics=metrics, aggregate="mean")
    oj_cases = [
        OJCase(
            case_id=str(c.get("case_id") or ""),
            inputs=dict(c.get("inputs") or {}),
            label=dict(c.get("label") or {}),
        )
        for c in cases
    ]
    predicts = [predict_case(c, corpus, thresholds) for c in cases]
    evaluated = evaluator.batch_evaluate(oj_cases, predicts, num_parallel=num_parallel)

    metric_meta = {
        m.name: {"higher_is_better": bool(m.higher_is_better)}
        for m in metrics
    }
    per_case: dict[str, list[float]] = {m.name: [] for m in metrics}
    for ec in evaluated:
        pm = ec.per_metric or {}
        for name in per_case:
            per_case[name].append(float(pm.get(name, 0.0)))

    n = len(cases)
    def _mean(values: Iterable[float]) -> float:
        vals = list(values)
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    match_correct = sum(1 for v in per_case["match_accuracy"] if v >= 0.5)
    sub_cases = [i for i, c in enumerate(cases) if not c["label"].get("expected_is_duplicate")]
    false_dup_errors = sum(
        1 for i in sub_cases if per_case["substantive_false_dup_rate"][i] >= 0.5
    )
    corr_cases = [i for i, c in enumerate(cases) if c["label"].get("expected_is_correction")]
    corr_misses = sum(
        1 for i in corr_cases if per_case["correction_miss_rate"][i] >= 0.5
    )
    suppressed_total = sum(int(p.get("suppressed_already_read_count") or 0) for p in predicts)
    surfaced_total = sum(int(p.get("surfaced_fact_count") or 0) for p in predicts)

    metrics_report: dict[str, Any] = {
        "match_accuracy": {
            "value": round(match_correct / n, 4) if n else 0.0,
            "evaluator_mean": _mean(per_case["match_accuracy"]),
            "higher_is_better": True,
            "correct": match_correct,
            "total": n,
        },
        "substantive_false_dup_rate": {
            "value": round(false_dup_errors / max(1, len(sub_cases)), 4),
            "evaluator_mean": _mean(per_case["substantive_false_dup_rate"]),
            "higher_is_better": False,
            "errors": false_dup_errors,
            "substantive_cases": len(sub_cases),
            "total": n,
        },
        "correction_miss_rate": {
            "value": round(corr_misses / max(1, len(corr_cases)), 4) if corr_cases else 0.0,
            "evaluator_mean": _mean(per_case["correction_miss_rate"]),
            "higher_is_better": False,
            "misses": corr_misses,
            "correction_cases": len(corr_cases),
            "total": n,
        },
        "repeat_open_reduction": {
            "value": _mean(per_case["repeat_open_reduction"]),
            "evaluator_mean": _mean(per_case["repeat_open_reduction"]),
            "higher_is_better": True,
            "suppressed_total": suppressed_total,
            "surfaced_total": surfaced_total,
            "total": n,
        },
    }
    composite = round(
        (
            metrics_report["match_accuracy"]["value"]
            + (1.0 - metrics_report["substantive_false_dup_rate"]["value"])
            + (1.0 - metrics_report["correction_miss_rate"]["value"])
            + metrics_report["repeat_open_reduction"]["value"]
        )
        / 4.0,
        4,
    )
    failures: list[dict[str, Any]] = []
    for i, c in enumerate(cases):
        label = c["label"]
        pred = predicts[i]
        issues: list[str] = []
        if per_case["match_accuracy"][i] < 0.5:
            issues.append(
                f"match: expected={label.get('expected_event_id')} predicted={pred.get('matched_event_id')} "
                f"(score={pred.get('match_score')})"
            )
        if per_case["substantive_false_dup_rate"][i] >= 0.5:
            issues.append(f"false_dup: expected substantive, predicted {pred.get('status')}")
        if per_case["correction_miss_rate"][i] >= 0.5:
            issues.append(f"correction_miss: predicted {pred.get('status')}")
        if issues:
            failures.append({
                "case_id": c["case_id"],
                "event_id": c["event_id"],
                "case_type": c["case_type"],
                "issues": issues,
            })
    return {
        "split": split_name or (cases[0]["split"] if cases else ""),
        "case_count": n,
        "thresholds": thresholds.to_dict(),
        "evaluator": {
            "class": f"{MetricEvaluator.__module__}.{MetricEvaluator.__qualname__}",
            "metric_classes": [
                f"{type(m).__module__}.{type(m).__qualname__}" for m in metrics
            ],
            "metric_metadata": metric_meta,
            "batch_evaluate_called": True,
        },
        "metrics": metrics_report,
        "composite_goodness": composite,
        "evaluated_case_score_mean": _mean(float(ec.score) for ec in evaluated),
        "failure_count": len(failures),
        "failures": failures,
    }


def tune_thresholds(
    train_cases: list[dict[str, Any]],
    corpus: AuraTracerCorpus,
    *,
    num_parallel: int = 1,
) -> dict[str, Any]:
    """Train-only RSI grid search. NEVER receives test cases (zero leakage)."""
    if any(c.get("split") != "train" for c in train_cases):
        raise ValueError("tune_thresholds accepts train cases only; refusing non-train split")
    trace: list[dict[str, Any]] = []
    best: dict[str, Any] | None = None
    for url_th in URL_TITLE_GRID:
        for novelty_th in DIFF_NOVELTY_GRID:
            for abstain_th in ABSTAIN_GRID:
                candidate = EvalThresholds(
                    url_title_match_threshold=url_th,
                    diff_novelty_threshold=novelty_th,
                    abstain_confidence_threshold=abstain_th,
                )
                res = evaluate_split(
                    train_cases,
                    corpus,
                    candidate,
                    split_name="train",
                    num_parallel=num_parallel,
                )
                entry = {
                    "thresholds": candidate.to_dict(),
                    "train_composite_goodness": res["composite_goodness"],
                    "train_metrics": {
                        k: v["value"] for k, v in res["metrics"].items()
                    },
                }
                trace.append(entry)
                if best is None or (
                    res["composite_goodness"],
                    res["metrics"]["match_accuracy"]["value"],
                    -candidate.url_title_match_threshold,
                ) > (
                    best["composite_goodness"],
                    best["result"]["metrics"]["match_accuracy"]["value"],
                    -best["thresholds"].url_title_match_threshold,
                ):
                    best = {
                        "thresholds": candidate,
                        "composite_goodness": res["composite_goodness"],
                        "result": res,
                    }
    trace.sort(
        key=lambda e: (
            -e["train_composite_goodness"],
            -e["train_metrics"]["match_accuracy"],
            e["thresholds"]["url_title_match_threshold"],
        )
    )
    assert best is not None
    return {
        "best_thresholds": best["thresholds"],
        "best_thresholds_dict": best["thresholds"].to_dict(),
        "best_train_composite_goodness": best["composite_goodness"],
        "candidates_evaluated": len(trace),
        "grid": {
            "url_title_match_threshold": list(URL_TITLE_GRID),
            "diff_novelty_threshold": list(DIFF_NOVELTY_GRID),
            "abstain_confidence_threshold": list(ABSTAIN_GRID),
        },
        "selection_basis": "train_only_composite_goodness",
        "test_used_for_tuning": False,
        "top_candidates": trace[:8],
    }


def load_dataset(path: str | Path | None = None) -> dict[str, Any]:
    p = Path(path) if path else _DEFAULT_DATASET_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def run_rsi_evaluation(
    corpus: AuraTracerCorpus | None = None,
    *,
    dataset_path: str | Path | None = None,
    num_parallel: int = 1,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run full baseline + train-only tuned evaluation and build report dict."""
    corpus = corpus or AuraTracerCorpus()
    dataset = load_dataset(dataset_path)
    ok, errors = validate_dataset(dataset, corpus)
    if not ok:
        raise ValueError("eval dataset invalid: " + "; ".join(errors))
    cases = list(dataset["cases"])
    train_cases = [c for c in cases if c["split"] == "train"]
    test_cases = [c for c in cases if c["split"] == "test"]

    baseline_train = evaluate_split(train_cases, corpus, BASELINE_THRESHOLDS, split_name="train")
    baseline_test = evaluate_split(test_cases, corpus, BASELINE_THRESHOLDS, split_name="test")

    tuning = tune_thresholds(train_cases, corpus, num_parallel=num_parallel)
    tuned = tuning["best_thresholds"]
    tuned_train = evaluate_split(train_cases, corpus, tuned, split_name="train")
    tuned_test = evaluate_split(test_cases, corpus, tuned, split_name="test")

    train_events = sorted({c["event_id"] for c in train_cases})
    test_events = sorted({c["event_id"] for c in test_cases})
    overlap = sorted(set(train_events) & set(test_events))
    leakage_verified = (
        len(overlap) == 0
        and set(train_events).isdisjoint(test_events)
        and tuning["test_used_for_tuning"] is False
    )

    def _delta(base: dict[str, Any], opt: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name in (
            "match_accuracy",
            "substantive_false_dup_rate",
            "correction_miss_rate",
            "repeat_open_reduction",
        ):
            b = base["metrics"][name]["value"]
            o = opt["metrics"][name]["value"]
            out[name] = {
                "baseline": b,
                "tuned": o,
                "delta": round(o - b, 4),
                "higher_is_better": base["metrics"][name]["higher_is_better"],
            }
        out["composite_goodness"] = {
            "baseline": base["composite_goodness"],
            "tuned": opt["composite_goodness"],
            "delta": round(opt["composite_goodness"] - base["composite_goodness"], 4),
            "higher_is_better": True,
        }
        return out

    report: dict[str, Any] = {
        "schema": "auratracer-companion-eval-report-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "openjiuwen_version": _openjiuwen_version(),
        "evaluator": {
            "class": baseline_train["evaluator"]["class"],
            "metric_classes": baseline_train["evaluator"]["metric_classes"],
            "batch_evaluate_called": True,
        },
        "upstream_notes": [
            (
                "openjiuwen.rsi is present in openjiuwen==0.1.20.post1 but cannot be "
                "imported because an optional dependency (opentelemetry.exporter) is "
                "not declared in the wheel metadata (upstream issue #1). This run uses "
                "openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator, Case "
                "and Metric directly."
            ),
            (
                "RSI threshold selection runs on the train split only; the held-out "
                "test split is evaluated after selection and never inspected during tuning."
            ),
        ],
        "dataset": {
            "path": "data/eval_dataset.json",
            "case_count": len(cases),
            "train_cases": len(train_cases),
            "test_cases": len(test_cases),
            "train_event_count": len(train_events),
            "test_event_count": len(test_events),
            "train_event_ids": train_events,
            "test_event_ids": test_events,
            "event_id_overlap": overlap,
            "split_by_event_id": bool(dataset.get("split_by_event_id")),
            "leakage_verified": leakage_verified,
            "case_type_counts": _case_type_counts(cases),
            "source_corpus": dataset.get("source_corpus", {}),
            "annotation_protocol": dataset.get("annotation_protocol", ANNOTATION_PROTOCOL),
        },
        "thresholds": {
            "baseline": BASELINE_THRESHOLDS.to_dict(),
            "tuned": tuned.to_dict(),
        },
        "tuning": {
            "candidates_evaluated": tuning["candidates_evaluated"],
            "grid": tuning["grid"],
            "selection_basis": tuning["selection_basis"],
            "test_used_for_tuning": False,
            "best_train_composite_goodness": tuning["best_train_composite_goodness"],
            "top_candidates": tuning["top_candidates"],
        },
        "splits": {
            "train": {
                "baseline": baseline_train,
                "tuned": tuned_train,
                "delta": _delta(baseline_train, tuned_train),
            },
            "test": {
                "baseline": baseline_test,
                "tuned": tuned_test,
                "delta": _delta(baseline_test, tuned_test),
            },
        },
        "test_summary": {
            "baseline": baseline_test["metrics"],
            "tuned": tuned_test["metrics"],
            "baseline_composite_goodness": baseline_test["composite_goodness"],
            "tuned_composite_goodness": tuned_test["composite_goodness"],
            "improvement": round(
                tuned_test["composite_goodness"] - baseline_test["composite_goodness"], 4
            ),
        },
    }
    return report, dataset


def _openjiuwen_version() -> str:
    try:
        import openjiuwen

        return str(getattr(openjiuwen, "__version__", "unknown"))
    except Exception:  # noqa: BLE001
        return "unknown"


def _case_type_counts(cases: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for c in cases:
        key = str(c.get("case_type") or "unknown")
        counts[key] = counts.get(key, 0) + 1
    return counts


# --------------------------------------------------------------------------- #
# Markdown report rendering
# --------------------------------------------------------------------------- #
def render_markdown_report(report: dict[str, Any]) -> str:
    ds = report["dataset"]
    th = report["thresholds"]
    test = report["splits"]["test"]
    train = report["splits"]["train"]
    lines: list[str] = []
    lines.append("# D6 评测与离线 RSI 阈值调优报告")
    lines.append("")
    lines.append(f"- 生成时间（UTC）：`{report['generated_at']}`")
    lines.append(f"- openJiuwen 版本：`{report['openjiuwen_version']}`")
    lines.append(f"- 评测器：`{report['evaluator']['class']}`（真实 `batch_evaluate` 调用）")
    lines.append(
        f"- 数据集：`{ds['case_count']}` 条（train `{ds['train_cases']}` / test `{ds['test_cases']}`），"
        f"按 `event_id` 划分：train `{ds['train_event_count']}` 个事件 / test `{ds['test_event_count']}` 个事件，"
        f"事件重叠 `{len(ds['event_id_overlap'])}` 个，零泄漏验证 `{ds['leakage_verified']}`"
    )
    lines.append(
        "- 数据集来源：`data/seed_events.json` 的 21 个真实多源公开事件（真实 event_id / report_id / URL / 时间戳 / 来源角色 / 公开投影 claims），不含私有 `content_text`。"
    )
    lines.append("")
    lines.append("## 上游说明（如实记录）")
    lines.append("")
    lines.append(
        "- 直接使用真实 `openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator`、`Case`、`Metric` 子类完成离线评测与阈值调优。"
    )
    lines.append(
        "- `openjiuwen==0.1.20.post1` 中的 `openjiuwen.rsi` 存在未声明的可选依赖 `opentelemetry.exporter`，直接导入会报 `ModuleNotFoundError`（本项目记录为上游 issue #1），未伪造执行轨迹。"
    )
    lines.append("")
    lines.append("## 指标定义")
    for k, v in ds["annotation_protocol"]["metrics"].items():
        lines.append(f"- **{k}**：{v}")
    lines.append("")
    lines.append("## 阈值")
    lines.append("")
    lines.append("| 阈值 | Baseline | Tuned（仅 train 网格搜索） |")
    lines.append("|---|---:|---:|")
    names = [
        "url_title_match_threshold",
        "diff_novelty_threshold",
        "abstain_confidence_threshold",
    ]
    for name in names:
        lines.append(f"| `{name}` | `{th['baseline'][name]}` | `{th['tuned'][name]}` |")
    lines.append("")
    lines.append(
        f"网格候选数：`{report['tuning']['candidates_evaluated']}`；"
        f"选择依据：`{report['tuning']['selection_basis']}`；"
        f"`test_used_for_tuning={report['tuning']['test_used_for_tuning']}`。"
    )
    lines.append("")
    lines.append("## 指标对比（train / held-out test）")
    lines.append("")
    lines.append("| 指标 | 方向 | Train Baseline | Train Tuned | Test Baseline | Test Tuned | Test Δ |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for name in (
        "match_accuracy",
        "substantive_false_dup_rate",
        "correction_miss_rate",
        "repeat_open_reduction",
    ):
        tb = train["baseline"]["metrics"][name]
        to = train["tuned"]["metrics"][name]
        eb = test["baseline"]["metrics"][name]
        eo = test["tuned"]["metrics"][name]
        direction = "↑ 越高越好" if tb["higher_is_better"] else "↓ 越低越好"
        delta = round(eo["value"] - eb["value"], 4)
        lines.append(
            f"| `{name}` | {direction} | {tb['value']} | {to['value']} | "
            f"{eb['value']} | {eo['value']} | {delta:+} |"
        )
    lines.append(
        f"| **composite_goodness** | ↑ | {train['baseline']['composite_goodness']} | "
        f"{train['tuned']['composite_goodness']} | {test['baseline']['composite_goodness']} | "
        f"{test['tuned']['composite_goodness']} | "
        f"{round(test['tuned']['composite_goodness'] - test['baseline']['composite_goodness'], 4):+} |"
    )
    lines.append("")
    lines.append("### 各指标计数（held-out test，baseline → tuned）")
    lines.append("")
    m_b = test["baseline"]["metrics"]
    m_o = test["tuned"]["metrics"]
    lines.append(
        f"- 匹配正确：{m_b['match_accuracy']['correct']}/{m_b['match_accuracy']['total']} → "
        f"{m_o['match_accuracy']['correct']}/{m_o['match_accuracy']['total']}"
    )
    lines.append(
        f"- 实质进展误判为重复/弃答：{m_b['substantive_false_dup_rate']['errors']}/{m_b['substantive_false_dup_rate']['substantive_cases']} → "
        f"{m_o['substantive_false_dup_rate']['errors']}/{m_o['substantive_false_dup_rate']['substantive_cases']}"
    )
    lines.append(
        f"- 更正漏报：{m_b['correction_miss_rate']['misses']}/{m_b['correction_miss_rate']['correction_cases']} → "
        f"{m_o['correction_miss_rate']['misses']}/{m_o['correction_miss_rate']['correction_cases']}"
    )
    lines.append(
        f"- 重复打开降低率（由实际 diff/cursor 抑制输出计算，非硬编码）："
        f"{m_b['repeat_open_reduction']['value']} → {m_o['repeat_open_reduction']['value']} "
        f"(test suppressed_total {m_b['repeat_open_reduction']['suppressed_total']}→{m_o['repeat_open_reduction']['suppressed_total']}, "
        f"surfaced_total {m_b['repeat_open_reduction']['surfaced_total']}→{m_o['repeat_open_reduction']['surfaced_total']})"
    )
    lines.append("")
    lines.append("## 复现方式")
    lines.append("")
    lines.append("```powershell")
    lines.append(".venv\\Scripts\\python.exe scripts\\run_eval_rsi.py")
    lines.append("```")
    lines.append("")
    lines.append("## 标注协议与局限")
    lines.append("")
    lines.append(f"- 标注规则：{json.dumps(ds['annotation_protocol']['rubric'], ensure_ascii=False)}")
    for lim in ds["annotation_protocol"]["limitations"]:
        lines.append(f"- {lim}")
    lines.append("")
    return "\n".join(lines) + "\n"


def write_report_files(
    report: dict[str, Any],
    *,
    report_path: str | Path | None = None,
    doc_path: str | Path | None = None,
) -> tuple[Path, Path]:
    rp = Path(report_path) if report_path else _DEFAULT_REPORT_PATH
    dp = Path(doc_path) if doc_path else _DEFAULT_DOC_PATH
    rp.parent.mkdir(parents=True, exist_ok=True)
    dp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    dp.write_text(render_markdown_report(report), encoding="utf-8")
    return rp, dp
