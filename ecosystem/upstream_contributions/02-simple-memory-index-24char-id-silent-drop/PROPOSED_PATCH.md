# Proposed patch — variable-length ID tracking with delimiter (or validation)

**Status:** 待提交 / 仓库内附完整源码与验证脚本

## Root cause

In `openjiuwen/core/foundation/store/index/simple_memory_index.py`:

- `_BYTE_NUM_PER_ID = 24`
- `_append_id(raw, mem_id)` simply returns `raw + mem_id` (no delimiter/padding).
- `_parse_all_ids(raw)` slices the concatenated string into fixed 24-char chunks.
- `_remove_id(raw, mem_id)` compares fixed 24-char chunks.

If `len(mem_id) != 24`, chunk boundaries no longer align with ID boundaries, so
`list_memories` resolves wrong KV keys and silently skips missing entries
(no error is raised). The same silent drop propagates to
`LongTermMemory.get_user_mem_by_page`.

## Minimal patch (backward-compatible)

Use an unambiguous delimiter for new tracking values and fall back to fixed-width
parsing for legacy data:

```diff
--- a/openjiuwen/core/foundation/store/index/simple_memory_index.py
+++ b/openjiuwen/core/foundation/store/index/simple_memory_index.py
@@
     _KV_PREFIX = "UMD"
     _KV_SEP = "/"
     _IDS_SUFFIX = "ids"
 
     _BYTE_NUM_PER_ID = 24
+    _ID_DELIMITER = "\x1f"
@@
     @staticmethod
     def _parse_all_ids(raw: str) -> list[str]:
+        if SimpleMemoryIndex._ID_DELIMITER in raw:
+            return [part for part in raw.split(SimpleMemoryIndex._ID_DELIMITER) if part]
+        if not raw:
+            return []
+        # Legacy fixed-width format (only 24-char IDs can be represented).
         n = len(raw) // SimpleMemoryIndex._BYTE_NUM_PER_ID
         return [raw[i * SimpleMemoryIndex._BYTE_NUM_PER_ID:(i + 1) * SimpleMemoryIndex._BYTE_NUM_PER_ID]
                 for i in range(n)]
 
     @staticmethod
     def _append_id(raw: str, mem_id: str) -> str:
-        return raw + mem_id
+        if not raw:
+            return mem_id
+        if SimpleMemoryIndex._ID_DELIMITER not in raw and len(raw) % SimpleMemoryIndex._BYTE_NUM_PER_ID == 0:
+            # Upgrade a legacy fixed-width list before appending.
+            raw = SimpleMemoryIndex._ID_DELIMITER.join(
+                SimpleMemoryIndex._parse_all_ids(raw)
+            )
+        return raw + SimpleMemoryIndex._ID_DELIMITER + mem_id
 
     @staticmethod
     def _remove_id(raw: str, mem_id: str) -> str:
+        if SimpleMemoryIndex._ID_DELIMITER in raw:
+            parts = [p for p in raw.split(SimpleMemoryIndex._ID_DELIMITER) if p and p != mem_id]
+            return SimpleMemoryIndex._ID_DELIMITER.join(parts)
         bpid = SimpleMemoryIndex._BYTE_NUM_PER_ID
         total = len(raw) // bpid
         for i in range(total):
             s, e = i * bpid, (i + 1) * bpid
             if raw[s:e] == mem_id:
                 return raw[:s] + raw[e:]
         return raw
```

Alternative minimal patch (if legacy format must remain untouched): validate ID
length in `add_memories` and raise a clear `ValueError` when
`len(doc.id) != 24` instead of silently corrupting the tracking list.

## Regression tests

```python
@pytest.mark.asyncio
async def test_simple_memory_index_roundtrips_arbitrary_id_lengths():
    index = SimpleMemoryIndex(kv, vector, embedding)
    ids = ["m" * 24, "note-" + "m" * 29, "qa-" + "x" * 40]
    await index.add_memories("u", "scope", [
        MemoryDoc(id=i, text=f"text-{i}", type="episodic_memory") for i in ids
    ])
    listed = await index.list_memories("u", "scope", limit=10)
    assert {doc.id for doc in listed} == set(ids)

    await index.delete_memories("u", "scope", [ids[1]])
    listed_after = await index.list_memories("u", "scope", limit=10)
    assert {doc.id for doc in listed_after} == {ids[0], ids[2]}
```

## Verification in this repository

- `repro.py` demonstrates the silent drop for a 34-char id while a 24-char id
  lists correctly; observed output is saved in `VERIFIED_OUTPUT.txt`.
- Downstream workaround: `src/auratracer_companion/memory.py` generates exactly
  24-char note ids (`note_id = f"qa{digest[:22]}"`, `mm{digest[:22]}`).
