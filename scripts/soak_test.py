#!/usr/bin/env python3
"""Multi-judge concurrent stability & fault-injection soak test.

Exercises non-LLM Companion endpoints concurrently and injects faults that
must return 4xx (never 5xx). Prints a JSON summary and exits non-zero when any
unhandled 5xx, connection error or unexpected status is observed.

Usage:
    .venv\\Scripts\\python.exe scripts\\soak_test.py --base-url http://127.0.0.1:8000 --duration-seconds 1800 --concurrency 4
    .venv\\Scripts\\python.exe scripts\\soak_test.py --duration-seconds 5 --concurrency 2
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from typing import Any

import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8000"
EVENT_ID = "ce-b529285c262b"
FALLBACK_OPML = """<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0">
  <head><title>fallback</title></head>
  <body>
    <outline text="IT之家" title="IT之家" type="rss" xmlUrl="https://www.ithome.com/rss/"/>
  </body>
</opml>
"""
MALFORMED_OPML = '<opml version="2.0"><body><outline text="broken" xmlUrl="https://example.invalid/feed"'


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return round(values[0], 2)
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(float(ordered[k]), 2)


async def _fetch_sample_opml(client: httpx.AsyncClient, base_url: str) -> str:
    try:
        res = await client.get(f"{base_url}/api/companion/sample-opml")
        if res.status_code == 200 and res.text.strip():
            return res.text
    except Exception:  # noqa: BLE001
        pass
    return FALLBACK_OPML


async def run_soak(
    *,
    base_url: str = DEFAULT_BASE_URL,
    duration_seconds: float = 30.0,
    concurrency: int = 4,
    client: httpx.AsyncClient | None = None,
    user_prefix: str = "soak",
    request_timeout: float = 20.0,
) -> dict[str, Any]:
    """Run the concurrent soak loop and return a JSON-serializable summary."""
    duration = max(0.0, float(duration_seconds))
    workers = max(1, int(concurrency))
    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(base_url=base_url, timeout=request_timeout)
    else:
        client_base = str(getattr(client, "base_url", "") or "").rstrip("/")
        if client_base:
            base_url = client_base
    base_url = base_url.rstrip("/")

    stats: dict[str, Any] = {
        "total_requests": 0,
        "ok_2xx": 0,
        "client_4xx": 0,
        "unhandled_5xx": 0,
        "unexpected_status": 0,
        "connection_errors": 0,
        "cycles_completed": 0,
        "per_endpoint": {},
        "fault_injection": {
            "malformed_opml": {"total": 0, "statuses": {}},
            "missing_header": {"total": 0, "statuses": {}},
        },
        "unexpected_details": [],
        "latencies_ms": [],
    }
    failures_lock = asyncio.Lock()

    def _record_endpoint(label: str, status_code: int | None, elapsed_ms: float) -> None:
        bucket = stats["per_endpoint"].setdefault(label, {
            "total": 0,
            "statuses": {},
            "max_ms": 0.0,
            "total_ms": 0.0,
        })
        bucket["total"] += 1
        key = str(status_code) if status_code is not None else "error"
        bucket["statuses"][key] = bucket["statuses"].get(key, 0) + 1
        bucket["max_ms"] = round(max(bucket["max_ms"], elapsed_ms), 2)
        bucket["total_ms"] = round(bucket["total_ms"] + elapsed_ms, 2)

    async def call(
        label: str,
        method: str,
        path: str,
        *,
        expect: str | int,
        fault_key: str | None = None,
        headers: dict[str, str] | None = None,
        json_body: Any | None = None,
    ) -> None:
        started = time.perf_counter()
        status_code: int | None = None
        try:
            res = await client.request(
                method,
                f"{base_url}{path}",
                headers=headers,
                json=json_body,
            )
            status_code = res.status_code
        except Exception as exc:  # noqa: BLE001
            stats["connection_errors"] += 1
            async with failures_lock:
                if len(stats["unexpected_details"]) < 50:
                    stats["unexpected_details"].append({
                        "label": label, "error": f"{type(exc).__name__}: {exc}"[:200],
                    })
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        stats["total_requests"] += 1
        stats["latencies_ms"].append(round(elapsed_ms, 2))
        _record_endpoint(label, status_code, elapsed_ms)
        if fault_key:
            fi = stats["fault_injection"][fault_key]
            fi["total"] += 1
            key = str(status_code) if status_code is not None else "error"
            fi["statuses"][key] = fi["statuses"].get(key, 0) + 1

        if status_code is None:
            return
        if status_code >= 500:
            stats["unhandled_5xx"] += 1
            async with failures_lock:
                if len(stats["unexpected_details"]) < 50:
                    stats["unexpected_details"].append({
                        "label": label, "path": path, "status": status_code,
                    })
            return
        if expect == "2xx":
            if 200 <= status_code < 300:
                stats["ok_2xx"] += 1
            else:
                stats["unexpected_status"] += 1
                async with failures_lock:
                    if len(stats["unexpected_details"]) < 50:
                        stats["unexpected_details"].append({
                            "label": label, "path": path, "status": status_code,
                            "expected": "2xx",
                        })
        elif expect == "4xx":
            if 400 <= status_code < 500:
                stats["client_4xx"] += 1
            else:
                stats["unexpected_status"] += 1
                async with failures_lock:
                    if len(stats["unexpected_details"]) < 50:
                        stats["unexpected_details"].append({
                            "label": label, "path": path, "status": status_code,
                            "expected": "4xx",
                        })
        elif isinstance(expect, int):
            if status_code == expect:
                if 200 <= status_code < 300:
                    stats["ok_2xx"] += 1
                elif 400 <= status_code < 500:
                    stats["client_4xx"] += 1
            else:
                stats["unexpected_status"] += 1
                async with failures_lock:
                    if len(stats["unexpected_details"]) < 50:
                        stats["unexpected_details"].append({
                            "label": label, "path": path, "status": status_code,
                            "expected": expect,
                        })

    sample_opml = await _fetch_sample_opml(client, base_url)
    deadline = time.monotonic() + duration

    async def worker(worker_id: int) -> None:
        user_id = f"{user_prefix}-{worker_id}"
        headers = {"X-Companion-User": user_id}
        cycle = 0
        while True:
            cycle += 1
            await call("health", "GET", "/health", expect="2xx")
            await call("root_html", "GET", "/", expect="2xx")
            await call("manifest_json", "GET", "/manifest.json", expect="2xx")
            await call("service_worker", "GET", "/sw.js", expect="2xx")
            await call("events", "GET", "/api/companion/events?limit=5", expect="2xx")
            await call(
                "read", "POST", "/api/companion/read", expect="2xx", headers=headers,
                json_body={
                    "event_id": EVENT_ID,
                    "up_to_source_name": "IT之家",
                    "read_at": "2026-11-06T12:00:00+00:00",
                },
            )
            await call("briefing", "GET", "/api/companion/briefing", expect="2xx", headers=headers)
            await call(
                "annotate", "GET", f"/api/companion/annotate/{EVENT_ID}", expect="2xx",
                headers=headers,
            )
            await call(
                "opml_audit", "POST", "/api/companion/opml-audit", expect="2xx",
                headers=headers,
                json_body={"opml_xml": sample_opml, "window_days": 30, "min_sample": 3},
            )
            await call("eval_summary", "GET", "/api/companion/eval-summary", expect="2xx")
            await call(
                "memory_export", "GET", "/api/companion/memory/export", expect="2xx",
                headers=headers,
            )
            # Fault injection: malformed OPML must be 4xx, never 5xx.
            await call(
                "fault_malformed_opml", "POST", "/api/companion/opml-audit",
                expect="4xx", fault_key="malformed_opml", headers=headers,
                json_body={"opml_xml": MALFORMED_OPML, "window_days": 30},
            )
            # Fault injection: missing X-Companion-User header must be 400.
            await call(
                "fault_missing_header", "GET", "/api/companion/briefing",
                expect=400, fault_key="missing_header",
            )
            await call(
                "memory_delete", "DELETE", "/api/companion/memory", expect="2xx",
                headers=headers,
            )
            stats["cycles_completed"] += 1
            if time.monotonic() >= deadline:
                break
            await asyncio.sleep(0)

    try:
        await asyncio.gather(*(worker(i) for i in range(workers)))
    finally:
        if owns_client:
            await client.aclose()

    latencies = stats["latencies_ms"]
    summary = {
        "schema": "auratracer-companion-soak-v1",
        "generated_at": _now_iso(),
        "base_url": base_url,
        "duration_seconds": duration,
        "concurrency": workers,
        "cycles_completed": stats["cycles_completed"],
        "total_requests": stats["total_requests"],
        "ok_2xx": stats["ok_2xx"],
        "client_4xx": stats["client_4xx"],
        "unhandled_5xx": stats["unhandled_5xx"],
        "unexpected_status": stats["unexpected_status"],
        "connection_errors": stats["connection_errors"],
        "fault_injection": stats["fault_injection"],
        "per_endpoint": stats["per_endpoint"],
        "latency_ms": {
            "mean": round(statistics.mean(latencies), 2) if latencies else 0.0,
            "p50": _percentile(latencies, 50),
            "p95": _percentile(latencies, 95),
            "max": round(max(latencies), 2) if latencies else 0.0,
        },
        "unexpected_details": stats["unexpected_details"],
    }
    summary["passed"] = (
        summary["total_requests"] > 0
        and summary["unhandled_5xx"] == 0
        and summary["unexpected_status"] == 0
        and summary["connection_errors"] == 0
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="AuraTracer Companion concurrent soak + fault injection test")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    duration = parser.add_mutually_exclusive_group()
    duration.add_argument("--duration-seconds", type=float, default=30.0)
    duration.add_argument("--minutes", type=float, help="Soak duration in minutes")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--user-prefix", default="soak")
    args = parser.parse_args(argv)
    summary = asyncio.run(run_soak(
        base_url=args.base_url,
        duration_seconds=args.minutes * 60 if args.minutes is not None else args.duration_seconds,
        concurrency=args.concurrency,
        user_prefix=args.user_prefix,
    ))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
