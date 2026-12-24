# Upstream Issue: `SimpleMemoryIndex` silently drops memory notes whose IDs exceed 24 bytes

**Status:** 已提交 https://github.com/openJiuwen-ai/agent-core/issues/4367 / 仓库内附完整复现脚本与验证输出
**Target upstream:** `github.com/openJiuwen-ai/agent-core` (openJiuwen core)
**Observed version:** `openjiuwen==0.1.20.post1`, Python 3.12

## Summary

`openjiuwen.core.foundation.store.index.simple_memory_index.SimpleMemoryIndex`
stores ID tracking as one concatenated string separated implicitly by a fixed
width of `_BYTE_NUM_PER_ID = 24` characters. `_append_id` appends the raw
`mem_id` without padding or delimiter, while `_parse_all_ids` slices the raw
string into fixed 24-character chunks. Any memory note whose ID is not exactly
24 characters corrupts the chunk boundaries; `list_memories` then looks up
non-existent IDs and silently skips them. Through `LongTermMemory`
(`get_user_mem_by_page` → `SearchManager.list_user_mem` →
`SimpleMemoryIndex.list_memories`) the note disappears from listings even though
it was stored successfully in the KV store and is still retrievable by
`get_by_id`.

## Environment

- `openjiuwen==0.1.20.post1`
- Python 3.12

## Steps to reproduce

Run the standalone script:

```bash
python ecosystem/upstream_contributions/02-simple-memory-index-24char-id-silent-drop/repro.py
```

The script instantiates the real `SimpleMemoryIndex` with in-memory stub
`BaseKVStore` / `BaseVectorStore` / embedding objects, adds two memory documents
under separate users:

- user `user-short`: id of exactly 24 chars (`"m" * 24`) — visible in listing;
- user `user-long`: id of 34 chars (`"note-" + "m" * 29`) — silently dropped.

## Actual result

- `_BYTE_NUM_PER_ID` is `24`.
- `get_by_id(user-long, scope, long_id)` returns the stored `MemoryDoc`.
- `list_memories(user-long, scope)` returns `[]` (silent drop) because
  `_parse_all_ids` slices the 34-char ID into a 24-char key that does not exist.
- Same for `get_user_mem_by_page` because it relies on the same `list_memories`
  implementation.

## Expected result

- IDs of any length (within documented limits, e.g. VARCHAR(256) collection
  schema) are stored, listed and deleted consistently; or IDs are validated to
  exactly `_BYTE_NUM_PER_ID` at write time with a clear error instead of silent
  data loss.

## Impact

- Any caller using `SimpleMemoryIndex` or `LongTermMemory.get_user_mem_by_page`
  with naturally generated UUIDs / prefixed string IDs (e.g. `qa-...`,
  `memory-...`) silently loses notes from list and pagination APIs, breaking
  export/audit and memory browsing.
- Downstream workaround: AuraTracer Companion pads note IDs to exactly 24 chars
  (`src/auratracer_companion/memory.py`, `record_qa_turn` / `record_episodic_note`,
  comment: "SimpleMemoryIndex tracks ids in fixed 24-char slots -> IDs MUST be 24 chars").
