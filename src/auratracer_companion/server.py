"""FastAPI server for the AuraTracer Companion («伴读») demo."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import openjiuwen
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .corpus import AuraTracerCorpus, sanitize_public_payload
from .diff_engine import (
    DiffThresholds,
    annotate_event,
    compute_version_diff,
    extract_claims,
)
from .llm_config import LLMConfig
from .memory import CompanionMemory
from .opml_audit import OpmlParseError, audit_opml
from .rails import CompanionHarnessRail
from .schema import ReadCursor
from .team import CompanionAgentSystem, build_briefing

_USER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_REPO_ROOT = Path(os.environ.get("COMPANION_REPO_ROOT") or Path(__file__).resolve().parents[2])
_WEB_DIR = Path(__file__).resolve().parent / "web"
_DEFAULT_EVAL_REPORT = _REPO_ROOT / "data" / "eval_report.json"
_DEFAULT_SAMPLE_OPML = _REPO_ROOT / "data" / "sample_feeds.opml"


class ReadRequest(BaseModel):
    event_id: str
    seen_revision: str | None = None
    seen_report_ids: list[str] | None = None
    seen_facts: list[str] | None = None
    up_to_report_id: str | None = None
    up_to_source_name: str | None = None
    source_item_id: str | None = None
    source_name: str | None = None
    read_at: str | None = None


class ReadUndoRequest(BaseModel):
    event_id: str


class SyncRequest(BaseModel):
    consent: bool = False
    payload: Any = None
    source_data: Any = None


class QARequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    event_id: str | None = None
    conversation_id: str | None = None
    session_id: str | None = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_user(request: Request, user_id: str | None = None) -> str:
    header = request.headers.get("X-Companion-User")
    raw = (header or user_id or "").strip()
    if not raw:
        raise HTTPException(
            status_code=400,
            detail="Missing X-Companion-User header (or explicit user_id parameter)",
        )
    if not _USER_RE.match(raw):
        raise HTTPException(
            status_code=400,
            detail="Invalid user id: use 1-64 chars of [A-Za-z0-9_.-]",
        )
    return raw


def _parse_sync_payload(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid sync payload JSON: {exc}") from exc
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    if isinstance(raw, dict):
        version = raw.get("version") or raw.get("schema")
        if version and str(version) not in ("auratracer-reading-v1", "v1"):
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported reading sync version: {version}",
            )
        inner = raw
        if isinstance(raw.get("reading"), (dict, list)):
            inner = raw["reading"]
        if isinstance(inner, list):
            return [item for item in inner if isinstance(item, dict)]
        if isinstance(inner, dict):
            entries = None
            for key in ("cursors", "entries", "items", "events", "records"):
                if isinstance(inner.get(key), (list, dict)):
                    entries = inner[key]
                    break
            if entries is None:
                # Map shaped as {event_id: cursor_dict, ...}
                if all(isinstance(v, dict) for v in inner.values()) and inner:
                    return [
                        {"event_id": k, **v} for k, v in inner.items()
                        if isinstance(v, dict)
                    ]
                return []
            if isinstance(entries, list):
                return [item for item in entries if isinstance(item, dict)]
            if isinstance(entries, dict):
                out = []
                for k, v in entries.items():
                    if isinstance(v, dict):
                        out.append({"event_id": v.get("event_id") or k, **v})
                return out
    return []


def create_app(
    *,
    corpus: AuraTracerCorpus | None = None,
    memory: CompanionMemory | None = None,
    model: Any | None = None,
    llm_config: LLMConfig | None = None,
    usage_ledger_path: str | Path | None = None,
    memory_db_path: str | Path | None = None,
    thresholds: DiffThresholds | None = None,
    eval_report_path: str | Path | None = None,
    sample_opml_path: str | Path | None = None,
    qa_cache_path: str | Path | None = None,
) -> FastAPI:
    app = FastAPI(
        title="AuraTracer Companion",
        version="0.1.0",
        description="智迹闻「伴读」— openJiuwen 个人已读版本差分核读智能体",
    )
    corpus = corpus or AuraTracerCorpus()
    memory = memory or CompanionMemory(memory_db_path)
    if thresholds is None:
        from .evolving import load_default_thresholds

        resolved_thresholds, thresholds_meta = load_default_thresholds(
            Path(eval_report_path) if eval_report_path else _DEFAULT_EVAL_REPORT
        )
    else:
        resolved_thresholds = thresholds
        thresholds_meta = {
            "profile": "explicit_override",
            "source": "create_app(thresholds=...)",
            "novelty_threshold": resolved_thresholds.novelty_threshold,
            "fact_overlap_threshold": resolved_thresholds.fact_overlap_threshold,
        }
    system = CompanionAgentSystem(
        corpus,
        memory,
        model=model,
        llm_config=llm_config,
        usage_ledger_path=str(usage_ledger_path) if usage_ledger_path else None,
        thresholds=resolved_thresholds,
    )
    app.state.corpus = corpus
    app.state.memory = memory
    app.state.system = system
    app.state.thresholds = resolved_thresholds
    app.state.thresholds_meta = thresholds_meta
    qa_cache_file = (
        Path(qa_cache_path)
        if qa_cache_path
        else (_REPO_ROOT / "data" / "qa_cache.json")
    )
    app.state.qa_cache_path = qa_cache_file
    prewarmed_qa: dict[str, list[dict[str, Any]]] = {}
    prewarmed_model_name = ""
    if qa_cache_file.exists():
        try:
            cached_doc = json.loads(qa_cache_file.read_text(encoding="utf-8"))
            if isinstance(cached_doc, dict):
                prewarmed_model_name = str((cached_doc.get("llm") or {}).get("model") or "")
            if isinstance(cached_doc, dict) and isinstance(cached_doc.get("items"), dict):
                prewarmed_qa = cached_doc["items"]
        except Exception:  # noqa: BLE001 - optional cache must never break boot
            prewarmed_qa = {}
    app.state.prewarmed_qa = prewarmed_qa
    app.state.prewarmed_model_name = prewarmed_model_name
    app.state.cursor_undo: dict[tuple[str, str], dict[str, Any] | None] = {}

    # ------------------------------------------------------------------ #
    # Health
    # ------------------------------------------------------------------ #
    @app.get("/health")
    async def health() -> dict[str, Any]:
        try:
            mem_status = await memory.memory_status()
        except Exception as exc:  # noqa: BLE001
            mem_status = {"backend": memory.backend_name, "error": str(exc)}
        return sanitize_public_payload({
            "ok": True,
            "status": "ok",
            "openjiuwen_version": getattr(openjiuwen, "__version__", "unknown"),
            "seed_build_id": corpus.build_id,
            "data_as_of": corpus.data_as_of,
            "event_count": corpus.event_count(),
            "source_bodies_included": False,
            "memory_backend": memory.backend_name,
            "memory_db_path": str(memory.db_path),
            "memory": mem_status,
            "llm_configured": system.llm_configured,
            "llm_execution_mode": system.execution_mode or "unconfigured",
            "llm": system.llm_config.public_dict(),
            "thresholds": app.state.thresholds_meta,
        })

    # ------------------------------------------------------------------ #
    # Events
    # ------------------------------------------------------------------ #
    def _review_gated_projection(ev: Any, primary_sources: list[dict[str, Any]]) -> dict[str, Any]:
        review_state = getattr(ev, "review_state", None)
        minimal_reports = [
            {
                "id": r.id,
                "source_name": r.source_name,
                "url": r.url,
                "published": r.published,
                "title": r.title,
            }
            for r in ev.reports
        ]
        minimal_primary = [
            {
                "source_name": str(s.get("source_name") or ""),
                "url": str(s.get("url") or ""),
                "published": str(s.get("published") or ""),
            }
            for s in primary_sources
            if s.get("url")
        ]
        return {
            "id": ev.id,
            "title": ev.title,
            "review_state": review_state,
            "report_count": len(ev.reports),
            "publisher_count": ev.publisher_count,
            "reports": minimal_reports,
            "primary_sources": minimal_primary,
            "event_versions": [],
            "claims": [],
        }

    def _canonical_latest(ev: Any) -> tuple[list[str], str, str]:
        versions = corpus.event_versions(ev.id)
        if versions:
            latest_ver = versions[-1]
            return (
                list(latest_ver.get("report_ids") or [r.id for r in ev.reports]),
                str(latest_ver.get("up_to_report_id") or ""),
                str(latest_ver.get("up_to_source_name") or ""),
            )
        if ev.reports:
            return ([r.id for r in ev.reports], ev.reports[-1].id, ev.reports[-1].source_name)
        return ([], "", "")

    def _event_list_item(ev: Any) -> dict[str, Any]:
        review_state = getattr(ev, "review_state", None)
        if review_state:
            return {
                "id": ev.id,
                "title": ev.title,
                "news_time": ev.news_time,
                "first_report_at": ev.first_report_at,
                "latest_report_at": ev.latest_report_at,
                "content_revision": ev.content_revision,
                "report_count": len(ev.reports),
                "publisher_count": ev.publisher_count,
                "review_state": review_state,
            }
        return {
            "id": ev.id,
            "title": ev.title,
            "summary": ev.summary,
            "category": ev.category,
            "category_id": ev.category_id,
            "news_time": ev.news_time,
            "first_report_at": ev.first_report_at,
            "latest_report_at": ev.latest_report_at,
            "content_revision": ev.content_revision,
            "report_count": len(ev.reports),
            "publisher_count": ev.publisher_count,
            "entities": ev.entities,
            "source_role_counts": _role_counts(ev),
            "editorial_importance": int(getattr(ev, "editorial_importance", 0) or 0),
            "source_previews": _source_previews(ev),
            "review_state": None,
        }

    def _source_previews(ev: Any) -> list[dict[str, Any]]:
        """Lightweight publisher metadata for v9 Scheme A pills (no body text)."""
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        ordered = sorted(
            ev.reports,
            key=lambda r: (r.cite_num if r.cite_num is not None else 9999, r.id),
        )
        for rep in ordered:
            key = str(rep.source_name or rep.domain or rep.id)
            if key in seen:
                continue
            seen.add(key)
            excerpts: list[str] = []
            for ex in rep.cited_excerpts or []:
                if isinstance(ex, dict) and ex.get("text"):
                    excerpts.append(str(ex["text"]))
                elif isinstance(ex, str) and ex.strip():
                    excerpts.append(ex)
            out.append({
                "report_id": rep.id,
                "source_name": rep.source_name,
                "source_role": rep.source_role.value,
                "published": rep.published,
                "url": rep.url,
                "excerpt": (excerpts[0] if excerpts else "")[:160],
                "excerpt_count": len(excerpts),
            })
            if len(out) >= 3:
                break
        return out

    def _domain_of(url: str) -> str:
        m = re.match(r"^https?://(?:www\.)?([^/:?#]+)", str(url or ""), flags=re.IGNORECASE)
        return m.group(1).lower() if m else ""

    @app.get("/api/companion/events")
    async def list_events(
        limit: int = 100,
        category: str | None = None,
        q: str | None = None,
        days: float | None = None,
    ) -> dict[str, Any]:
        lim = max(1, min(200, int(limit)))
        if q:
            events = corpus.search_events(query=q, limit=lim)
        else:
            events = corpus.list_events(limit=lim, category=category, days=days)
        return sanitize_public_payload({
            "build_id": corpus.build_id,
            "data_as_of": corpus.data_as_of,
            "event_count": corpus.event_count(),
            "returned": len(events),
            "events": [_event_list_item(ev) for ev in events],
        })

    @app.get("/api/companion/events/{event_id}")
    async def get_event(event_id: str) -> dict[str, Any]:
        ev = corpus.get_event(event_id)
        if ev is None:
            raise HTTPException(status_code=404, detail=f"EVENT_NOT_FOUND:{event_id}")
        review_state = getattr(ev, "review_state", None)
        if review_state:
            return sanitize_public_payload(
                _review_gated_projection(ev, corpus.primary_sources_for_event(event_id))
            )
        payload = corpus.public_event_dict(ev, include_versions=True)
        payload["review_state"] = None
        payload["event_versions"] = corpus.event_versions(event_id)
        payload["primary_sources"] = corpus.primary_sources_for_event(event_id)
        payload["claims"] = [
            c.model_dump(mode="json") for c in extract_claims(ev, thresholds=app.state.thresholds)
        ]
        return sanitize_public_payload(payload)

    @app.get("/api/companion/events/{event_id}/cached-qa")
    async def cached_qa(event_id: str) -> dict[str, Any]:
        """Zero-LLM public cached Q&A grounded strictly in structured facts/domains."""
        ev = corpus.get_event(event_id)
        if ev is None:
            raise HTTPException(status_code=404, detail=f"EVENT_NOT_FOUND:{event_id}")
        review_state = getattr(ev, "review_state", None)
        if review_state:
            return sanitize_public_payload({
                "event_id": ev.id,
                "review_state": review_state,
                "cached": True,
                "llm_invoked": False,
                "cost_note": "free_public_cache",
                "items": [],
            })
        claims = extract_claims(ev, thresholds=app.state.thresholds)
        primary_sources = corpus.primary_sources_for_event(event_id)
        rep_by_id = {r.id: r for r in ev.reports}
        domains: list[str] = []
        for rep in ev.reports:
            dom = _domain_of(rep.url)
            if dom and dom not in domains:
                domains.append(dom)

        def _claim_citations(claim: Any | None) -> list[str]:
            if claim is None:
                return domains[:2]
            ev_id = getattr(claim, "evidence_id", None)
            if ev_id and ev_id in rep_by_id:
                dom = _domain_of(rep_by_id[ev_id].url)
                if dom:
                    return [dom]
            return domains[:1]

        primary_names = [
            str(s.get("source_name") or "") for s in primary_sources if s.get("source_name")
        ][:3]
        first_obj = claims[0] if claims else None
        second_obj = claims[1] if len(claims) > 1 else None
        first_claim = first_obj.text if first_obj else (ev.summary or ev.title)
        second_claim = (
            second_obj.text
            if second_obj
            else (
                f"当前共收录 {len(ev.reports)} 篇报道、{ev.publisher_count} 个发布方，最新报道时间为 {ev.latest_report_at or ev.news_time or '待核'}。"
            )
        )
        c1 = _claim_citations(first_obj)
        c2 = _claim_citations(second_obj)

        def _links_for(claim: Any | None, fallback_ids: list[str]) -> list[dict[str, str]]:
            chosen: list[str] = []
            if claim is not None and getattr(claim, "evidence_id", None) in rep_by_id:
                chosen.append(str(claim.evidence_id))
            for rid in fallback_ids:
                if rid in rep_by_id and rid not in chosen:
                    chosen.append(rid)
            if not chosen and fallback_ids:
                chosen = list(fallback_ids)
            links: list[dict[str, str]] = []
            for rid in chosen:
                rep = rep_by_id.get(rid)
                if rep is not None and rep.url.startswith(("http://", "https://")):
                    links.append({
                        "evidence_id": rep.id,
                        "url": rep.url,
                        "source_name": rep.source_name,
                        "title": rep.title,
                    })
            return links

        fallback_ids = [rid for r in ev.reports[:2] for rid in [r.id]]
        items = [
            {
                "id": "q-diff",
                "question": "一手来源与主流报道核心说了什么？",
                "answer": (
                    f"{first_claim}"
                    + (f"（一手或核心来源：{', '.join(primary_names)}）" if primary_names else "")
                ),
                "citations": c1,
                "verified_count": len(c1),
                "cached": True,
                "answer_origin": "rule_template",
                "citation_links": _links_for(first_obj, fallback_ids),
            },
            {
                "id": "q-timeline",
                "question": "目前有多少方跟进，关键时间点是什么？",
                "answer": f"{second_claim}",
                "citations": c2,
                "verified_count": len(c2),
                "cached": True,
                "answer_origin": "rule_template",
                "citation_links": _links_for(second_obj, fallback_ids),
            },
        ]
        pre_items = app.state.prewarmed_qa.get(ev.id) or []
        prewarmed_used = 0
        if pre_items:
            merged_items: list[dict[str, Any]] = []
            for entry in pre_items[:2]:
                if not isinstance(entry, dict):
                    continue
                cites = entry.get("citations") or []
                links: list[dict[str, str]] = []
                doms: list[str] = []
                for c in cites:
                    if isinstance(c, dict):
                        u = str(c.get("source_url") or c.get("url") or "")
                        rid = str(c.get("evidence_id") or "")
                        if rid in rep_by_id and not u:
                            u = rep_by_id[rid].url
                        if u.startswith(("http://", "https://")):
                            links.append({
                                "evidence_id": rid,
                                "url": u,
                                "source_name": str(c.get("source_name") or (_domain_of(u))),
                                "title": str(c.get("title") or ""),
                            })
                            dom = _domain_of(u)
                            if dom and dom not in doms:
                                doms.append(dom)
                if not links:
                    # Never borrow unrelated citation links for a prewarmed answer.
                    continue
                merged_items.append({
                    "id": str(entry.get("id") or f"pre-{len(merged_items)}"),
                    "question": str(entry.get("question") or ""),
                    "answer": str(entry.get("answer") or ""),
                    "citations": doms or c1,
                    "citation_links": links,
                    "verified_count": len(links),
                    "cached": True,
                    "answer_origin": "prewarmed_live_model_verified",
                    "generated_at": str(entry.get("generated_at") or ""),
                    "model_name": str(entry.get("model_name") or app.state.prewarmed_model_name or ""),
                })
            prewarmed_used = len(merged_items)
            if merged_items:
                items = (merged_items + items)[:2]
        return sanitize_public_payload({
            "event_id": ev.id,
            "review_state": None,
            "cached": True,
            "llm_invoked": False,
            "cost_note": "free_public_cache",
            "response_origin": "preset_cache",
            "is_cached": True,
            "prewarmed_live_model_count": prewarmed_used,
            "cache_note": (
                "本次请求 0 次模型调用：返回预先经真模型生成并由核验链路把关通过的缓存结果，非本次实时推理。"
            ),
            "items": items,
        })

    # ------------------------------------------------------------------ #
    # Read cursor + consent-based sync
    # ------------------------------------------------------------------ #
    @app.post("/api/companion/read")
    async def record_read(request: Request, body: ReadRequest) -> dict[str, Any]:
        user_id = _resolve_user(request)
        ev = corpus.get_event(body.event_id)
        if ev is None:
            raise HTTPException(status_code=404, detail=f"EVENT_NOT_FOUND:{body.event_id}")
        if getattr(ev, "review_state", None):
            raise HTTPException(status_code=409, detail=f"EVENT_REVIEW_GATED:{ev.id}:{ev.review_state}")
        memory_trace: list[dict[str, Any]] = []
        snapshot = None
        if body.up_to_report_id or body.up_to_source_name:
            snapshot = corpus.resolve_version(
                ev.id,
                up_to_report_id=body.up_to_report_id,
                up_to_source_name=body.up_to_source_name,
            )
            if snapshot is None:
                raise HTTPException(
                    status_code=400,
                    detail="Unable to resolve requested up_to_report_id/up_to_source_name version snapshot",
                )

        canon_ids, canon_report_id, canon_source_name = _canonical_latest(ev)
        seen_report_ids = list(body.seen_report_ids or [])
        seen_revision = body.seen_revision or ""
        up_to_report_id = body.up_to_report_id
        source_name = body.source_name or ""
        if snapshot is not None:
            seen_report_ids = seen_report_ids or list(snapshot.get("report_ids") or [])
            seen_revision = seen_revision or str(snapshot.get("revision_id") or snapshot.get("version_id") or "")
            up_to_report_id = str(snapshot.get("up_to_report_id") or up_to_report_id or "")
            source_name = source_name or str(snapshot.get("up_to_source_name") or "")
        elif not seen_revision:
            seen_revision = ev.content_revision
            if not seen_report_ids:
                seen_report_ids = canon_ids
                if not up_to_report_id:
                    up_to_report_id = canon_report_id
                if not source_name:
                    source_name = canon_source_name
        elif not seen_report_ids:
            resolved = corpus.resolve_version(ev.id, revision=seen_revision)
            if resolved is not None:
                seen_report_ids = list(resolved.get("report_ids") or [])
                up_to_report_id = up_to_report_id or str(resolved.get("up_to_report_id") or "")
                source_name = source_name or str(resolved.get("up_to_source_name") or "")
            elif seen_revision == ev.content_revision:
                seen_report_ids = canon_ids
                if not up_to_report_id:
                    up_to_report_id = canon_report_id
                if not source_name:
                    source_name = canon_source_name

        seen_set = set(seen_report_ids)
        seen_facts = list(body.seen_facts or [])
        if not seen_facts and seen_report_ids:
            claims = extract_claims(ev, thresholds=app.state.thresholds)
            seen_facts = [c.text for c in claims if c.evidence_id in seen_set][:120]
        cursor = ReadCursor(
            user_id=user_id,
            event_id=ev.id,
            seen_revision=seen_revision,
            seen_report_ids=seen_report_ids,
            seen_facts=seen_facts,
            read_at=body.read_at or _now_iso(),
            source_item_id=body.source_item_id or "",
            source_name=source_name,
            up_to_report_id=up_to_report_id,
        )
        previous = await memory.get_read_cursor(user_id, ev.id, trace=memory_trace)
        await memory.save_read_cursor(cursor, trace=memory_trace)
        app.state.cursor_undo[(user_id, ev.id)] = (
            previous.model_dump(mode="json") if previous is not None else None
        )
        diff = compute_version_diff(ev, cursor, thresholds=app.state.thresholds)
        return sanitize_public_payload({
            "cursor": cursor.model_dump(mode="json"),
            "previous_cursor": previous.model_dump(mode="json") if previous is not None else None,
            "undo_available": True,
            "diff": diff.model_dump(mode="json"),
            "diff_status": diff.status,
            "memory_trace": memory_trace,
        })

    @app.post("/api/companion/read/undo")
    async def undo_read(request: Request, body: ReadUndoRequest) -> dict[str, Any]:
        user_id = _resolve_user(request)
        ev = corpus.get_event(body.event_id)
        if ev is None:
            raise HTTPException(status_code=404, detail=f"EVENT_NOT_FOUND:{body.event_id}")
        if getattr(ev, "review_state", None):
            raise HTTPException(status_code=409, detail=f"EVENT_REVIEW_GATED:{ev.id}:{ev.review_state}")
        key = (user_id, ev.id)
        if key not in app.state.cursor_undo:
            raise HTTPException(status_code=404, detail="UNDO_SNAPSHOT_NOT_FOUND")
        prev_raw = app.state.cursor_undo[key]
        memory_trace: list[dict[str, Any]] = []
        if prev_raw is None:
            await memory.delete_read_cursor(user_id, ev.id, trace=memory_trace)
            app.state.cursor_undo.pop(key, None)
            diff = compute_version_diff(ev, None, thresholds=app.state.thresholds)
            return sanitize_public_payload({
                "restored": True,
                "cursor": None,
                "undo_available": False,
                "diff": diff.model_dump(mode="json"),
                "diff_status": diff.status,
                "memory_trace": memory_trace,
            })
        restored = ReadCursor.model_validate(prev_raw)
        await memory.save_read_cursor(restored, trace=memory_trace)
        app.state.cursor_undo.pop(key, None)
        diff = compute_version_diff(ev, restored, thresholds=app.state.thresholds)
        return sanitize_public_payload({
            "restored": True,
            "cursor": restored.model_dump(mode="json"),
            "undo_available": False,
            "diff": diff.model_dump(mode="json"),
            "diff_status": diff.status,
            "memory_trace": memory_trace,
        })

    @app.post("/api/companion/read/sync")
    async def sync_read(request: Request, body: SyncRequest) -> dict[str, Any]:
        user_id = _resolve_user(request)
        if not body.consent:
            raise HTTPException(
                status_code=400,
                detail="Explicit consent=true is required to import auratracer-reading-v1 localStorage data",
            )
        raw_payload = body.payload if body.payload is not None else body.source_data
        entries = _parse_sync_payload(raw_payload)
        memory_trace: list[dict[str, Any]] = []
        imported: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        now = _now_iso()
        for entry in entries:
            event_id = str(
                entry.get("event_id") or entry.get("eventId") or entry.get("id") or ""
            )
            if not event_id:
                skipped.append({"reason": "missing_event_id"})
                continue
            ev = corpus.get_event(event_id)
            if ev is None:
                skipped.append({"event_id": event_id, "reason": "unknown_event"})
                continue
            if getattr(ev, "review_state", None):
                skipped.append({"event_id": event_id, "reason": "review_gated"})
                continue
            snapshot = None
            if entry.get("up_to_report_id") or entry.get("up_to_source_name"):
                snapshot = corpus.resolve_version(
                    ev.id,
                    up_to_report_id=entry.get("up_to_report_id"),
                    up_to_source_name=entry.get("up_to_source_name"),
                )
            seen_revision = str(
                (snapshot or {}).get("revision_id")
                or entry.get("seen_revision")
                or entry.get("content_revision")
                or entry.get("revision")
                or ""
            )
            seen_report_ids_raw = entry.get("seen_report_ids") or entry.get("report_ids") or entry.get("read_report_ids")
            seen_report_ids = (
                [str(x) for x in seen_report_ids_raw]
                if isinstance(seen_report_ids_raw, list) else []
            )
            if snapshot is not None:
                seen_report_ids = seen_report_ids or list(snapshot.get("report_ids") or [])
                seen_revision = seen_revision or str(snapshot.get("revision_id") or "")
            if not seen_revision:
                seen_revision = ev.content_revision
            if not seen_report_ids:
                resolved = corpus.resolve_version(ev.id, revision=seen_revision)
                if resolved is not None:
                    seen_report_ids = list(resolved.get("report_ids") or [])
                elif seen_revision == ev.content_revision:
                    seen_report_ids = [r.id for r in ev.reports]
            seen_facts_raw = entry.get("seen_facts")
            if isinstance(seen_facts_raw, list) and seen_facts_raw:
                seen_facts = [str(x) for x in seen_facts_raw][:120]
            else:
                claims = extract_claims(ev, thresholds=app.state.thresholds)
                seen_set = set(seen_report_ids)
                seen_facts = [c.text for c in claims if c.evidence_id in seen_set][:120]
            source_name = str(
                (snapshot or {}).get("up_to_source_name")
                or entry.get("source_name") or ""
            )
            cursor = ReadCursor(
                user_id=user_id,
                event_id=ev.id,
                seen_revision=seen_revision,
                seen_report_ids=seen_report_ids,
                seen_facts=seen_facts,
                read_at=str(entry.get("read_at") or now),
                source_item_id=str(entry.get("source_item_id") or ""),
                source_name=source_name,
                up_to_report_id=(
                    str((snapshot or {}).get("up_to_report_id") or entry.get("up_to_report_id") or "")
                    or None
                ),
            )
            await memory.save_read_cursor(cursor, trace=memory_trace)
            app.state.cursor_undo.pop((user_id, ev.id), None)
            imported.append(cursor.model_dump(mode="json"))
        return sanitize_public_payload({
            "consent": True,
            "imported_count": len(imported),
            "skipped": skipped,
            "cursors": imported,
            "memory_trace": memory_trace,
        })

    # ------------------------------------------------------------------ #
    # Briefing
    # ------------------------------------------------------------------ #
    @app.get("/api/companion/briefing")
    async def briefing(request: Request, limit: int = 100) -> dict[str, Any]:
        user_id = _resolve_user(request)
        memory_trace: list[dict[str, Any]] = []
        response = await build_briefing(
            corpus,
            memory,
            user_id,
            thresholds=app.state.thresholds,
            limit=max(1, min(300, int(limit))),
            trace=memory_trace,
        )
        return sanitize_public_payload(response.model_dump(mode="json"))

    # ------------------------------------------------------------------ #
    # Inline annotations
    # ------------------------------------------------------------------ #
    @app.get("/api/companion/annotate/{event_id}")
    async def annotate(
        event_id: str,
        request: Request,
        max_annotations: int = 3,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        user = _resolve_user(request, user_id)
        ev = corpus.get_event(event_id)
        if ev is None:
            raise HTTPException(status_code=404, detail=f"EVENT_NOT_FOUND:{event_id}")
        review_state = getattr(ev, "review_state", None)
        if review_state:
            return sanitize_public_payload({
                "event_id": ev.id,
                "review_state": review_state,
                "html": "",
                "annotations": [],
                "claims": [],
                "cursor": None,
                "diff": None,
                "report_ids_preserved": [],
                "rail_trace": [],
                "memory_trace": [],
            })
        memory_trace: list[dict[str, Any]] = []
        cursor = await memory.get_read_cursor(user, event_id, trace=memory_trace)
        cap = max(1, min(3, int(max_annotations)))
        rail = CompanionHarnessRail(role="annotator", max_annotations=cap)
        result = annotate_event(
            ev,
            cursor,
            thresholds=app.state.thresholds,
            max_annotations=cap,
            rail=rail,
        )
        diff = result["diff"]
        rail.validate_report_preservation(
            [r.id for r in ev.reports], result["report_ids_preserved"]
        )
        result["diff"] = diff.model_dump(mode="json") if hasattr(diff, "model_dump") else diff
        result["cursor"] = cursor.model_dump(mode="json") if hasattr(cursor, "model_dump") else cursor
        result["rail_trace"] = rail.snapshot_trace()
        result["memory_trace"] = memory_trace
        return sanitize_public_payload(result)

    # ------------------------------------------------------------------ #
    # Q&A
    # ------------------------------------------------------------------ #
    @app.post("/api/companion/qa")
    async def qa(request: Request, body: QARequest) -> dict[str, Any]:
        user_id = _resolve_user(request)
        if body.event_id:
            target_ev = corpus.get_event(body.event_id)
            if target_ev is not None and getattr(target_ev, "review_state", None):
                raise HTTPException(
                    status_code=409,
                    detail=f"EVENT_REVIEW_GATED:{target_ev.id}:{target_ev.review_state}",
                )
        if not system.llm_configured:
            raise HTTPException(
                status_code=503,
                detail=(
                    "LLM_NOT_CONFIGURED: missing provider key (MAAS_API_KEY or legacy "
                    "SUBQ_API_KEY) and no explicit test model was injected."
                ),
            )
        try:
            response = await system.qa(
                user_id=user_id,
                question=body.question,
                event_id=body.event_id,
                conversation_id=body.conversation_id,
                session_id=body.session_id,
            )
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001
            message = f"{type(exc).__name__}: {exc}"[:400]
            api_key = getattr(system.llm_config, "api_key", "") or ""
            if api_key and len(api_key) >= 6 and api_key in message:
                message = message.replace(api_key, "[REDACTED]")
            raise HTTPException(
                status_code=502,
                detail=(
                    "LLM_CALL_FAILED: configured model call failed; refusing to "
                    f"fabricate output. ({message})"
                ),
            ) from exc
        qa_payload = response.model_dump(mode="json")
        qa_payload["is_cached"] = False
        qa_payload["response_origin"] = (
            "live_model"
            if response.execution_mode == "openjiuwen_live_llm"
            else "scripted_test_model"
        )
        return sanitize_public_payload(qa_payload)

    # ------------------------------------------------------------------ #
    # OPML audit
    # ------------------------------------------------------------------ #
    @app.post("/api/companion/opml-audit")
    async def opml_audit_endpoint(request: Request) -> dict[str, Any]:
        content_type = (request.headers.get("content-type") or "").lower()
        opml_xml: str | bytes | None = None
        window_days = 30
        min_sample = 3
        if "multipart/form-data" in content_type:
            try:
                form = await request.form()
            except Exception as exc:  # noqa: BLE001
                raise HTTPException(status_code=400, detail=f"Invalid multipart form: {exc}") from exc
            upload = form.get("file") or form.get("opml") or form.get("opml_file")
            if upload is not None and hasattr(upload, "read"):
                opml_xml = await upload.read()
            elif isinstance(upload, str):
                opml_xml = upload
            if form.get("window_days"):
                try:
                    window_days = int(str(form.get("window_days")))
                except ValueError:
                    raise HTTPException(status_code=400, detail="window_days must be integer")
            if form.get("min_sample"):
                try:
                    min_sample = int(str(form.get("min_sample")))
                except ValueError:
                    raise HTTPException(status_code=400, detail="min_sample must be integer")
        elif "application/json" in content_type:
            try:
                body = await request.json()
            except Exception as exc:  # noqa: BLE001
                raise HTTPException(status_code=400, detail=f"Invalid JSON body: {exc}") from exc
            if not isinstance(body, dict):
                raise HTTPException(status_code=400, detail="JSON body must be an object")
            opml_xml = body.get("opml_xml") or body.get("opml")
            if opml_xml is None and isinstance(body.get("xml"), str):
                opml_xml = body["xml"]
            try:
                window_days = int(body.get("window_days", 30))
                min_sample = int(body.get("min_sample", 3))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="window_days/min_sample must be integers")
        else:
            raw = await request.body()
            opml_xml = raw
        if opml_xml is None or (isinstance(opml_xml, str) and not opml_xml.strip()) or (
            isinstance(opml_xml, (bytes, bytearray)) and not bytes(opml_xml).strip()
        ):
            raise HTTPException(status_code=400, detail="Missing opml_xml / file upload")
        try:
            result = audit_opml(
                opml_xml,
                corpus,
                window_days=window_days,
                min_sample=min_sample,
            )
        except OpmlParseError as exc:
            status = 413 if exc.code == "OPML_TOO_LARGE" else 400
            raise HTTPException(status_code=status, detail=f"{exc.code}: {exc.message}") from exc
        return sanitize_public_payload(result.model_dump(mode="json"))

    # ------------------------------------------------------------------ #
    # Privacy export / delete
    # ------------------------------------------------------------------ #
    @app.get("/api/companion/memory/export")
    async def export_memory(request: Request) -> dict[str, Any]:
        user_id = _resolve_user(request)
        data = await memory.export_user_data(user_id)
        return sanitize_public_payload(data)

    @app.delete("/api/companion/memory")
    async def delete_memory(request: Request) -> dict[str, Any]:
        user_id = _resolve_user(request)
        data = await memory.delete_user_data(user_id)
        stale_keys = [k for k in app.state.cursor_undo if k[0] == user_id]
        for k in stale_keys:
            app.state.cursor_undo.pop(k, None)
        return sanitize_public_payload(data)

    # ------------------------------------------------------------------ #
    # D6 evaluation summary + built-in sample OPML
    # ------------------------------------------------------------------ #
    @app.get("/api/companion/eval-summary")
    async def eval_summary() -> dict[str, Any]:
        report_path = (
            Path(eval_report_path) if eval_report_path else _DEFAULT_EVAL_REPORT
        )
        if not report_path.is_file():
            raise HTTPException(
                status_code=404,
                detail=(
                    "EVAL_REPORT_NOT_FOUND: run "
                    "`.venv/Scripts/python.exe scripts/run_eval_rsi.py` to generate "
                    "data/eval_report.json"
                ),
            )
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=500, detail=f"EVAL_REPORT_INVALID_JSON: {exc}"
            ) from exc
        return sanitize_public_payload(report)

    @app.get("/api/companion/sample-opml")
    async def sample_opml() -> Response:
        opml_path = (
            Path(sample_opml_path) if sample_opml_path else _DEFAULT_SAMPLE_OPML
        )
        if not opml_path.is_file():
            raise HTTPException(status_code=404, detail="SAMPLE_OPML_NOT_FOUND")
        return Response(
            content=opml_path.read_text(encoding="utf-8"),
            media_type="application/xml; charset=utf-8",
        )

    # ------------------------------------------------------------------ #
    # D5 Web UI + installable PWA static shell (registered after API routes)
    # ------------------------------------------------------------------ #
    if _WEB_DIR.is_dir():
        _icons_dir = _WEB_DIR / "icons"

        @app.get("/", include_in_schema=False)
        async def web_index() -> FileResponse:
            return FileResponse(
                _WEB_DIR / "index.html", media_type="text/html; charset=utf-8"
            )

        @app.get("/manifest.json", include_in_schema=False)
        async def web_manifest() -> FileResponse:
            return FileResponse(
                _WEB_DIR / "manifest.json",
                media_type="application/manifest+json; charset=utf-8",
            )

        @app.get("/sw.js", include_in_schema=False)
        async def web_service_worker() -> FileResponse:
            response = FileResponse(
                _WEB_DIR / "sw.js",
                media_type="application/javascript; charset=utf-8",
            )
            response.headers["Service-Worker-Allowed"] = "/"
            response.headers["Cache-Control"] = "no-cache"
            return response

        if _icons_dir.is_dir():
            app.mount(
                "/icons",
                StaticFiles(directory=str(_icons_dir)),
                name="web-icons",
            )
        app.mount("/static", StaticFiles(directory=str(_WEB_DIR)), name="web-static")

    return app


def _role_counts(ev: Any) -> dict[str, int]:
    counts: dict[str, int] = {}
    for rep in ev.reports:
        role = rep.source_role.value
        counts[role] = counts.get(role, 0) + 1
    return counts


# Default module-level app for `uvicorn auratracer_companion.server:app`.
app = create_app()
