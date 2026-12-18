from __future__ import annotations

from openjiuwen.core.foundation.store import BaseKVStore, BaseMessageStore, BaseVectorStore
from openjiuwen.core.memory import LongTermMemory

from auratracer_companion.memory import (
    CompanionMemory,
    HashEmbedding,
    SQLiteKVStore,
    SQLiteMessageStore,
    SQLiteVectorStore,
)
from auratracer_companion.schema import ReadCursor
from conftest import run


def _cursor(user_id: str = "alice", event_id: str = "ce-b529285c262b") -> ReadCursor:
    return ReadCursor(
        user_id=user_id,
        event_id=event_id,
        seen_revision="ce-b529285c262b@r5:8d69117b9d03",
        seen_report_ids=["r-1", "r-2", "r-3", "r-4", "r-5"],
        seen_facts=["ExploitGym 相对提升 51%", "Firefox 81 个高危漏洞"],
        read_at="2026-11-06T12:00:00+00:00",
        source_name="IT之家",
        up_to_report_id="r-5",
    )


def test_sqlite_stores_are_real_openjiuwen_store_subclasses_and_live_in_one_db(tmp_path):
    db = tmp_path / "companion_memory.db"
    kv = SQLiteKVStore(db)
    vec = SQLiteVectorStore(db)
    msg = SQLiteMessageStore(db)
    try:
        assert isinstance(kv, BaseKVStore)
        assert isinstance(vec, BaseVectorStore)
        assert isinstance(msg, BaseMessageStore)
        emb = HashEmbedding()
        assert emb.dimension > 0
        assert len(run(emb.embed_query("GPT-6 Cyber"))) == emb.dimension
    finally:
        kv.close()
        vec.close()
        msg.close()
    assert db.exists()


def test_cursor_and_qa_turn_persist_through_real_openjiuwen_long_term_memory(tmp_path):
    db = tmp_path / "mem.db"
    memory = CompanionMemory(db)
    trace: list[dict] = []

    async def scenario():
        cursor = _cursor()
        await memory.save_read_cursor(cursor, trace=trace)
        status = await memory.memory_status()
        assert status["openjiuwen_memory_engine"].endswith("long_term_memory.LongTermMemory")
        assert status["registered_kv_is_sqlite"] is True
        assert status["registered_message_store_is_sqlite"] is True
        assert status["search_manager_ready"] is True
        assert any("SQLiteKVStore" in s for s in status["store_classes"])
        ltm = LongTermMemory()
        assert ltm.kv_store is memory.kv
        assert isinstance(ltm.kv_store, SQLiteKVStore)

        got = await memory.get_read_cursor("alice", cursor.event_id, trace=trace)
        assert got is not None
        assert got.seen_revision == cursor.seen_revision
        assert got.seen_report_ids == cursor.seen_report_ids
        assert got.source_name == "IT之家"

        note_id = await memory.record_qa_turn(
            user_id="alice",
            question="GPT-6 Cyber 后续有什么新增漏洞数据？",
            answer="Linux 内核 948 个漏洞 [证据: r-f453a925edc3f266cfcd1520]",
            event_id=cursor.event_id,
            citations=[{"evidence_id": "r-f453a925edc3f266cfcd1520", "source_url": "https://www.bleepingcomputer.com/x"}],
            session_id="conv-1",
            trace=trace,
        )
        assert len(note_id) == 24

        notes = await memory.search_qa_notes("alice", "Linux 内核 948 漏洞", trace=trace)
        assert notes and notes[0]["mem_id"] == note_id
        assert "948" in notes[0]["content"]
        assert notes[0]["type"] == "episodic_memory"
        history = await memory.get_history_messages("alice", session_id="conv-1")
        assert len(history) == 2
        assert history[0]["role"] == "user" and "GPT-6 Cyber" in history[0]["content"]
        assert history[1]["role"] == "assistant"

    run(scenario())
    methods = {(t["class_name"], t["method"]) for t in trace}
    assert ("LongTermMemory", "register_store") in methods
    assert ("LongTermMemory", "set_config") in methods
    assert ("VariableManager", "add_memories") in methods
    assert ("LongTermMemory", "get_variables") in methods
    assert ("LongTermMemory", "add_messages") in methods
    assert ("SimpleMemoryIndex", "add_memories") in methods
    assert ("LongTermMemory", "search_user_mem") in methods
    memory.close()

    # Process-restart semantics: reopen a brand-new CompanionMemory on same SQLite file.
    reopened = CompanionMemory(db)
    try:
        async def verify():
            got = await reopened.get_read_cursor("alice", "ce-b529285c262b")
            assert got is not None and got.seen_revision == "ce-b529285c262b@r5:8d69117b9d03"
            notes = await reopened.get_notes("alice")
            assert len(notes) == 1 and "948" in notes[0]["content"]
            hist = await reopened.get_history_messages("alice", session_id="conv-1")
            assert len(hist) == 2
            search = await reopened.search_qa_notes("alice", "GPT-6 Cyber 新增漏洞")
            assert len(search) == 1
            exported = await reopened.export_user_data("alice")
            assert len(exported["cursors"]) == 1
            assert len(exported["history_messages"]) == 2
            assert len(exported["notes"]) == 1
            assert exported["variables"]
            export_methods = {(t["class_name"], t["method"]) for t in exported["memory_trace"]}
            assert ("LongTermMemory", "get_user_mem_by_page") in export_methods
            assert ("LongTermMemory", "get_variables") in export_methods
        run(verify())
    finally:
        reopened.close()


def test_user_isolation_export_and_delete(tmp_path):
    db = tmp_path / "privacy.db"
    memory = CompanionMemory(db)

    async def scenario():
        await memory.save_read_cursor(_cursor("alice"))
        await memory.save_read_cursor(_cursor("bob", event_id="ce-78e822b168b7"))
        await memory.record_qa_turn(
            user_id="alice", question="Q1", answer="A1", event_id="ce-b529285c262b",
            citations=[], session_id="a1",
        )
        await memory.record_qa_turn(
            user_id="bob", question="Q2", answer="A2", event_id="ce-78e822b168b7",
            citations=[], session_id="b1",
        )
        alice = await memory.export_user_data("alice")
        bob = await memory.export_user_data("bob")
        assert len(alice["cursors"]) == 1 and alice["cursors"][0]["event_id"] == "ce-b529285c262b"
        assert len(bob["cursors"]) == 1 and bob["cursors"][0]["event_id"] == "ce-78e822b168b7"
        assert all("Q2" not in (m["content"] or "") for m in alice["history_messages"])
        assert all("Q1" not in n["content"] for n in bob["notes"])

        delete_trace: list[dict] = []
        deleted = await memory.delete_user_data("alice", trace=delete_trace)
        assert deleted["deleted"] is True
        assert deleted["deleted_variables"] == 1
        assert deleted["deleted_messages"] == 2
        assert deleted["deleted_notes"] == 1
        methods = {(t["class_name"], t["method"]) for t in delete_trace}
        assert ("LongTermMemory", "delete_variables") in methods
        assert ("LongTermMemory", "delete_messages_by_user_and_scope") in methods
        assert ("LongTermMemory", "delete_mem_by_user_id") in methods

        after = await memory.export_user_data("alice")
        assert after["cursors"] == []
        assert after["history_messages"] == []
        assert after["notes"] == []
        assert after["variables"] == {}
        # Bob's data is untouched
        bob_after = await memory.export_user_data("bob")
        assert len(bob_after["cursors"]) == 1
        assert len(bob_after["history_messages"]) == 2
        assert len(bob_after["notes"]) == 1

    run(scenario())
    memory.close()

    reopened = CompanionMemory(db)
    try:
        async def verify():
            assert await reopened.get_read_cursor("alice", "ce-b529285c262b") is None
            assert (await reopened.export_user_data("alice"))["notes"] == []
            assert await reopened.get_read_cursor("bob", "ce-78e822b168b7") is not None
        run(verify())
    finally:
        reopened.close()
