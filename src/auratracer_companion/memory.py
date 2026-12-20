"""Lightweight SQLite-backed persistence wired into real openJiuwen Memory.

Verified against ``openjiuwen==0.1.20.post1``:

- ``openjiuwen.core.memory.LongTermMemory`` (singleton runtime memory engine)
- ``openjiuwen.core.foundation.store.base_kv_store.BaseKVStore``
- ``openjiuwen.core.foundation.store.base_vector_store.BaseVectorStore``
- ``openjiuwen.core.foundation.store.base_message_store.BaseMessageStore``
- ``openjiuwen.core.foundation.store.base_embedding.Embedding``
- ``SimpleMemoryIndex`` episodic/semantic memory documents
- ``VariableManager`` user variables (read cursors)

Environment quirks handled explicitly:
- ``aiosqlite`` is not installed, so the openJiuwen ``BaseDbStore`` SQLAlchemy
  async-engine path is intentionally replaced by a direct
  ``BaseMessageStore`` implementation backed by ``sqlite3``.
- In 0.1.20.post1 ``LongTermMemory.update_variables`` cannot create a brand-new
  variable (``VariableManager.update_user_variable`` early-returns when
  ``_check_exist`` is false), so cursors are written through the real
  ``VariableManager.add_memories`` batch API and read back through
  ``LongTermMemory.get_variables``.

No Milvus/Chroma server is used; everything lives in a single SQLite file
(``data/runtime/companion_memory.db`` by default).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from openjiuwen.core.foundation.llm.schema.config import ModelClientConfig, ModelRequestConfig
from openjiuwen.core.foundation.llm.schema.message import AssistantMessage, BaseMessage, UserMessage
from openjiuwen.core.foundation.store import (
    BaseKVStore,
    BaseMessageStore,
    BaseVectorStore,
)
from openjiuwen.core.foundation.store.base_embedding import Embedding
from openjiuwen.core.foundation.store.base_memory_index import MemoryDoc
from openjiuwen.core.foundation.store.base_message_store import MessageMetadata
from openjiuwen.core.foundation.store.base_vector_store import (
    CollectionSchema,
    VectorSearchResult,
)
from openjiuwen.core.foundation.store.kv.shelve_store import BasedKVStorePipeline
from openjiuwen.core.memory import LongTermMemory
from openjiuwen.core.memory.config.config import AgentMemoryConfig, MemoryEngineConfig
from openjiuwen.core.memory.manage.mem_model.memory_unit import MemoryType, VariableUnit

from .schema import ReadCursor

_DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_DB_PATH = _DEFAULT_REPO_ROOT / "data" / "runtime" / "companion_memory.db"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _trace(trace: list[dict[str, Any]] | None, **entry: Any) -> None:
    if trace is not None:
        trace.append({"timestamp": _now_iso(), **entry})


class _SQLiteMixin:
    """Shared thread-safe sqlite3 connection helper (WAL + busy timeout)."""

    def _init_conn(self, path: str, *, wal: bool = True) -> None:
        self.db_path = str(path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=15.0)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA busy_timeout=15000")
            if wal:
                try:
                    self._conn.execute("PRAGMA journal_mode=WAL")
                except sqlite3.OperationalError:
                    pass
            self._conn.commit()

    def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    def _fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass


class SQLiteKVStore(_SQLiteMixin, BaseKVStore):
    """Sqlite-backed openJiuwen ``BaseKVStore`` (kv table, optional expiry)."""

    def __init__(self, path: str | Path) -> None:
        self._init_conn(str(path))
        self._execute(
            "CREATE TABLE IF NOT EXISTS kv ("
            "k TEXT PRIMARY KEY, v BLOB, expires_at REAL)"
        )

    @staticmethod
    def _to_bytes(value: str | bytes) -> bytes:
        return value if isinstance(value, (bytes, bytearray)) else str(value).encode("utf-8")

    @staticmethod
    def _from_bytes(raw: Any) -> str | bytes | None:
        if raw is None:
            return None
        if isinstance(raw, memoryview):
            raw = raw.tobytes()
        if isinstance(raw, (bytes, bytearray)):
            try:
                return bytes(raw).decode("utf-8")
            except UnicodeDecodeError:
                return bytes(raw)
        return raw

    def _is_expired(self, row: sqlite3.Row) -> bool:
        expires_at = row["expires_at"]
        return expires_at is not None and expires_at <= time.time()

    async def set(self, key: str, value: str | bytes) -> None:
        self._execute(
            "INSERT OR REPLACE INTO kv(k, v, expires_at) VALUES (?, ?, NULL)",
            (str(key), self._to_bytes(value)),
        )

    async def exclusive_set(
        self, key: str, value: str | bytes, expiry: int | None = None
    ) -> bool:
        expires_at = time.time() + expiry if expiry else None
        with self._lock:
            row = self._conn.execute(
                "SELECT expires_at FROM kv WHERE k = ?", (str(key),)
            ).fetchone()
            if row is not None and not self._is_expired(row):
                return False
            self._conn.execute(
                "INSERT OR REPLACE INTO kv(k, v, expires_at) VALUES (?, ?, ?)",
                (str(key), self._to_bytes(value), expires_at),
            )
            self._conn.commit()
            return True

    async def get(self, key: str) -> str | bytes | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT v, expires_at FROM kv WHERE k = ?", (str(key),)
            ).fetchone()
            if row is None:
                return None
            if self._is_expired(row):
                self._conn.execute("DELETE FROM kv WHERE k = ?", (str(key),))
                self._conn.commit()
                return None
            return self._from_bytes(row["v"])

    async def exists(self, key: str) -> bool:
        return (await self.get(key)) is not None

    async def delete(self, key: str) -> None:
        self._execute("DELETE FROM kv WHERE k = ?", (str(key),))

    async def get_by_prefix(self, prefix: str) -> dict[str, str | bytes]:
        rows = self._fetchall(
            "SELECT k, v, expires_at FROM kv WHERE k LIKE ?", (str(prefix) + "%",)
        )
        now = time.time()
        out: dict[str, str | bytes] = {}
        for row in rows:
            if row["expires_at"] is not None and row["expires_at"] <= now:
                continue
            val = self._from_bytes(row["v"])
            if val is not None:
                out[str(row["k"])] = val
        return out

    async def delete_by_prefix(self, prefix: str, batch_size: Optional[int] = None) -> None:
        del batch_size
        self._execute("DELETE FROM kv WHERE k LIKE ?", (str(prefix) + "%",))

    async def mget(self, keys: list[str]) -> list[str | bytes | None]:
        out: list[str | bytes | None] = []
        for key in keys:
            out.append(await self.get(key))
        return out

    async def batch_delete(self, keys: list[str], batch_size: Optional[int] = None) -> int:
        del batch_size
        deleted = 0
        with self._lock:
            for key in keys:
                cur = self._conn.execute("DELETE FROM kv WHERE k = ?", (str(key),))
                deleted += cur.rowcount
            self._conn.commit()
        return deleted

    def pipeline(self) -> Any:
        async def execute(operations: list[tuple[Any, ...]]) -> list[Any]:
            results: list[Any] = []
            for op in operations:
                cmd = op[0]
                if cmd == "set":
                    await self.set(op[1], op[2])
                elif cmd == "get":
                    results.append(await self.get(op[1]))
                elif cmd == "exists":
                    results.append(await self.exists(op[1]))
                elif cmd == "delete":
                    await self.delete(op[1])
            return results

        return BasedKVStorePipeline(execute)


class SQLiteVectorStore(_SQLiteMixin, BaseVectorStore):
    """Sqlite-backed openJiuwen ``BaseVectorStore`` using pure-Python cosine."""

    def __init__(self, path: str | Path) -> None:
        self._init_conn(str(path))
        self._execute(
            "CREATE TABLE IF NOT EXISTS vec_collections ("
            "name TEXT PRIMARY KEY, schema TEXT, meta TEXT)"
        )
        self._execute(
            "CREATE TABLE IF NOT EXISTS vec_docs ("
            "collection TEXT NOT NULL, doc_id TEXT NOT NULL, embedding TEXT, "
            "text TEXT, fields TEXT, PRIMARY KEY(collection, doc_id))"
        )

    async def create_collection(self, collection_name: str, schema: Any, **kwargs: Any) -> None:
        del kwargs
        schema_text = (
            schema.model_dump_json()
            if hasattr(schema, "model_dump_json")
            else json.dumps(schema if isinstance(schema, dict) else {"fields": []})
        )
        self._execute(
            "INSERT OR REPLACE INTO vec_collections(name, schema, meta) VALUES (?, ?, ?)",
            (collection_name, schema_text, json.dumps({})),
        )

    async def delete_collection(self, collection_name: str, **kwargs: Any) -> None:
        del kwargs
        with self._lock:
            self._conn.execute("DELETE FROM vec_collections WHERE name = ?", (collection_name,))
            self._conn.execute("DELETE FROM vec_docs WHERE collection = ?", (collection_name,))
            self._conn.commit()

    async def collection_exists(self, collection_name: str, **kwargs: Any) -> bool:
        del kwargs
        row = self._fetchone(
            "SELECT 1 FROM vec_collections WHERE name = ?", (collection_name,)
        )
        return row is not None

    async def get_schema(self, collection_name: str, **kwargs: Any) -> CollectionSchema:
        del kwargs
        row = self._fetchone(
            "SELECT schema FROM vec_collections WHERE name = ?", (collection_name,)
        )
        if row is None:
            raise ValueError(f"collection not found: {collection_name}")
        return CollectionSchema.model_validate_json(row["schema"])

    async def add_docs(self, collection_name: str, docs: list[dict[str, Any]], **kwargs: Any) -> None:
        del kwargs
        with self._lock:
            for doc in docs:
                doc_id = str(doc.get("id") or uuid.uuid4().hex)
                embedding = doc.get("embedding") or doc.get("vector") or []
                text = str(doc.get("text") or "")
                extra = {
                    k: v
                    for k, v in doc.items()
                    if k not in ("id", "embedding", "vector", "text", "metadata")
                }
                if isinstance(doc.get("metadata"), dict):
                    extra.update(doc["metadata"])
                self._conn.execute(
                    "INSERT OR REPLACE INTO vec_docs(collection, doc_id, embedding, text, fields) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (
                        collection_name,
                        doc_id,
                        json.dumps(embedding),
                        text,
                        json.dumps(extra, ensure_ascii=False),
                    ),
                )
            self._conn.commit()

    @staticmethod
    def _cosine(a: list[float], b: list[float]) -> float:
        if not a or not b:
            return 0.0
        n = min(len(a), len(b))
        dot = sum(float(a[i]) * float(b[i]) for i in range(n))
        na = math.sqrt(sum(float(x) * float(x) for x in a[:n]))
        nb = math.sqrt(sum(float(x) * float(x) for x in b[:n]))
        if na == 0.0 or nb == 0.0:
            return 0.0
        return dot / (na * nb)

    async def search(
        self,
        collection_name: str,
        query_vector: list[float],
        vector_field: str,
        top_k: int = 5,
        filters: Optional[dict[str, Any]] = None,
        **kwargs: Any,
    ) -> list[VectorSearchResult]:
        del vector_field, kwargs
        rows = self._fetchall(
            "SELECT doc_id, embedding, text, fields FROM vec_docs WHERE collection = ?",
            (collection_name,),
        )
        results: list[VectorSearchResult] = []
        for row in rows:
            fields = json.loads(row["fields"] or "{}")
            if filters and any(fields.get(k) != v for k, v in filters.items()):
                continue
            try:
                embedding = json.loads(row["embedding"] or "[]")
            except json.JSONDecodeError:
                embedding = []
            score = self._cosine(query_vector, embedding)
            fields_out = dict(fields)
            fields_out["id"] = row["doc_id"]
            if row["text"]:
                fields_out.setdefault("text", row["text"])
            results.append(VectorSearchResult(score=score, fields=fields_out))
        results.sort(key=lambda r: r.score, reverse=True)
        return results[: max(1, int(top_k))]

    async def delete_docs_by_ids(self, collection_name: str, ids: list[str], **kwargs: Any) -> None:
        del kwargs
        with self._lock:
            for doc_id in ids:
                self._conn.execute(
                    "DELETE FROM vec_docs WHERE collection = ? AND doc_id = ?",
                    (collection_name, str(doc_id)),
                )
            self._conn.commit()

    async def delete_docs_by_filters(
        self, collection_name: str, filters: dict[str, Any], **kwargs: Any
    ) -> None:
        del kwargs
        rows = self._fetchall(
            "SELECT doc_id, fields FROM vec_docs WHERE collection = ?", (collection_name,)
        )
        to_delete = []
        for row in rows:
            fields = json.loads(row["fields"] or "{}")
            if all(fields.get(k) == v for k, v in (filters or {}).items()):
                to_delete.append(row["doc_id"])
        if to_delete:
            await self.delete_docs_by_ids(collection_name, to_delete)

    async def list_collection_names(self) -> list[str]:
        rows = self._fetchall("SELECT name FROM vec_collections ORDER BY name")
        return [str(r["name"]) for r in rows]

    async def update_schema(self, collection_name: str, operations: list[Any]) -> None:
        del collection_name, operations
        return None

    async def update_collection_metadata(
        self, collection_name: str, metadata: dict[str, Any]
    ) -> None:
        self._execute(
            "UPDATE vec_collections SET meta = ? WHERE name = ?",
            (json.dumps(metadata), collection_name),
        )

    async def get_collection_metadata(self, collection_name: str) -> dict[str, Any]:
        row = self._fetchone(
            "SELECT meta FROM vec_collections WHERE name = ?", (collection_name,)
        )
        if row is None or not row["meta"]:
            return {}
        try:
            return json.loads(row["meta"])
        except json.JSONDecodeError:
            return {}


class SQLiteMessageStore(_SQLiteMixin, BaseMessageStore):
    """Sqlite-backed openJiuwen ``BaseMessageStore`` (replaces db_store path)."""

    def __init__(self, path: str | Path) -> None:
        self._init_conn(str(path))
        self._execute(
            "CREATE TABLE IF NOT EXISTS memory_messages ("
            "message_id TEXT PRIMARY KEY, user_id TEXT, scope_id TEXT, session_id TEXT, "
            "role TEXT, content TEXT, timestamp TEXT)"
        )
        self._execute(
            "CREATE TABLE IF NOT EXISTS memory_meta (k TEXT PRIMARY KEY, v TEXT)"
        )

    def _add(self, message_add: dict[str, Any]) -> str:
        message: BaseMessage = message_add["message"]
        mid = "msg_" + uuid.uuid4().hex[:20]
        content = message.content
        if not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False)
        ts = message_add.get("timestamp") or datetime.now(timezone.utc)
        ts_text = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)
        self._execute(
            "INSERT INTO memory_messages(message_id, user_id, scope_id, session_id, role, content, timestamp) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                mid,
                str(message_add.get("user_id") or ""),
                str(message_add.get("scope_id") or ""),
                str(message_add.get("session_id") or ""),
                str(getattr(message, "role", "") or ""),
                content,
                ts_text,
            ),
        )
        return mid

    @staticmethod
    def _row_to_pair(row: sqlite3.Row) -> tuple[BaseMessage, MessageMetadata]:
        ts_raw = str(row["timestamp"] or "")
        try:
            ts = datetime.fromisoformat(ts_raw)
        except ValueError:
            ts = datetime.now(timezone.utc)
        message = BaseMessage(content=row["content"], role=row["role"])
        meta = MessageMetadata(
            message_id=row["message_id"],
            user_id=row["user_id"],
            scope_id=row["scope_id"],
            session_id=row["session_id"],
            timestamp=ts,
            message_type=row["role"],
        )
        return message, meta

    async def add_message(self, message_add: dict[str, Any]) -> str:
        return self._add(message_add)

    async def add_messages(self, message_adds: list[dict[str, Any]]) -> list[str]:
        return [self._add(m) for m in message_adds]

    async def get_message_by_id(self, message_id: str) -> tuple[BaseMessage, MessageMetadata]:
        row = self._fetchone(
            "SELECT * FROM memory_messages WHERE message_id = ?", (message_id,)
        )
        if row is None:
            raise ValueError(f"message not found: {message_id}")
        return self._row_to_pair(row)

    async def get_messages(
        self,
        message_filter: dict[str, Any],
        limit: int = 10,
        order_by: str = "timestamp",
        order_direction: str = "desc",
    ) -> list[tuple[BaseMessage, MessageMetadata]]:
        allowed_order = {"timestamp", "role", "user_id", "scope_id", "session_id"}
        order_col = order_by if order_by in allowed_order else "timestamp"
        direction = "DESC" if str(order_direction).upper() == "DESC" else "ASC"
        clauses = ["1=1"]
        params: list[Any] = []
        for key in ("user_id", "scope_id", "session_id", "role"):
            value = message_filter.get(key)
            if value is not None:
                clauses.append(f"{key} = ?")
                params.append(value)
        if message_filter.get("start_time"):
            clauses.append("timestamp >= ?")
            params.append(str(message_filter["start_time"]))
        if message_filter.get("end_time"):
            clauses.append("timestamp <= ?")
            params.append(str(message_filter["end_time"]))
        sql = (
            "SELECT * FROM memory_messages WHERE "
            + " AND ".join(clauses)
            + f" ORDER BY {order_col} {direction}, message_id {direction} LIMIT ?"
        )
        params.append(int(limit))
        rows = self._fetchall(sql, tuple(params))
        return [self._row_to_pair(r) for r in rows]

    async def update_message(self, message_id: str, content: Any) -> bool:
        text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
        cur = self._execute(
            "UPDATE memory_messages SET content = ? WHERE message_id = ?",
            (text, message_id),
        )
        return cur.rowcount > 0

    async def delete_message_by_id(self, message_id: str) -> bool:
        cur = self._execute(
            "DELETE FROM memory_messages WHERE message_id = ?", (message_id,)
        )
        return cur.rowcount > 0

    async def delete_messages(self, message_filter: dict[str, Any]) -> int:
        clauses = ["1=1"]
        params: list[Any] = []
        for key in ("user_id", "scope_id", "session_id", "role"):
            value = message_filter.get(key)
            if value is not None:
                clauses.append(f"{key} = ?")
                params.append(value)
        cur = self._execute(
            "DELETE FROM memory_messages WHERE " + " AND ".join(clauses), tuple(params)
        )
        return int(cur.rowcount)

    async def count_messages(self, message_filter: dict[str, Any]) -> int:
        clauses = ["1=1"]
        params: list[Any] = []
        for key in ("user_id", "scope_id", "session_id", "role"):
            value = message_filter.get(key)
            if value is not None:
                clauses.append(f"{key} = ?")
                params.append(value)
        row = self._fetchone(
            "SELECT COUNT(*) AS n FROM memory_messages WHERE " + " AND ".join(clauses),
            tuple(params),
        )
        return int(row["n"]) if row else 0

    async def get_schema_version(self) -> int | None:
        row = self._fetchone("SELECT v FROM memory_meta WHERE k = 'schema_version'")
        return int(row["v"]) if row else None

    async def set_schema_version(self, version: int) -> None:
        self._execute(
            "INSERT OR REPLACE INTO memory_meta(k, v) VALUES ('schema_version', ?)",
            (str(version),),
        )


class HashEmbedding(Embedding):
    """Deterministic local embedding (no external model/service needed)."""

    def __init__(self, dim: int = 96) -> None:
        self._dim = dim

    @property
    def dimension(self) -> int:
        return self._dim

    def _vector(self, text: str) -> list[float]:
        vec = [0.0] * self._dim
        s = str(text or "").lower()
        tokens = re.findall(r"[a-z0-9]+|[^\s\W]+", s)
        for tok in tokens:
            h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
            vec[h % self._dim] += 1.0
        for i in range(max(0, len(s) - 1)):
            bigram = s[i : i + 2]
            h = int(hashlib.md5(bigram.encode("utf-8")).hexdigest(), 16)
            vec[h % self._dim] += 0.4
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    async def embed_query(self, text: str, **kwargs: Any) -> list[float]:
        del kwargs
        return self._vector(text)

    async def embed_documents(
        self, texts: list[str], batch_size: Optional[int] = None, **kwargs: Any
    ) -> list[list[float]]:
        del batch_size, kwargs
        return [self._vector(t) for t in texts]


def _safe_var_name(event_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]", "_", str(event_id or ""))
    return f"cursor__{cleaned}"


class CompanionMemory:
    """User-facing memory facade over real openJiuwen ``LongTermMemory``."""

    scope_id = "companion"
    backend_name = "sqlite+openjiuwen.LongTermMemory"

    def __init__(self, db_path: str | Path | None = None, *, scope_id: str = "companion") -> None:
        data_dir = os.environ.get("COMPANION_DATA_DIR")
        env_db = os.environ.get("COMPANION_MEMORY_DB") or os.environ.get("AURATRACER_MEMORY_DB")
        if not env_db and data_dir:
            env_db = str(Path(data_dir) / "companion_memory.db")
        path = db_path or env_db or _DEFAULT_DB_PATH
        self.db_path = Path(path)
        self.scope_id = scope_id
        self.kv = SQLiteKVStore(self.db_path)
        self.vector = SQLiteVectorStore(self.db_path)
        self.messages = SQLiteMessageStore(self.db_path)
        self.embedding = HashEmbedding()
        self._ltm: LongTermMemory | None = None
        self._ready = False

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    async def ensure_ready(self, trace: list[dict[str, Any]] | None = None) -> LongTermMemory:
        ltm = LongTermMemory()
        if self._ready and self._ltm is ltm and ltm.kv_store is self.kv:
            return ltm
        # LongTermMemory is a process-wide Singleton: when tests / restarts
        # open a new SQLite file, re-bind its stores to this instance's SQLite
        # backends.
        if hasattr(ltm, "_scope_config"):
            ltm._scope_config.clear()
        if hasattr(ltm, "_scope_embedding"):
            ltm._scope_embedding.clear()
        # register_plugin() only sets memory_index when it is None; reset it so
        # a reopened SQLite DB binds fresh stores instead of stale closed ones.
        if hasattr(ltm, "memory_index"):
            ltm.memory_index = None
        await ltm.register_store(
            kv_store=self.kv,
            vector_store=self.vector,
            message_store=self.messages,
            embedding_model=self.embedding,
        )
        ltm.set_config(
            MemoryEngineConfig(
                default_model_cfg=ModelRequestConfig(model_name="companion-memory-offline"),
                default_model_client_cfg=ModelClientConfig(
                    client_id="companion-memory",
                    client_provider="openai",
                    api_key="memory-extraction-disabled",
                    api_base="http://127.0.0.1:9/v1",
                ),
            )
        )
        if ltm.memory_index is not None:
            ltm.memory_index.set_embedding_model(self.embedding)
        self._ltm = ltm
        self._ready = True
        _trace(
            trace,
            backend="openjiuwen",
            class_name="LongTermMemory",
            method="register_store",
            stores=[type(self.kv).__name__, type(self.vector).__name__, type(self.messages).__name__],
            note="sqlite-only lightweight stores; no Milvus/Chroma server",
        )
        _trace(
            trace,
            backend="openjiuwen",
            class_name="LongTermMemory",
            method="set_config",
            note="MemoryEngineConfig with apply-scope models; gen_mem disabled for deterministic persistence",
        )
        return ltm

    def close(self) -> None:
        self.kv.close()
        self.vector.close()
        self.messages.close()
        self._ready = False
        self._ltm = None

    # ------------------------------------------------------------------ #
    # Read cursors (openJiuwen user variables)
    # ------------------------------------------------------------------ #
    async def save_read_cursor(
        self, cursor: ReadCursor, trace: list[dict[str, Any]] | None = None
    ) -> ReadCursor:
        ltm = await self.ensure_ready(trace)
        var_name = _safe_var_name(cursor.event_id)
        payload = json.dumps(cursor.model_dump(mode="json"), ensure_ascii=False)
        unit = VariableUnit(variable_name=var_name, variable_mem=payload)
        await ltm.variable_manager.add_memories(
            cursor.user_id,
            self.scope_id,
            {MemoryType.VARIABLE.value: [unit]},
            llm=None,
        )
        _trace(
            trace,
            backend="openjiuwen",
            class_name="VariableManager",
            method="add_memories",
            user_id=cursor.user_id,
            variable=var_name,
            note="workaround: LongTermMemory.update_variables cannot create new variables in 0.1.20.post1",
        )
        return cursor

    async def get_read_cursor(
        self,
        user_id: str,
        event_id: str,
        trace: list[dict[str, Any]] | None = None,
    ) -> ReadCursor | None:
        ltm = await self.ensure_ready(trace)
        var_name = _safe_var_name(event_id)
        values = await ltm.get_variables(var_name, user_id=user_id, scope_id=self.scope_id)
        _trace(
            trace,
            backend="openjiuwen",
            class_name="LongTermMemory",
            method="get_variables",
            user_id=user_id,
            variable=var_name,
        )
        raw = values.get(var_name) if isinstance(values, dict) else None
        if not raw:
            return None
        try:
            return ReadCursor.model_validate(json.loads(raw))
        except (json.JSONDecodeError, ValueError):
            return None

    async def list_read_cursors(
        self, user_id: str, trace: list[dict[str, Any]] | None = None
    ) -> list[ReadCursor]:
        ltm = await self.ensure_ready(trace)
        values = await ltm.get_variables(None, user_id=user_id, scope_id=self.scope_id)
        _trace(
            trace,
            backend="openjiuwen",
            class_name="LongTermMemory",
            method="get_variables",
            user_id=user_id,
            variable="*",
        )
        cursors: list[ReadCursor] = []
        if isinstance(values, dict):
            for key, raw in values.items():
                if not str(key).startswith("cursor__") or not raw:
                    continue
                try:
                    cursors.append(ReadCursor.model_validate(json.loads(raw)))
                except (json.JSONDecodeError, ValueError):
                    continue
        cursors.sort(key=lambda c: (c.read_at or "", c.event_id), reverse=True)
        return cursors

    # ------------------------------------------------------------------ #
    # Episodic Q&A notes + conversation turn history
    # ------------------------------------------------------------------ #
    async def record_qa_turn(
        self,
        *,
        user_id: str,
        question: str,
        answer: str,
        event_id: str | None = None,
        citations: list[dict[str, Any]] | None = None,
        session_id: str = "companion-qa",
        trace: list[dict[str, Any]] | None = None,
    ) -> str:
        ltm = await self.ensure_ready(trace)
        session_id = session_id or "companion-qa"
        messages: list[BaseMessage] = [
            UserMessage(content=f"Q: {question}"),
            AssistantMessage(content=f"A: {answer}"),
        ]
        await ltm.add_messages(
            messages,
            AgentMemoryConfig(),
            user_id=user_id,
            scope_id=self.scope_id,
            session_id=session_id,
            gen_mem=False,
        )
        _trace(
            trace,
            backend="openjiuwen",
            class_name="LongTermMemory",
            method="add_messages",
            user_id=user_id,
            session_id=session_id,
            gen_mem=False,
            note="persisted user/assistant messages via SqlMessageStore-compatible BaseMessageStore",
        )
        digest = hashlib.sha1(
            f"{user_id}|{event_id or ''}|{question}|{answer}".encode("utf-8")
        ).hexdigest()
        # SimpleMemoryIndex tracks ids in fixed 24-char slots -> IDs MUST be 24 chars.
        note_id = f"qa{digest[:22]}"
        note_text = f"Q: {question}\nA: {answer}"[:2000]
        fields = {
            "kind": "qa_note",
            "event_id": event_id or "",
            "session_id": session_id,
            "citations": json.dumps(citations or [], ensure_ascii=False),
        }
        doc = MemoryDoc(
            id=note_id,
            text=note_text,
            type=MemoryType.EPISODIC_MEMORY.value,
            timestamp=datetime.now(timezone.utc),
            fields=fields,
        )
        if ltm.memory_index is not None:
            ltm.memory_index.set_embedding_model(self.embedding)
            await ltm.memory_index.add_memories(
                user_id, self.scope_id, [doc]
            )
        _trace(
            trace,
            backend="openjiuwen",
            class_name="SimpleMemoryIndex",
            method="add_memories",
            user_id=user_id,
            memory_id=note_id,
            memory_type=MemoryType.EPISODIC_MEMORY.value,
            note="episodic Q&A note stored in SQLite KV + vector collection",
        )
        return note_id

    async def search_qa_notes(
        self,
        user_id: str,
        query: str,
        *,
        limit: int = 3,
        trace: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        ltm = await self.ensure_ready(trace)
        if ltm.memory_index is not None:
            ltm.memory_index.set_embedding_model(self.embedding)
        try:
            results = await ltm.search_user_mem(
                query=query,
                num=max(1, int(limit)),
                user_id=user_id,
                scope_id=self.scope_id,
                threshold=0.05,
            )
        except Exception:  # noqa: BLE001
            results = []
        _trace(
            trace,
            backend="openjiuwen",
            class_name="LongTermMemory",
            method="search_user_mem",
            user_id=user_id,
            query=query[:120],
            result_count=len(results or []),
        )
        rows: list[dict[str, Any]] = []
        for item in results or []:
            info = item.mem_info
            mem_type = info.type.value if hasattr(info.type, "value") else str(info.type)
            rows.append({
                "mem_id": info.mem_id,
                "content": info.content,
                "type": mem_type,
                "score": round(float(item.score), 4),
                "timestamp": info.timestamp.isoformat() if info.timestamp else None,
            })
        return rows

    async def record_episodic_note(
        self,
        user_id: str,
        text: str,
        *,
        memory_type: str = "episodic_memory",
        fields: dict[str, Any] | None = None,
        trace: list[dict[str, Any]] | None = None,
    ) -> str:
        """Generic real openJiuwen SimpleMemoryIndex write (used by tests/clients)."""
        ltm = await self.ensure_ready(trace)
        digest = hashlib.sha1(
            f"{user_id}|{text}|{time.time()}".encode("utf-8")
        ).hexdigest()
        note_id = f"mm{digest[:22]}"  # 24 chars: SimpleMemoryIndex slot width
        doc = MemoryDoc(
            id=note_id,
            text=str(text)[:4000],
            type=memory_type,
            timestamp=datetime.now(timezone.utc),
            fields=fields or {},
        )
        if ltm.memory_index is not None:
            ltm.memory_index.set_embedding_model(self.embedding)
            await ltm.memory_index.add_memories(user_id, self.scope_id, [doc])
        _trace(
            trace,
            backend="openjiuwen",
            class_name="SimpleMemoryIndex",
            method="add_memories",
            user_id=user_id,
            memory_id=note_id,
            memory_type=memory_type,
        )
        return note_id

    async def get_history_messages(
        self,
        user_id: str,
        *,
        session_id: str | None = None,
        limit: int = 50,
        trace: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        ltm = await self.ensure_ready(trace)
        if session_id:
            messages = await ltm.get_recent_messages(
                user_id=user_id,
                scope_id=self.scope_id,
                session_id=session_id,
                num=max(1, int(limit)),
            )
            _trace(
                trace,
                backend="openjiuwen",
                class_name="LongTermMemory",
                method="get_recent_messages",
                user_id=user_id,
                session_id=session_id,
                result_count=len(messages or []),
            )
            return [
                {"role": getattr(m, "role", ""), "content": getattr(m, "content", "")}
                for m in messages or []
            ]
        if ltm.message_manager is not None and getattr(ltm.message_manager, "store", None) is not None:
            pairs = await ltm.message_manager.store.get_messages(
                {"user_id": user_id, "scope_id": self.scope_id},
                limit=max(1, int(limit)),
                order_direction="asc",
            )
        else:
            pairs = []
        _trace(
            trace,
            backend="openjiuwen",
            class_name="SQLiteMessageStore",
            method="get_messages",
            user_id=user_id,
            result_count=len(pairs or []),
            note="openJiuwen BaseMessageStore.get_messages",
        )
        out: list[dict[str, Any]] = []
        for message, meta in pairs or []:
            out.append({
                "role": getattr(message, "role", ""),
                "content": getattr(message, "content", ""),
                "session_id": getattr(meta, "session_id", ""),
                "timestamp": meta.timestamp.isoformat() if getattr(meta, "timestamp", None) else "",
            })
        return out

    async def get_notes(
        self,
        user_id: str,
        *,
        limit: int = 100,
        memory_type: MemoryType = MemoryType.UNKNOWN,
        trace: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        ltm = await self.ensure_ready(trace)
        infos = await ltm.get_user_mem_by_page(
            user_id=user_id,
            scope_id=self.scope_id,
            page_size=max(1, int(limit)),
            page_idx=1,
            memory_type=memory_type,
        )
        _trace(
            trace,
            backend="openjiuwen",
            class_name="LongTermMemory",
            method="get_user_mem_by_page",
            user_id=user_id,
            result_count=len(infos or []),
        )
        rows: list[dict[str, Any]] = []
        for info in infos or []:
            mem_type = info.type.value if hasattr(info.type, "value") else str(info.type)
            rows.append({
                "mem_id": info.mem_id,
                "content": info.content,
                "type": mem_type,
                "timestamp": info.timestamp.isoformat() if info.timestamp else None,
            })
        return rows

    # ------------------------------------------------------------------ #
    # Privacy export / delete
    # ------------------------------------------------------------------ #
    async def export_user_data(
        self, user_id: str, trace: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        local_trace: list[dict[str, Any]] = trace if trace is not None else []
        ltm = await self.ensure_ready(local_trace)
        values = await ltm.get_variables(None, user_id=user_id, scope_id=self.scope_id)
        _trace(
            local_trace,
            backend="openjiuwen",
            class_name="LongTermMemory",
            method="get_variables",
            user_id=user_id,
            variable="*",
            note="raw user variables including cursor__* read cursors",
        )
        cursors = await self.list_read_cursors(user_id, local_trace)
        messages = await self.get_history_messages(user_id, limit=500, trace=local_trace)
        notes = await self.get_notes(user_id, limit=200, trace=local_trace)
        return {
            "user_id": user_id,
            "scope_id": self.scope_id,
            "exported_at": _now_iso(),
            "backend": {
                "name": self.backend_name,
                "db_path": str(self.db_path),
                "openjiuwen_classes": [
                    "openjiuwen.core.memory.LongTermMemory",
                    "openjiuwen.core.foundation.store.base_kv_store.BaseKVStore",
                    "openjiuwen.core.foundation.store.base_vector_store.BaseVectorStore",
                    "openjiuwen.core.foundation.store.base_message_store.BaseMessageStore",
                ],
            },
            "cursors": [c.model_dump(mode="json") for c in cursors],
            "variables": values if isinstance(values, dict) else {},
            "history_messages": messages,
            "notes": notes,
            "memory_trace": local_trace,
        }

    async def delete_read_cursor(
        self,
        user_id: str,
        event_id: str,
        trace: list[dict[str, Any]] | None = None,
    ) -> bool:
        """Delete only a single event's read cursor for the given user/scope."""
        local_trace: list[dict[str, Any]] = trace if trace is not None else []
        ltm = await self.ensure_ready(local_trace)
        var_name = _safe_var_name(event_id)
        values = await ltm.get_variables([var_name], user_id=user_id, scope_id=self.scope_id)
        existed = isinstance(values, dict) and var_name in values and values.get(var_name) is not None
        await ltm.delete_variables([var_name], user_id=user_id, scope_id=self.scope_id)
        _trace(
            local_trace,
            backend="openjiuwen",
            class_name="LongTermMemory",
            method="delete_variables",
            user_id=user_id,
            event_id=event_id,
            var_name=var_name,
            existed=existed,
        )
        return existed

    async def delete_user_data(
        self, user_id: str, trace: list[dict[str, Any]] | None = None
    ) -> dict[str, Any]:
        local_trace: list[dict[str, Any]] = trace if trace is not None else []
        ltm = await self.ensure_ready(local_trace)
        # Count what will be deleted first.
        values = await ltm.get_variables(None, user_id=user_id, scope_id=self.scope_id)
        var_names = list(values.keys()) if isinstance(values, dict) else []
        notes_before = await self.get_notes(
            user_id, limit=500, memory_type=MemoryType.UNKNOWN, trace=local_trace
        )
        messages_before = await self.get_history_messages(
            user_id, limit=1000, trace=local_trace
        )
        if var_names:
            await ltm.delete_variables(var_names, user_id=user_id, scope_id=self.scope_id)
            _trace(
                local_trace,
                backend="openjiuwen",
                class_name="LongTermMemory",
                method="delete_variables",
                user_id=user_id,
                deleted=len(var_names),
            )
        await ltm.delete_messages_by_user_and_scope(user_id, self.scope_id)
        _trace(
            local_trace,
            backend="openjiuwen",
            class_name="LongTermMemory",
            method="delete_messages_by_user_and_scope",
            user_id=user_id,
        )
        await ltm.delete_mem_by_user_id(user_id, self.scope_id)
        _trace(
            local_trace,
            backend="openjiuwen",
            class_name="LongTermMemory",
            method="delete_mem_by_user_id",
            user_id=user_id,
        )
        return {
            "user_id": user_id,
            "scope_id": self.scope_id,
            "deleted": True,
            "deleted_at": _now_iso(),
            "deleted_variables": len(var_names),
            "deleted_messages": len(messages_before),
            "deleted_notes": len(notes_before),
            "memory_trace": local_trace,
        }

    async def memory_status(self) -> dict[str, Any]:
        ltm = await self.ensure_ready()
        return {
            "backend": self.backend_name,
            "db_path": str(self.db_path),
            "scope_id": self.scope_id,
            "store_classes": [
                f"{type(self.kv).__module__}.{type(self.kv).__name__} (BaseKVStore)",
                f"{type(self.vector).__module__}.{type(self.vector).__name__} (BaseVectorStore)",
                f"{type(self.messages).__module__}.{type(self.messages).__name__} (BaseMessageStore)",
            ],
            "openjiuwen_memory_engine": f"{type(ltm).__module__}.{type(ltm).__name__}",
            "registered_kv_is_sqlite": ltm.kv_store is self.kv,
            "registered_message_store_is_sqlite": ltm.message_manager is not None,
            "search_manager_ready": ltm.search_manager is not None,
        }


def run_async(coro: Any) -> Any:
    """Helper for sync contexts (tests / CLI): run a coroutine to completion."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()
