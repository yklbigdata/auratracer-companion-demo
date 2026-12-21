"""Read-only public corpus loader for the AuraTracer Companion («伴读»).

Supported sources:
- ``data/seed_events.json`` (default, de-identified public seed projection)
- AuraTracer immutable public-release SQLite DB containing
  ``public_event_projection`` / ``historical_event_projection`` tables
- A remote read-only AuraTracer public API (``GET /api/public/events``)

Compliance invariant: this module NEVER reads, caches, or returns private
``content_text`` (original full article bodies). A recursive sanitizer runs on
every payload before normalization and again on every outbound mapping.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import httpx

from .schema import (
    SOURCE_ROLE_LABELS,
    EventRecord,
    ReportRecord,
    SourceRole,
)

_TRACKING_PARAMS = frozenset({
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "utm_id", "utm_reader", "spm", "scm", "from", "isappinstalled", "ref",
    "referrer", "source", "fbclid", "gclid", "dclid", "msclkid", "mc_cid",
    "mc_eid", "share", "share_source", "share_medium", "share_from", "s",
})

_PRIVATE_KEYS = frozenset({
    "content_text", "raw_content_text", "original_content_text",
    "full_text", "article_body", "body_html",
})

_DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_SEED_PATH = _DEFAULT_REPO_ROOT / "data" / "seed_events.json"


class CorpusLoadError(RuntimeError):
    """Raised when a corpus source cannot be loaded or contains no usable data."""


def sanitize_public_payload(obj: Any) -> Any:
    """Recursively strip private full-text fields from a public payload.

    This is defense-in-depth: even if a local DB or remote endpoint
    accidentally includes ``content_text``, it is removed before normalization.
    """
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for key, value in obj.items():
            key_str = str(key)
            if key_str.lower() in _PRIVATE_KEYS or key_str.lower().endswith("_content_text"):
                continue
            cleaned[key_str] = sanitize_public_payload(value)
        return cleaned
    if isinstance(obj, list):
        return [sanitize_public_payload(item) for item in obj]
    if isinstance(obj, tuple):
        return [sanitize_public_payload(item) for item in obj]
    return obj


def canonicalize_url(url: str) -> str:
    """Normalize a URL and strip tracking parameters for deterministic matching."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    parts = urlsplit(raw)
    host = (parts.hostname or "").lower().removeprefix("www.")
    path = parts.path.rstrip("/") or "/"
    query_items = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith("utm_")
    ]
    query_items.sort()
    query = urlencode(query_items, doseq=True)
    return urlunsplit(("https", host, path, query, ""))


def extract_domain(url: str) -> str:
    """Extract normalized domain (without ``www.``) from a URL."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    return (urlsplit(raw).hostname or "").lower().removeprefix("www.")


def parse_iso(stamp: str | datetime | None) -> datetime | None:
    """Parse an ISO timestamp into an aware UTC datetime."""
    if isinstance(stamp, datetime):
        dt = stamp
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    text = str(stamp or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _sql_ro_uri(path: Path) -> str:
    return "file:" + quote(str(path.resolve()).replace("\\", "/"), safe="/:") + "?mode=ro"


def _build_versions(
    event_id: str,
    content_revision: str,
    latest_report_at: str,
    reports: list[ReportRecord],
) -> list[dict[str, Any]]:
    ordered = sorted(
        reports,
        key=lambda r: (r.published or "", r.cite_num if r.cite_num is not None else 9999, r.id),
    )
    rev_token = (content_revision or "norev")[:12]
    versions: list[dict[str, Any]] = []
    seen: list[str] = []
    for idx, rep in enumerate(ordered, 1):
        seen.append(rep.id)
        versions.append({
            "version_id": f"{event_id}@r{idx}",
            "revision_id": f"{event_id}@r{idx}:{rev_token}",
            "content_revision": content_revision,
            "rev_index": idx,
            "timestamp": rep.published or "",
            "up_to_report_id": rep.id,
            "up_to_source_name": rep.source_name,
            "up_to_title": rep.title,
            "up_to_source_role": rep.source_role.value,
            "report_ids": list(seen),
            "report_count": len(seen),
            "latest_report_at": rep.published or latest_report_at,
            "new_report": {
                "id": rep.id,
                "title": rep.title,
                "source_name": rep.source_name,
                "source_role": rep.source_role.value,
                "url": rep.url,
                "canonical_url": rep.canonical_url,
                "published": rep.published,
            },
        })
    return versions


def _coerce_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def normalize_event(raw: dict[str, Any]) -> EventRecord:
    """Normalize one raw public event projection into an :class:`EventRecord`."""
    data = sanitize_public_payload(raw)
    event_id = str(data.get("id") or "").strip()
    if not event_id:
        raise CorpusLoadError("event missing id")

    raw_roles = data.get("source_roles") if isinstance(data.get("source_roles"), dict) else {}
    reports_out: list[ReportRecord] = []
    for idx, rep in enumerate(data.get("reports") or []):
        if not isinstance(rep, dict):
            continue
        rep_clean = sanitize_public_payload(rep)
        rid = str(rep_clean.get("id") or f"{event_id}-r{idx}")
        url = str(rep_clean.get("url") or "")
        item_ids: list[str] = []
        for iid in rep_clean.get("item_ids") or []:
            if iid:
                item_ids.append(str(iid))
        for link in rep_clean.get("links") or []:
            if isinstance(link, dict) and link.get("item_id"):
                if str(link["item_id"]) not in item_ids:
                    item_ids.append(str(link["item_id"]))
        primary_item = item_ids[0] if item_ids else ""
        role_raw = rep_clean.get("source_role") or (raw_roles.get(primary_item) if primary_item else None)
        try:
            role = SourceRole(str(role_raw or "unconfirmed").lower())
        except ValueError:
            role = SourceRole.unconfirmed
        source_name = str(
            rep_clean.get("source_name")
            or rep_clean.get("name")
            or extract_domain(url)
            or "未知来源"
        )
        reports_out.append(ReportRecord(
            id=rid,
            title=str(rep_clean.get("title") or ""),
            url=url,
            canonical_url=canonicalize_url(url),
            source_name=source_name,
            domain=extract_domain(url),
            published=str(rep_clean.get("published") or ""),
            fetched_at=str(rep_clean.get("fetched_at") or ""),
            source_role=role,
            role_label=str(rep_clean.get("role_label") or SOURCE_ROLE_LABELS.get(role.value, "")),
            lang=str(rep_clean.get("lang") or ""),
            item_ids=item_ids,
            cite_num=rep_clean.get("cite_num"),
            links=sanitize_public_payload(list(rep_clean.get("links") or [])),
            cited_excerpts=sanitize_public_payload(list(rep_clean.get("cited_excerpts") or [])),
            identity_basis=str(rep_clean.get("identity_basis") or ""),
            summary=rep_clean.get("summary") if isinstance(rep_clean.get("summary"), str) else None,
        ))

    # Deduplicate report ids defensively while preserving order.
    seen_report_ids: set[str] = set()
    deduped_reports: list[ReportRecord] = []
    for rep in reports_out:
        if rep.id in seen_report_ids:
            continue
        seen_report_ids.add(rep.id)
        deduped_reports.append(rep)
    reports_out = deduped_reports

    content_revision = str(data.get("content_revision") or "").strip()
    if not content_revision:
        h = hashlib.sha256(
            json.dumps(
                [(r.id, r.url, r.title, r.published, r.source_role.value) for r in reports_out],
                ensure_ascii=False,
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()
        content_revision = h

    source_roles_public: dict[str, SourceRole] = {}
    for rep in reports_out:
        for iid in (rep.item_ids or [rep.id]):
            source_roles_public[iid] = rep.source_role
    raw_roles_list = data.get("source_roles")
    if isinstance(raw_roles_list, dict):
        for k, v in raw_roles_list.items():
            try:
                source_roles_public[str(k)] = SourceRole(str(v).lower())
            except ValueError:
                source_roles_public[str(k)] = SourceRole.unconfirmed

    latest = str(data.get("latest_report_at") or "")
    for rep in reports_out:
        if rep.published and rep.published > latest:
            latest = rep.published

    structured = data.get("structured")
    if not isinstance(structured, dict):
        structured = None
    if structured is not None:
        structured = sanitize_public_payload(structured)

    article_sections = sanitize_public_payload(list(data.get("article_sections") or []))
    article_takeaways = sanitize_public_payload(list(data.get("article_takeaways") or []))
    # Some projections embed article_sections inside structured["article"].
    if not article_sections and structured and isinstance(structured.get("article"), list):
        article_sections = structured.get("article") or []

    event_versions = _build_versions(event_id, content_revision, latest, reports_out)

    first_report_at = str(data.get("first_report_at") or "")
    if not first_report_at and reports_out:
        timed = sorted(r.published for r in reports_out if r.published)
        if timed:
            first_report_at = timed[0]

    return EventRecord(
        id=event_id,
        title=str(data.get("title") or ""),
        summary=str(data.get("summary") or ""),
        category=str(data.get("category") or ""),
        category_id=str(data.get("category_id") or ""),
        news_time=str(data.get("news_time") or first_report_at or latest),
        first_report_at=first_report_at,
        latest_report_at=latest,
        content_revision=content_revision,
        projection_revision=str(data.get("projection_revision") or ""),
        presentation_revision=str(data.get("presentation_revision") or ""),
        content_kind=str(data.get("content_kind") or ""),
        content_kind_label=str(data.get("content_kind_label") or ""),
        report_count=int(data.get("report_count") or len(reports_out)),
        publisher_count=int(
            data.get("publisher_count")
            or len({r.source_name for r in reports_out})
        ),
        entities=[str(e) for e in (data.get("entities") or [])],
        source_roles=source_roles_public,
        reports=reports_out,
        reading_points=sanitize_public_payload(list(data.get("reading_points") or [])),
        structured=structured,
        article_sections=article_sections,
        article_takeaways=article_takeaways,
        article_tables=sanitize_public_payload(list(data.get("article_tables") or [])),
        corrections=sanitize_public_payload(list(data.get("corrections") or [])),
        disagreements=sanitize_public_payload(list(data.get("disagreements") or [])),
        substantive_updates=sanitize_public_payload(list(data.get("substantive_updates") or [])),
        evidence_refs=sanitize_public_payload(list(data.get("evidence_refs") or [])),
        event_versions=event_versions,
        language_counts=dict(data.get("language_counts") or {}),
        daily_reports=dict(data.get("daily_reports") or {}),
        ai_relevant=bool(data.get("ai_relevant", True)),
        editorial_importance=_coerce_int(data.get("editorial_importance")),
        review_state=(
            str(data.get("review_state")).strip() or None
            if data.get("review_state")
            else None
        ),
    )


class AuraTracerCorpus:
    """Read-only facade over AuraTracer's public event projection."""

    def __init__(
        self,
        *,
        seed_path: str | Path | None = None,
        corpus_db_path: str | Path | None = None,
        api_base_url: str | None = None,
        api_client: httpx.Client | None = None,
        api_path: str = "/api/public/events",
    ) -> None:
        self.seed_path = Path(
            seed_path
            or os.environ.get("COMPANION_SEED_PATH")
            or os.environ.get("AURATRACER_SEED_PATH")
            or _DEFAULT_SEED_PATH
        )
        self.corpus_db_path = Path(corpus_db_path) if corpus_db_path else None
        self.api_base_url = api_base_url or os.environ.get("AURATRACER_API_BASE_URL")
        self.api_client = api_client
        self.api_path = api_path

        self._build_id: str = ""
        self._data_as_of: str = ""
        self._schema: str = ""
        self._source_bodies_included: bool = False
        self._events: dict[str, EventRecord] = {}
        self._ordered_ids: list[str] = []
        self._load()

    # ------------------------------------------------------------------ #
    # Loading
    # ------------------------------------------------------------------ #
    def _load(self) -> None:
        if self.corpus_db_path is not None and self.corpus_db_path.is_file():
            payload = self._load_sqlite(self.corpus_db_path)
        elif self.api_base_url:
            payload = self._load_remote(self.api_base_url, self.api_client)
        else:
            if not self.seed_path.is_file():
                raise CorpusLoadError(f"seed file not found: {self.seed_path}")
            payload = json.loads(self.seed_path.read_text(encoding="utf-8"))
        payload = sanitize_public_payload(payload)
        self._ingest_payload(payload)

    def _ingest_payload(self, payload: Any) -> None:
        if isinstance(payload, dict):
            raw_events = payload.get("events")
            if raw_events is None and isinstance(payload.get("data"), dict):
                raw_events = payload["data"].get("events")
            self._build_id = str(payload.get("build_id") or "seed")
            self._data_as_of = str(payload.get("data_as_of") or "")
            self._schema = str(payload.get("schema") or "")
        else:
            raw_events = payload
            self._build_id = "seed"
            self._data_as_of = ""
            self._schema = ""
        if not isinstance(raw_events, list) or not raw_events:
            raise CorpusLoadError("corpus payload contains no events")
        events: list[EventRecord] = []
        for row in raw_events:
            if not isinstance(row, dict):
                continue
            try:
                events.append(normalize_event(row))
            except CorpusLoadError:
                continue
        if not events:
            raise CorpusLoadError("no valid events normalized from corpus payload")
        events.sort(
            key=lambda e: (e.latest_report_at or e.news_time or "", e.id),
            reverse=True,
        )
        self._events = {e.id: e for e in events}
        self._ordered_ids = [e.id for e in events]
        if not self._data_as_of:
            latest = max((e.latest_report_at for e in events if e.latest_report_at), default="")
            self._data_as_of = latest or datetime.now(timezone.utc).isoformat()
        self._source_bodies_included = False

    def _load_sqlite(self, db_path: Path) -> dict[str, Any]:
        rows: list[dict[str, Any]] = []
        with closing(sqlite3.connect(_sql_ro_uri(db_path), uri=True, timeout=15.0)) as conn:
            conn.row_factory = sqlite3.Row
            tables = {
                r[0]
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            for table in ("public_event_projection", "historical_event_projection"):
                if table not in tables:
                    continue
                cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
                payload_col = "payload" if "payload" in cols else None
                if payload_col:
                    select_cols = ["payload"]
                    if "event_id" in cols:
                        select_cols.insert(0, "event_id")
                    for row in conn.execute(f"SELECT {', '.join(select_cols)} FROM {table}"):
                        raw_text = row["payload"]
                        try:
                            item = json.loads(raw_text) if isinstance(raw_text, str) else raw_text
                        except (TypeError, json.JSONDecodeError):
                            continue
                        if not isinstance(item, dict):
                            continue
                        if "event_id" in row.keys() and not item.get("id"):
                            item["id"] = row["event_id"]
                        rows.append(sanitize_public_payload(item))
        if not rows:
            raise CorpusLoadError(f"no public/historical event projections found in {db_path}")
        build_meta = db_path.stem
        return {
            "schema": "auratracer-public-sqlite",
            "build_id": build_meta,
            "data_as_of": max(
                (str(r.get("latest_report_at") or r.get("news_time") or "") for r in rows),
                default="",
            ),
            "source_bodies_included": False,
            "events": rows,
        }

    def _load_remote(
        self,
        base_url: str,
        client: httpx.Client | None,
    ) -> dict[str, Any]:
        url = base_url.rstrip("/") + "/" + self.api_path.lstrip("/")
        owns_client = client is None
        client = client or httpx.Client(timeout=15.0, follow_redirects=True)
        try:
            resp = client.get(url)
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise CorpusLoadError(f"remote corpus load failed ({url}): {exc}") from exc
        finally:
            if owns_client:
                client.close()
        return sanitize_public_payload(payload)

    # ------------------------------------------------------------------ #
    # Metadata and single-event access
    # ------------------------------------------------------------------ #
    @property
    def build_id(self) -> str:
        return self._build_id

    @property
    def seed_build_id(self) -> str:
        return self._build_id

    @property
    def data_as_of(self) -> str:
        return self._data_as_of

    @property
    def schema(self) -> str:
        return self._schema

    @property
    def source_bodies_included(self) -> bool:
        return False

    @property
    def anchor_now(self) -> datetime:
        dt = parse_iso(self._data_as_of)
        return dt or datetime.now(timezone.utc)

    def event_count(self) -> int:
        return len(self._ordered_ids)

    def get_event(self, event_id: str) -> EventRecord | None:
        return self._events.get(str(event_id or ""))

    def list_events(
        self,
        *,
        hours: float | None = None,
        days: float | None = None,
        limit: int = 100,
        category: str | None = None,
    ) -> list[EventRecord]:
        cutoff: datetime | None = None
        if days is not None and days > 0:
            cutoff = self.anchor_now - timedelta(days=days)
        elif hours is not None and hours > 0:
            cutoff = self.anchor_now - timedelta(hours=hours)
        out: list[EventRecord] = []
        for eid in self._ordered_ids:
            ev = self._events[eid]
            if category and ev.category_id != category and ev.category != category:
                continue
            if cutoff is not None:
                ref = parse_iso(ev.latest_report_at or ev.news_time)
                if ref is not None and ref < cutoff:
                    continue
            out.append(ev)
            if len(out) >= max(1, int(limit)):
                break
        return out

    def search_events(
        self,
        *,
        query: str = "",
        url: str = "",
        limit: int = 8,
    ) -> list[EventRecord]:
        norm_target = canonicalize_url(url) if url else ""
        tokens = [
            t for t in re.split(r"[\s,，。；;、/|]+", (query or "").strip().lower())
            if len(t) >= 2
        ]
        scored: list[tuple[float, str, EventRecord]] = []
        for eid in self._ordered_ids:
            ev = self._events[eid]
            score = 0.0
            if norm_target:
                for rep in ev.reports:
                    if rep.canonical_url == norm_target or canonicalize_url(rep.url) == norm_target:
                        score += 100.0
                        break
            if tokens:
                hay = " ".join([
                    ev.title,
                    ev.summary,
                    ev.category,
                    " ".join(ev.entities),
                    " ".join(f"{r.title} {r.source_name}" for r in ev.reports),
                ]).lower()
                hits = sum(1 for tok in tokens if tok in hay)
                if hits:
                    score += hits * 10.0 + (hits / len(tokens)) * 5.0
            elif not norm_target:
                score = 1.0
            if score > 0:
                scored.append((score, ev.latest_report_at or ev.news_time or "", ev))
        scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
        return [row[2] for row in scored[: max(1, min(50, int(limit)))]]

    def event_versions(self, event_id: str) -> list[dict[str, Any]]:
        ev = self.get_event(event_id)
        return list(ev.event_versions) if ev else []

    def resolve_version(
        self,
        event_id: str,
        *,
        revision: str | None = None,
        up_to_report_id: str | None = None,
        up_to_source_name: str | None = None,
    ) -> dict[str, Any] | None:
        ev = self.get_event(event_id)
        if ev is None:
            return None
        versions = ev.event_versions
        if up_to_report_id:
            for snap in versions:
                if snap.get("up_to_report_id") == up_to_report_id:
                    return snap
        if up_to_source_name:
            target = up_to_source_name.strip().lower()
            matches = [
                s for s in versions
                if target and (
                    target in str(s.get("up_to_source_name") or "").lower()
                    or target in str(s.get("up_to_title") or "").lower()
                )
            ]
            if matches:
                return matches[0]
        if revision:
            for snap in versions:
                if snap.get("revision_id") == revision or snap.get("version_id") == revision:
                    return snap
            if revision == ev.content_revision and versions:
                return versions[-1]
        return None

    def report_index(self, event_id: str) -> dict[str, ReportRecord]:
        ev = self.get_event(event_id)
        if ev is None:
            return {}
        return {r.id: r for r in ev.reports}

    def primary_sources_for_event(self, event_id: str) -> list[dict[str, Any]]:
        ev = self.get_event(event_id)
        if ev is None or not ev.reports:
            return []
        primary = [r for r in ev.reports if r.source_role == SourceRole.primary]
        rows: list[dict[str, Any]] = []
        for rep in primary:
            rows.append({
                "report_id": rep.id,
                "source_name": rep.source_name,
                "url": rep.url,
                "canonical_url": rep.canonical_url,
                "published": rep.published,
                "source_role": rep.source_role.value,
                "source_role_label": rep.role_label or SOURCE_ROLE_LABELS.get(rep.source_role.value, ""),
                "is_primary": True,
                "basis": "source_role_primary",
            })
        if rows:
            return rows
        # No explicit primary source in the public projection: expose the
        # earliest report transparently as an unconfirmed origin, never as a
        # fabricated primary source.
        timed = sorted(ev.reports, key=lambda r: (r.published or "9999", r.id))
        first = timed[0]
        return [{
            "report_id": first.id,
            "source_name": first.source_name,
            "url": first.url,
            "canonical_url": first.canonical_url,
            "published": first.published,
            "source_role": first.source_role.value,
            "source_role_label": first.role_label or SOURCE_ROLE_LABELS.get(first.source_role.value, ""),
            "is_primary": False,
            "basis": "earliest_report_unconfirmed",
        }]

    def list_reports_window(
        self,
        *,
        days: int = 30,
        anchor: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Return events with at least one timed report inside the window."""
        anchor_dt = anchor or self.anchor_now
        if anchor_dt.tzinfo is None:
            anchor_dt = anchor_dt.replace(tzinfo=timezone.utc)
        anchor_dt = anchor_dt.astimezone(timezone.utc)
        cutoff = anchor_dt - timedelta(days=days)
        rows: list[dict[str, Any]] = []
        for eid in self._ordered_ids:
            ev = self._events[eid]
            timed: list[tuple[datetime, ReportRecord]] = []
            for rep in ev.reports:
                dt = parse_iso(rep.published)
                if dt is not None:
                    timed.append((dt, rep))
            if not timed:
                continue
            timed.sort(key=lambda x: (x[0], x[1].id))
            earliest_dt = timed[0][0]
            window_reports = [(dt, rep) for dt, rep in timed if cutoff <= dt <= anchor_dt]
            if not window_reports:
                continue
            rows.append({
                "event": ev,
                "event_id": ev.id,
                "event_title": ev.title,
                "earliest_at": earliest_dt,
                "earliest_report": timed[0][1],
                "earliest_source": timed[0][1].source_name,
                "timed_reports": timed,
                "window_reports": window_reports,
            })
        return rows

    def corpus_stats(self) -> dict[str, Any]:
        role_counts: dict[str, int] = {r.value: 0 for r in SourceRole}
        domain_counts: dict[str, int] = {}
        lang_counts: dict[str, int] = {}
        report_total = 0
        for eid in self._ordered_ids:
            ev = self._events[eid]
            for rep in ev.reports:
                report_total += 1
                role_counts[rep.source_role.value] = role_counts.get(rep.source_role.value, 0) + 1
                domain_counts[rep.domain] = domain_counts.get(rep.domain, 0) + 1
                if rep.lang:
                    lang_counts[rep.lang] = lang_counts.get(rep.lang, 0) + 1
        return {
            "event_count": self.event_count(),
            "report_count": report_total,
            "source_role_counts": role_counts,
            "publisher_domain_count": len(domain_counts),
            "language_counts": lang_counts,
            "top_domains": sorted(
                ({"domain": d, "report_count": c} for d, c in domain_counts.items()),
                key=lambda x: (-x["report_count"], x["domain"]),
            )[:10],
            "first_news_time": min(
                (e.news_time for e in self._events.values() if e.news_time), default=""
            ),
            "latest_news_time": max(
                (e.latest_report_at for e in self._events.values() if e.latest_report_at),
                default="",
            ),
            "data_as_of": self._data_as_of,
            "source_bodies_included": False,
        }

    def event_source_stats(self, event_id: str) -> dict[str, Any] | None:
        ev = self.get_event(event_id)
        if ev is None:
            return None
        role_counts: dict[str, int] = {r.value: 0 for r in SourceRole}
        domains: dict[str, int] = {}
        langs: dict[str, int] = {}
        for rep in ev.reports:
            role_counts[rep.source_role.value] = role_counts.get(rep.source_role.value, 0) + 1
            domains[rep.domain] = domains.get(rep.domain, 0) + 1
            if rep.lang:
                langs[rep.lang] = langs.get(rep.lang, 0) + 1
        timed = sorted(rep.published for rep in ev.reports if rep.published)
        return {
            "event_id": ev.id,
            "title": ev.title,
            "report_count": len(ev.reports),
            "publisher_count": len({r.source_name for r in ev.reports}),
            "source_role_counts": role_counts,
            "language_counts": langs,
            "domains": domains,
            "earliest_report_at": timed[0] if timed else "",
            "latest_report_at": timed[-1] if timed else "",
            "primary_source_count": role_counts.get(SourceRole.primary.value, 0),
            "syndicated_or_rewrite_count": (
                role_counts.get(SourceRole.syndicated.value, 0)
                + role_counts.get(SourceRole.generated_rewrite.value, 0)
            ),
            "content_revision": ev.content_revision,
        }

    def public_event_dict(self, event: EventRecord, *, include_versions: bool = True) -> dict[str, Any]:
        data = event.model_dump(mode="json")
        if not include_versions:
            data.pop("event_versions", None)
        return sanitize_public_payload(data)

    def public_report_dict(self, report: ReportRecord) -> dict[str, Any]:
        return sanitize_public_payload(report.model_dump(mode="json"))

    def all_report_ids(self) -> list[str]:
        ids: list[str] = []
        for eid in self._ordered_ids:
            ids.extend(r.id for r in self._events[eid].reports)
        return ids


def load_corpus(**kwargs: Any) -> AuraTracerCorpus:
    """Convenience constructor used by server and tests."""
    return AuraTracerCorpus(**kwargs)
