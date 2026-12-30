"""Pre-warm preset Q&A cache using the real openJiuwen live LLM pipeline.

Runs curated evidence-backed questions through CompanionAgentSystem.qa with
MAAS_API_KEY configured, persists ONLY non-abstained live-model answers whose
citations survived verifier checks, and writes data/qa_cache.json.

Usage (with MAAS_API_KEY in environment):
    PYTHONPATH=src python scripts/prewarm_qa_cache.py --out data/qa_cache.json

The generated entries are served by /api/companion/events/{id}/cached-qa with
explicit `answer_origin = "prewarmed_live_model_verified"` and `cached = True`
so the UI never mislabels a cached answer as a fresh live model call.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from auratracer_companion.corpus import AuraTracerCorpus
from auratracer_companion.memory import CompanionMemory
from auratracer_companion.evolving import load_default_thresholds
from auratracer_companion.team import CompanionAgentSystem

# Curated questions backed by concrete claims in data/seed_events.json.
CURATED: list[tuple[str, str]] = [
    ("ce-b529285c262b", "BleepingComputer 报道 Linux 内核存在多少个漏洞？"),
    ("ce-b529285c262b", "OpenAI 发布的 GPT-6 Cyber 在 Linux 内核发现了多少漏洞？"),
    ("ce-4a053072a645", "vivo S70 标准版 8GB+256GB 官方售价和国补后到手价分别是多少？"),
    ("ce-3e5f5304b3c4", "GPT-6.3 Astra 的 API 每百万 Token 输入和输出价格分别是多少？"),
    ("ce-f7bfa7ce8a1a", "小米 18 系列官方宣布何时发布？"),
    ("ce-148bcaa6503c", "GPT-6.3 Astra 相比前代在原生多模态能力上有什么变化？"),
    ("ce-2fd7c44a922f", "Anthropic 公布的 Claude Conjectures 项目目录规模和资助金额是多少？"),
    ("ce-78e822b168b7", "苹果 iOS 27.3 面向中国用户推出的 Apple 智能包含哪些功能？"),
]


async def run_prewarm(out_path: Path, timeout_seconds: float, eval_report: Path | None) -> dict:
    corpus = AuraTracerCorpus()
    thresholds, threshold_meta = load_default_thresholds(eval_report)
    with tempfile.TemporaryDirectory(prefix="companion-prewarm-mem-") as tmpdir:
        memory = CompanionMemory(Path(tmpdir) / "prewarm_memory.db")
        system = CompanionAgentSystem(corpus, memory, thresholds=thresholds)
        if system.llm_configured is not True and not system.llm_configured:
            raise SystemExit("MAAS_API_KEY is not configured; refusing to write fake prewarmed cache.")

        items: dict[str, list[dict]] = {}
        stats = {"attempted": 0, "kept": 0, "abstained_or_failed": 0}
        for event_id, question in CURATED:
            stats["attempted"] += 1
            try:
                resp = await asyncio.wait_for(
                    system.qa(user_id="prewarm-cache-bot", question=question, event_id=event_id),
                    timeout=timeout_seconds,
                )
            except Exception as exc:  # noqa: BLE001
                print(json.dumps({"status": "error", "event_id": event_id, "error": str(exc)[:160]}), flush=True)
                stats["abstained_or_failed"] += 1
                continue
            exec_mode = getattr(resp, "execution_mode", None) or ""
            citations = []
            for c in (getattr(resp, "citations", None) or []):
                citations.append(c.model_dump(mode="json") if hasattr(c, "model_dump") else dict(c))
            if getattr(resp, "abstained", False) or not getattr(resp, "sentences", None):
                print(json.dumps({"status": "abstained", "event_id": event_id, "mode": exec_mode}), flush=True)
                stats["abstained_or_failed"] += 1
                continue
            entry = {
                "event_id": event_id,
                "question": question,
                "answer": resp.answer,
                "sentences": list(resp.sentences),
                "citations": citations,
                "execution_mode": exec_mode,
                "answer_origin": "prewarmed_live_model_verified",
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }
            bucket = items.setdefault(event_id, [])
            if len(bucket) < 2:
                bucket.append(entry)
            stats["kept"] += 1
            print(json.dumps({"status": "kept", "event_id": event_id, "mode": exec_mode, "citations": len(citations)}, ensure_ascii=True), flush=True)

        doc = {
            "schema_version": "1.0",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "llm": system.llm_config.public_dict(),
            "thresholds": threshold_meta,
            "stats": stats,
            "note": "Real prewarmed openJiuwen live-model answers; served as cache with honest labels (never as fresh calls).",
            "items": items,
        }
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = out_path.with_suffix(out_path.suffix + ".tmp")
        tmp_out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp_out.replace(out_path)
        print(json.dumps({"done": True, "stats": stats, "events_cached": len(items), "out": str(out_path)}, ensure_ascii=True), flush=True)
        return doc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("data/qa_cache.json"))
    parser.add_argument("--timeout", type=float, default=120.0, help="Per-question timeout in seconds")
    parser.add_argument("--eval-report", type=Path, default=None)
    args = parser.parse_args()
    asyncio.run(run_prewarm(args.out, args.timeout, args.eval_report))


if __name__ == "__main__":
    main()
