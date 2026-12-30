"""Real openJiuwen LocalFunction tools exposed to Companion agents."""

from __future__ import annotations

import re
from typing import Any

from openjiuwen.core.foundation.tool import LocalFunction, ToolCard

from .corpus import AuraTracerCorpus, sanitize_public_payload
from .diff_engine import DiffThresholds, compute_version_diff, extract_claims
from .memory import CompanionMemory


def build_companion_tools(
    corpus: AuraTracerCorpus,
    memory: CompanionMemory,
    *,
    thresholds: DiffThresholds | None = None,
) -> dict[str, LocalFunction]:
    """Create the 4 real openJiuwen ``ToolCard`` + ``LocalFunction`` tools."""

    async def event_search(query: str = "", url: str = "", limit: int = 8) -> dict[str, Any]:
        lim = max(1, min(20, int(limit or 8)))
        hits = corpus.search_events(query=query, url=url, limit=lim)
        return sanitize_public_payload({
            "count": len(hits),
            "query": query,
            "url": url,
            "events": [
                {
                    "id": ev.id,
                    "title": ev.title,
                    "category": ev.category,
                    "category_id": ev.category_id,
                    "news_time": ev.news_time,
                    "latest_report_at": ev.latest_report_at,
                    "report_count": len(ev.reports),
                    "publisher_count": ev.publisher_count,
                    "content_revision": ev.content_revision,
                    "summary": ev.summary,
                }
                for ev in hits
            ],
        })

    async def event_version_diff(user_id: str, event_id: str) -> dict[str, Any]:
        ev = corpus.get_event(event_id)
        if ev is None:
            return {"error": f"EVENT_NOT_FOUND:{event_id}"}
        cursor = await memory.get_read_cursor(user_id, event_id)
        diff = compute_version_diff(ev, cursor, thresholds=thresholds)
        payload = diff.model_dump(mode="json")
        payload["cursor_found"] = cursor is not None
        return sanitize_public_payload(payload)

    async def evidence_lookup(event_id: str, query: str = "") -> dict[str, Any]:
        ev = corpus.get_event(event_id)
        if ev is None:
            return {"error": f"EVENT_NOT_FOUND:{event_id}", "claims": [], "reports": []}
        claims = extract_claims(ev, thresholds=thresholds)
        q = (query or "").strip().lower()
        no_match = False
        if q:
            # Space/punctuation separated multi-keyword queries ("Apple智能 中国 上线")
            # rank claims by how many distinct keywords they contain rather than
            # requiring the entire space-joined phrase to appear verbatim. Claims
            # with zero keyword hits are never included (no unrelated fallback).
            terms = [t for t in re.split(r"[\s,，。！？、；;：:（）()「」【】]+", q) if t]
            scored: list[tuple[int, int, Any]] = []
            for pos, c in enumerate(claims):
                hay = f"{c.text.lower()} {c.source_name.lower()}"
                exact = 1 if q in hay else 0
                hits = sum(1 for t in set(terms) if t in hay)
                if exact or hits:
                    scored.append((-(exact * 10 + hits), pos, c))
            scored.sort(key=lambda row: (row[0], row[1]))
            matched = [c.model_dump(mode="json") for _, _, c in scored]
            no_match = not matched
            # Never silently substitute unrelated top-10 claims for a failed
            # lookup: returning non-matching evidence invites hallucinated support.
            selected = matched[:40]
        else:
            selected = [c.model_dump(mode="json") for c in claims[:40]]
        claim_dicts: list[dict[str, Any]] = []
        for item in selected:
            row = dict(item)
            row["report_id"] = row.get("evidence_id")
            claim_dicts.append(row)
        reports = [corpus.public_report_dict(r) for r in ev.reports]
        return sanitize_public_payload({
            "event_id": ev.id,
            "title": ev.title,
            "summary": ev.summary,
            "content_revision": ev.content_revision,
            "claims": claim_dicts,
            "claim_count": len(claims),
            "returned_claim_count": len(claim_dicts),
            "query": query or "",
            "no_match": no_match,
            "fallback_used": False,
            "lookup_notice": (
                "查询词未命中当前事件任何证据句，已返回空 claims（未用其他片段顶替）。"
                "请更换关键词，或以空 query 获取公开依据列表。"
                if no_match else
                "仅使用 claims 与 reports 中有证据支撑的句子作答，不要超出引用范围推断。"
                "引用标记 [evidence: <report_id>|<url>] 必须使用 r- 开头的 report_id（claims[].report_id 或 reports[].id），不要用 clm_ 开头的 claim_id。"
            ),
            "reports": reports,
            "primary_sources": corpus.primary_sources_for_event(ev.id),
            "disagreements": ev.disagreements,
            "corrections": ev.corrections,
            "source_roles": {r.id: r.source_role.value for r in ev.reports},
            "read_cursors_note": "Use event_version_diff to compare with a user's read cursor.",
        })

    async def source_stats(event_id: str = "") -> dict[str, Any]:
        if event_id:
            stats = corpus.event_source_stats(event_id)
            if stats is None:
                return {"error": f"EVENT_NOT_FOUND:{event_id}"}
            return sanitize_public_payload({"scope": "event", **stats})
        stats = corpus.corpus_stats()
        return sanitize_public_payload({"scope": "corpus", **stats})

    specs: list[tuple[str, str, dict[str, Any], Any]] = [
        (
            "event_search",
            "按标题关键词、实体或报道链接在公开语料中检索事件，不返回原始正文。",
            {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "关键词或问题片段"},
                    "url": {"type": "string", "description": "报道原文链接（自动去除追踪参数）"},
                    "limit": {"type": "integer", "description": "返回数量上限（1-20）"},
                },
            },
            event_search,
        ),
        (
            "event_version_diff",
            "对比事件当前公开证据与用户已读游标（openJiuwen 记忆）计算新增事实、更正、口径提示、已读排除项与主来源。",
            {
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "用户标识"},
                    "event_id": {"type": "string", "description": "事件 ID"},
                },
                "required": ["user_id", "event_id"],
            },
            event_version_diff,
        ),
        (
            "evidence_lookup",
            "检索事件内的逐句可核验依据（claims、reports、原始来源角色、外链与更正）；query 未命中返回空 claims 与 no_match=True，不用无关片段顶替。",
            {
                "type": "object",
                "properties": {
                    "event_id": {"type": "string", "description": "事件 ID"},
                    "query": {"type": "string", "description": "可选关键词过滤"},
                },
                "required": ["event_id"],
            },
            evidence_lookup,
        ),
        (
            "source_stats",
            "统计事件或全量公开语料的来源角色分布（primary/syndicated/rewrite/unconfirmed 等）与时间范围。",
            {
                "type": "object",
                "properties": {
                    "event_id": {"type": "string", "description": "可选事件 ID；留空返回语料级统计"},
                },
            },
            source_stats,
        ),
    ]

    tools: dict[str, LocalFunction] = {}
    for name, desc, params, fn in specs:
        card = ToolCard(
            name=name,
            description=desc,
            input_params=params,
            stateless=False,
            idempotent=True,
        )
        tools[name] = LocalFunction(card=card, func=fn)
    return tools


COMPANION_TOOL_NAMES: tuple[str, ...] = (
    "event_search",
    "event_version_diff",
    "evidence_lookup",
    "source_stats",
)
