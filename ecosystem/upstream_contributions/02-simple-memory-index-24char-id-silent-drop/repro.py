#!/usr/bin/env python3
# Copyright 2026 AuraTracer Companion contributors
# SPDX-License-Identifier: Apache-2.0
"""Upstream repro #2: SimpleMemoryIndex silently drops IDs longer than 24 chars.

Run with the project virtualenv:
    .venv/Scripts/python.exe ecosystem/upstream_contributions/02-simple-memory-index-24char-id-silent-drop/repro.py
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

try:
    from openjiuwen.core.common.logging.log_config import configure_log_config
    configure_log_config({
        "backend": "loguru",
        "level": "WARNING",
        "defaults": {
            "level": "WARNING", "enqueue": False, "catch": False,
            "backtrace": False, "diagnose": False,
        },
        "sinks": {"console": {"target": "stderr", "level": "WARNING"}},
        "routes": {"*": ["console"]},
        "loggers": {"common": {"level": "WARNING"}, "agent": {"level": "WARNING"}},
    })
except Exception:  # noqa: BLE001
    pass

from openjiuwen.core.foundation.store.base_memory_index import MemoryDoc
from openjiuwen.core.foundation.store.index.simple_memory_index import SimpleMemoryIndex


class InMemoryKV:
    """Minimal async KV store required by SimpleMemoryIndex."""

    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    async def set(self, key: str, value: Any) -> None:
        if isinstance(value, (bytes, bytearray)):
            value = bytes(value).decode("utf-8")
        self.data[str(key)] = str(value)

    async def get(self, key: str) -> str | None:
        return self.data.get(str(key))

    async def mget(self, keys: list[str]) -> list[str | None]:
        return [self.data.get(str(k)) for k in keys]

    async def get_by_prefix(self, prefix: str) -> dict[str, str]:
        return {k: v for k, v in self.data.items() if k.startswith(prefix)}


class InMemoryVector:
    """Minimal async vector store stub (content is verified through KV)."""

    def __init__(self) -> None:
        self.docs: dict[str, list[dict[str, Any]]] = {}

    async def collection_exists(self, collection_name: str, **kwargs: Any) -> bool:
        return collection_name in self.docs

    async def create_collection(self, collection_name: str, schema: Any, **kwargs: Any) -> None:
        self.docs.setdefault(collection_name, [])

    async def add_docs(self, collection_name: str, docs: list[dict[str, Any]], **kwargs: Any) -> None:
        self.docs.setdefault(collection_name, []).extend(docs)

    async def list_collection_names(self) -> list[str]:
        return list(self.docs)

    async def search(self, *args: Any, **kwargs: Any) -> list[Any]:
        return []


class TinyEmbedding:
    async def embed_documents(self, texts: list[str], **kwargs: Any) -> list[list[float]]:
        return [[0.0, 0.0, 0.0, 0.0] for _ in texts]

    async def embed_query(self, text: str, **kwargs: Any) -> list[float]:
        return [0.0, 0.0, 0.0, 0.0]


async def main_async() -> bool:
    print("== AuraTracer Companion upstream repro #2 ==")
    print("title: SimpleMemoryIndex silently drops memory notes with IDs > 24 chars")
    print(f"_BYTE_NUM_PER_ID: {SimpleMemoryIndex._BYTE_NUM_PER_ID}")

    index = SimpleMemoryIndex(
        kv_store=InMemoryKV(),
        vector_store=InMemoryVector(),
        embedding_model=TinyEmbedding(),
    )
    scope = "companion"
    now = datetime.now(timezone.utc)
    short_id = "m" * 24
    long_id = "note-" + "m" * 29
    print(f"short_id length: {len(short_id)} ({short_id})")
    print(f"long_id  length: {len(long_id)} ({long_id})")

    await index.add_memories(
        "user-short", scope,
        [MemoryDoc(id=short_id, text="short id note", type="episodic_memory", timestamp=now)],
    )
    await index.add_memories(
        "user-long", scope,
        [MemoryDoc(id=long_id, text="long id note", type="episodic_memory", timestamp=now)],
    )

    listed_short = await index.list_memories("user-short", scope)
    listed_long = await index.list_memories("user-long", scope)
    direct_long = await index.get_by_id("user-long", scope, long_id)
    tracking_raw = await index._kv_store.get(
        index._kv_ids_key("user-long", scope)
    )
    print(f"list_memories(user-short) returned: {len(listed_short)} doc(s)")
    print(f"list_memories(user-long)  returned: {len(listed_long)} doc(s)")
    print(f"get_by_id(user-long, long_id) found: {direct_long is not None}")
    print(f"tracking key raw value length: {len(tracking_raw or '')} (not a multiple of 24: {len(tracking_raw or '') % 24 != 0})")
    print("note: LongTermMemory.get_user_mem_by_page -> SearchManager.list_user_mem -> SimpleMemoryIndex.list_memories")

    reproduced = (
        len(listed_short) == 1
        and len(listed_long) == 0
        and direct_long is not None
    )
    print(f"silent_drop_detected: {reproduced}")
    print(f"REPRODUCED: {reproduced}")
    return reproduced


def main() -> int:
    ok = asyncio.run(main_async())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
