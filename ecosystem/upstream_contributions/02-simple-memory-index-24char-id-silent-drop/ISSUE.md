# `SimpleMemoryIndex` 会静默丢弃长度不为 24 字符的记忆条目

双向同步： [GitHub #4367](https://github.com/openJiuwen-ai/agent-core/issues/4367) ↔ [GitCode #2938](https://gitcode.com/openJiuwen/agent-core/issues/2938)

**发现场景：** 智迹闻伴读（AuraTracer Companion，基于 `openjiuwen==0.1.20.post1` 构建）
**目标仓库：** `openJiuwen-ai/agent-core`
**复现版本：** `openjiuwen==0.1.20.post1`，Python 3.12（经核查，`develop@0.1.23` 仍存在相同实现）

## 问题摘要

`openjiuwen.core.foundation.store.index.simple_memory_index.SimpleMemoryIndex` 使用单个拼接字符串维护全部记忆 ID，并隐式假设每个 ID 固定为 `_BYTE_NUM_PER_ID = 24` 字符：

- `_append_id(raw, mem_id)` 直接返回 `raw + mem_id`，不加分隔符也不做填充/校验；
- `_parse_all_ids(raw)` 按固定 24 字符切片；
- `_remove_id(raw, mem_id)` 也按固定 24 字符切片匹配。

因此，一旦写入的 `mem_id` 长度不等于 24（例如常见 UUID、带前缀的 `qa-...` / `note-...`），索引边界即被破坏；`list_memories` 会去查不存在的 KV key 并静默跳过，不会报错。通过 `LongTermMemory`（`get_user_mem_by_page` → `SearchManager.list_user_mem` → `SimpleMemoryIndex.list_memories`）访问时，尽管数据实际已写入 KV 且 `get_by_id` 可以查到，但在列表/分页接口中会“凭空消失”。

## 复现环境

- `openjiuwen==0.1.20.post1`（且 `develop@0.1.23` 的 `simple_memory_index.py` 实现仍相同）
- Python 3.12

## 复现步骤

在仓库根目录运行，实测输出见 [VERIFIED_OUTPUT.txt](VERIFIED_OUTPUT.txt)。

```bash
python ecosystem/upstream_contributions/02-simple-memory-index-24char-id-silent-drop/repro.py
```

脚本使用内存版 `BaseKVStore` / `BaseVectorStore` / Embedding 桩实例化真实的 `SimpleMemoryIndex`，向两个用户分别写入：

- `user-short`：恰好 24 字符的 ID（`"m" * 24`）；
- `user-long`：34 字符的 ID（`"note-" + "m" * 29`）。

## 实际结果

- `SimpleMemoryIndex._BYTE_NUM_PER_ID` 为 `24`；
- `list_memories("user-short", scope)` 返回 `1` 条；
- `get_by_id("user-long", scope, long_id)` 可以查到已存储的 `MemoryDoc`（`True`）；
- `list_memories("user-long", scope)` 返回 `0` 条（静默丢弃），追踪键原始字符串长度为 `34`（不是 24 的倍数）。

## 期望结果

- 兼容变长 ID（写入、列表、删除均保持一致，并向后兼容历史 24 字符定长格式）；或者
- 若设计上严格要求 24 字符，则在 `add_memories` 写入时显式校验并抛出 `ValueError`，避免静默数据丢失。

## 影响与下游绕过方式

- 使用自然生成的 UUID 或带前缀字符串 ID 调用 `SimpleMemoryIndex` / `LongTermMemory.get_user_mem_by_page` 时，会导致导出、审计和分页浏览静默漏掉记忆条目。
- 下游项目（如智迹闻伴读）目前在应用层强制把笔记 ID 格式化为恰好 24 字符（如 `qa{digest[:22]}`、`mm{digest[:22]}`）作为临时规避。

## 建议修复方向（向后兼容）

使用明确分隔符（如 `\x1f`）记录变长 ID 列表，并在读取/追加/删除时自动兼容历史 24 字符定长格式（旧数据在无分隔符且长度为 24 整数倍时按旧格式解析，并在追加新 ID 时平滑升级）。同时补充包含 24 字符、超长 ID、短 ID 及旧格式升级、删除的单元测试。

> 我们将基于 `openJiuwen-ai/agent-core` 的 `develop` 分支提交最小修复与单元测试 PR 并关联本 Issue。

应用层实现见 `src/auratracer_companion/memory.py`。
