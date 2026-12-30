# 技术方案深度说明（AuraTracer Companion v9）

[AuraTracer Companion](https://github.com/yklbigdata/auratracer-companion-demo)（Apache-2.0，已公开开源）。离线验证 `pytest -v`：**60 passed**。

本文逐项对应仓库真实实现与真实测试结果，说明「伴读」如何基于
`openjiuwen==0.1.20.post1` 完成任务规划、记忆持久化、护栏、双人共识、
OPML 审计与离线评测调优，并如实列出能力边界。

---

## 1. 任务规划与 4 工具 ReAct 循环

### 1.1 智能体与提示词

`src/auratracer_companion/team.py` 定义三个真实
`openjiuwen.core.single_agent.agents.react_agent.ReActAgent`：

| 角色 | AgentCard id / name | 系统提示词常量 | 专用工具 |
|---|---|---|---|
| Reader 核读员 | `companion-reader` / 伴读核读员 | `READER_SYSTEM_PROMPT` | 全部 4 个工具 |
| Verifier 核验员 | `companion-verifier` / 核验员 | `VERIFIER_SYSTEM_PROMPT` | 全部 4 个工具（主用 `evidence_lookup`） |
| Critic 挑刺员 | `companion-critic` / 挑刺员 | `CRITIC_SYSTEM_PROMPT` | 全部 4 个工具（主用 `source_stats` / `evidence_lookup`） |

`CompanionAgentSystem._build_agent()` 中：

1. `AgentCard(id=..., name=..., description=...)`；
2. `agent.configure(ReActAgentConfig(..., max_iterations=6))`；
3. `agent.add_prompt_builder_section(f"companion_{role}_prompt", system_prompt, priority=60)`；
4. 对 `COMPANION_TOOL_NAMES` 中每个工具执行
   `agent.ability_manager.add_ability(tool.card, tool)`；
5. `agent.set_llm(self.model)`；
6. `rail = CompanionHarnessRail(role=role, max_annotations=3)` 并
   `await agent.register_rail(rail)`。

Reader 提示词要求：先调用工具核实事件/已读版本差异/来源角色；
每个事实句单独一行并以 `[evidence: <report_id>|<http(s) URL>]` 结尾；
没有证据必须拒答；不得把已读旧事实说成「最新进展/新增/首次突破」；
转载或自动改写不得称为「一手材料」；不得删除/隐藏报道或披露私有正文。

### 1.2 四个真实 `LocalFunction` 工具

`src/auratracer_companion/tools.py :: build_companion_tools()` 返回 4 个
`openjiuwen.core.foundation.tool.LocalFunction`（`ToolCard` 声明 JSON Schema）：

| 工具名 | 输入参数 | 行为 | 返回要点 |
|---|---|---|---|
| `event_search` | `query`, `url`, `limit`(1–20) | 按标题/摘要/实体/报道链接检索公开语料；URL 先 `canonicalize_url` 去追踪参数 | `count`, `events[]`（无 `content_text`） |
| `event_version_diff` | `user_id`, `event_id` | 读取该用户 `ReadCursor`，调用 `compute_version_diff` | `status`, `new_facts`, `corrections`, `caveats`, `excluded_already_read`, `primary_sources` |
| `evidence_lookup` | `event_id`, `query` | 抽取逐句 claims 并按关键词（支持多词匹配）过滤；无命中返回空 `claims` 且 `no_match=true`（不静默回退塞入前 10 条）；附全部公开 reports、来源角色、更正与分歧 | `claims`（含 `report_id`）, `no_match`, `reports`, `primary_sources`, `source_roles` |
| `source_stats` | `event_id`(可选) | 事件或全量语料的来源角色分布、域名 Top 榜、语言与时间范围 | `source_role_counts`, `top_domains`, `first_news_time`, `latest_news_time` |

测试 `tests/test_rails_and_team.py::test_all_four_tools_are_real_local_functions_and_invocable_via_react_tool_calling`
直接断言 4 个对象均为 `LocalFunction`、`tool.card.name` 与描述存在，并通过真实
`ReActAgent` 工具调用循环验证 openJiuwen 能实际触发四个工具。

### 1.3 工作流编排与任务规划

`ensure_agents()` 创建真实 `openjiuwen.Workflow`（`WorkflowCard(id="companion-qa-workflow")`）：

```text
Start → reader(_StageComponent) → verifier(_StageComponent) → critic(_StageComponent) → End
```

`qa()` 的规划顺序：

1. `_resolve_event_id(question, event_id)`：显式 `event_id` 优先，否则从问句正则提取
   `ce-[a-z0-9]+` 或 12 位 hex，再回退 `corpus.search_events(query, limit=1)`；
2. 读取 `memory.get_read_cursor(user_id, event_id)` 与
   `memory.search_qa_notes(user_id, question, limit=2)` 组装 `memory_context`
   （已读来源、revision、已读报道数与历史问答笔记相似度分数）；
3. 以 `create_workflow_session(session_id=...)` 调用 `workflow.invoke({"payload": payload})`；
4. Reader 输出经 `_parse_candidates()` 解析：按行拆句、提取
   `[evidence: <id>|<url>]` 标记、校验 `report_id ∈ event.reports` 且 URL 规范化后与报道一致；
5. Verifier 与 Critic 分别调用各自 `ReActAgent` 并输出 JSON verdicts；
6. 严格二元共识门（见第 4 节）；
7. `memory.record_qa_turn(...)` 持久化问答轮次与情景笔记；
8. 返回 `QAResponse`，包含 `answer`、`sentences`、`citations`、`abstentions`、
   `team_audit`（`TeamAuditTrace`）、`rail_trace`（`RailExecutionTrace`）与 `memory_trace`。

### 1.4 确定性事实抽取（不依赖 LLM）

`diff_engine.py :: extract_claims()` 优先使用公开投影的 `article_sections`
（`sentences[].cites/evidence_ids`、`items[]`），对没有结构化分节的真实事件
（例如 `ce-b529285c262b`）回退到：

- 公开 `summary` 分句，按数字/词元重合匹配到最相关报道；
- 每篇报道 `title`；
- 报道 URL slug 中显式编码的数字发现（如
  `finds-81-firefox-flaws-948-linux-bugs` → 「Firefox 81 个漏洞」「Linux 内核 948 个漏洞」）。

每条 `DiffFact` 携带 `claim_id`、`evidence_id`、`source_url`、`source_role`、
`is_caveat`（自报/基准/受限范围等口径词）与 `is_correction`（更正/澄清/撤回等词）。
缓存 `_CLAIMS_CACHE` 按事件 id/revision/报道集合/阈值参数生成键，保证同一投影可复现。

### 1.5 antdigital/ling-3.2-air 模型配置与独立用量账本

`src/auratracer_companion/llm_config.py`：

- 自动选择时，`load_llm_config()` 优先使用 `MAAS_API_KEY`，连接
  `https://maas-api.antdigital.com/v1`，模型 ID 为 `ling-3.2-air`，
  `temperature=0.2`、`max_tokens=4096`，关闭推理模式。
- 缺少 MaaS 密钥时可用 `SUBQ_API_KEY` 回退到 `subq-savant-1.4`。
  显式指定 `COMPANION_LLM_PROVIDER` 为 `antdigital` 或 `subq` 时仅使用所选渠道。
- `UsageLedgerModel(Model)` 是真实 `openjiuwen.core.foundation.llm.Model` 子类，
  覆写 `invoke` / `stream` 并在每次调用后向独立账本
  `data/runtime/demo-usage.jsonl` 追加时间戳、模型、用量、工具调用数与延迟；
- 所选渠道缺少密钥时 `build_subq_model()` 抛出
  `LLMNotConfiguredError`，`POST /api/companion/qa` 返回 `503 LLM_NOT_CONFIGURED`
  （fail-closed）；
- 离线测试模型 `ScriptedChatModel` / `ScriptedCompanionModel` 始终标记
  `execution_mode="openjiuwen_test_model"`，不会伪装成真实 LLM 输出。

---

## 2. `LongTermMemory` 与 SQLite 持久化

`src/auratracer_companion/memory.py :: CompanionMemory` 以单 SQLite 文件承载
openJiuwen `LongTermMemory` 的全部依赖抽象：

| openJiuwen 抽象 | 仓库实现 | 存储内容 |
|---|---|---|
| `BaseKVStore` | `SQLiteKVStore` | `kv(k, v, expires_at)`：变量、SimpleMemoryIndex UMD 键等 |
| `BaseVectorStore` | `SQLiteVectorStore` | `vec_collections` / `vec_docs`，纯 Python 余弦相似度 |
| `BaseMessageStore` | `SQLiteMessageStore` | `memory_messages`：用户/助手问答消息 + `MessageMetadata` |
| `Embedding` | `HashEmbedding(dim=96)` | 确定性本地哈希 embedding（无外部模型/服务） |
| `LongTermMemory` | `CompanionMemory.ensure_ready()` | `register_store(kv_store, vector_store, message_store, embedding_model)` |

关键实现细节（均为真实适配 openJiuwen `0.1.20.post1` 行为）：

- `LongTermMemory` 是进程级单例；测试或重启切换 SQLite 文件时，`ensure_ready()` 会清理
  `_scope_config` / `_scope_embedding`、重置 `memory_index=None` 后重新 `register_store`；
- 已读游标：`LongTermMemory.update_variables` 在 `0.1.20.post1` 无法创建新变量
  （`VariableManager.update_user_variable` 在变量不存在时提前返回），因此
  `save_read_cursor` 通过真实 `VariableManager.add_memories` 批量写入 `VariableUnit`，
  读取使用 `LongTermMemory.get_variables`（`memory_trace` 如实记录该 workaround）；
- 情景问答笔记：写入 `ltm.memory_index.add_memories`（`SimpleMemoryIndex`），
  并用 `ltm.search_user_mem(query, threshold=0.05)` 召回；由于上游
  `SimpleMemoryIndex._BYTE_NUM_PER_ID = 24` 固定槽位缺陷，笔记 id 显式生成 24 字符
  （`qa{digest[:22]}`、`mm{digest[:22]}`），详见
  `ecosystem/upstream_contributions/02-simple-memory-index-24char-id-silent-drop/`；
- 历史消息：`ltm.add_messages(..., gen_mem=False)` 与 `get_recent_messages`；
- 用户数据导出/删除：`export_user_data` 汇总 cursors/variables/history_messages/notes；
  `delete_user_data` 调用 `delete_variables`、`delete_messages_by_user_and_scope`、
  `delete_mem_by_user_id`，测试 `tests/test_memory_persistence.py::test_user_isolation_export_and_delete` 验证用户隔离与删除；
- 数据库路径优先级：显式参数 → `COMPANION_MEMORY_DB` → `AURATRACER_MEMORY_DB` →
  `COMPANION_DATA_DIR/companion_memory.db` → 默认 `data/runtime/companion_memory.db`。

测试 `test_memory_persistence.py` 共 3 个：验证存储类均为真实 openJiuwen 基类子类、
游标与 QA 轮次真实持久化、用户隔离与导出删除。

---

## 3. `CompanionHarnessRail`：R1–R4 生命周期护栏

`src/auratracer_companion/rails.py :: CompanionHarnessRail(AgentRail)` 继承真实
`openjiuwen.core.single_agent.rail.base.AgentRail`，由 openJiuwen ReAct 运行时自动调用：

| 钩子 / 方法 | 真实行为 | 对应规则 |
|---|---|---|
| `init(agent)` | 记录 `rail_registered_on = f"{type(agent).__name__}:{agent_card_id}"` | 注册证明 |
| `before_invoke` | 计数、写入 `ctx.extra["harness_rules"]` 与角色 | R1–R4 上下文 |
| `after_invoke` | 对 `ctx.inputs.result` 做 `strip_private_content_text`，发现私有字段记违规并替换 | **R4** |
| `before_model_call` / `after_model_call` | 计数；扫描 `response.content` 中的 `content_text` 并替换为 `[REDACTED_PRIVATE_FIELD]`；记录工具调用名 | **R4** |
| `before_tool_call` / `after_tool_call` | 计数；同时净化 `ctx.inputs.tool_result` 与 `ctx.inputs.tool_msg.content`（避免上游只改 `tool_result` 不同步到模型的问题） | **R4** |
| `enforce_annotations(annotations, valid_report_ids)` | 要求 `evidence_id ∈ 事件 report id` 且 `source_url` 为 `http(s)`；超过 3 条截断 | **R2 / R3** |
| `enforce_qa(sentences, valid_report_ids, report_roles)` | 剔除未引用句；对 `syndicated`/`generated_rewrite` 中的「一手」字样替换为「聚合转述（非官方一手）」，其他非 primary 的「一手材料/官方一手」同样降级 | **R2 / R4** |
| `enforce_diff(diff, valid_report_ids, challenged_claim_ids)` | 剔除无效引用 claim；被 Verifier/Critic 质疑的 claim 移入 `excluded_already_read` 并标 `challenged` | **R2 / R4** |
| `validate_report_preservation(all_ids, output_ids)` | 缺少任何报道 id 即记录 `R1:hidden_or_deleted_reports:...` | **R1** |
| `snapshot_trace()` | 输出全部钩子计数、违规列表、观测工具调用，写入 API 响应用于审计 | 可审计性 |

`strip_private_content_text(value)` 递归处理 `dict/list/tuple`，并对 JSON 字符串或
Python 字面量字符串做解析后净化（`content_text`、`raw_content_text`、
`original_content_text`、`full_text`、`article_body`、`body_html`、`*_content_text`）。

自动化验证：

- `test_harness_rail_hooks_invoked_by_openjiuwen_react_agent`：断言真实 ReActAgent
  触发的 8 个钩子序列、计数与 `rail_registered_on == "ReActAgent:rail-test-agent"`；
- `test_rail_r4_strips_private_content_text_from_tool_result_seen_by_model`：验证
  工具返回的私有字段不会进入第二次模型调用的 tool message；
- `test_rail_enforcement_helpers_r1_r2_r3_r4`：验证 R1/R2/R3/R4 确定性执行器；
- `test_team_qa_verifier_critic_consensus_and_rail_proofs`：完整问答返回
  `rail_trace` 与 `team_audit.rails`。

---

## 4. Verifier / Critic 严格二元共识

### 4.1 Verifier（逐句引用核验）

`VERIFIER_SYSTEM_PROMPT` 要求调用 `evidence_lookup` 后只输出
`{"verdicts":[{"index":0,"verdict":"accept"|"reject","reason":"..."}]}`。
`CompanionAgentSystem._run_verifier_stage()` 同时执行确定性核验
`_run_verifier_deterministic()`：

- `evidence_id` 必须存在于当前事件 `valid_report_ids`；
- `source_url` 必须以 `http://` 或 `https://` 开头；
- 候选句非空；URL 与对应报道原文 URL 规范化后必须匹配；
- `evidence_support_check` 证据支持门禁（`evidence_by_report` 提供被引报道的公开抽取证据句）：要求候选句与被引证据的主题相似度（`fact_similarity >= 0.30`）或 token 覆盖（`>= 0.45`）达标，且候选句中不得出现被引证据里不存在的多位数/小数/百分比数字（`unsupported_number_in_candidate` 直接拒答）。

为适配真实模型输出波动而不放宽安全边界：

- Reader 提示词要求引用 `[evidence: <report_id>|<url>]` 紧跟句末同一行，且使用 `r-` 开头的 `report_id`（`claims[].report_id` / `reports[].id`）；若模型误填 `clm_` claim_id，解析层仅在能映射到本事件真实报道（先按规范化 URL、再按 `claim_id` 映射表）时归一到 `report.id`，否则仍判无效。引用单独成行时并入上一句末尾。
- Verifier / Critic 输出若因全角冒号或个别缺引号导致整体 JSON 解析失败，使用保守文本恢复仅提取显式包含 `index` 与合法 `verdict` 的条目，其余未明确给出的 index 仍按缺失处理（fail-closed）。
- 全句被拒（`abstained=true`）时不调用情景记忆写入（`memory_persisted=false`），避免拒答内容污染后续个人化记忆。

最终单句判定：`accept = (model_verdict == "accept") and deterministic.ok`；
模型输出缺失或不可解析时一律 `reject`（**fail-closed**）。

### 4.2 Critic（旧闻回收 + 来源角色漂白）

`CRITIC_SYSTEM_PROMPT` 与 `_run_critic_deterministic()` 检查两类高风险错误：

1. **旧事实伪装成新进展**：从 `compute_version_diff` 的 `excluded_already_read`
   与 `cursor.seen_facts` 取已读事实文本；先剥离「最新进展/新增/首次/突破/最新/刚发布」
   等新进展词，再调用 `diff_engine.fact_is_covered`（token 覆盖 + Jaccard + 数字锚定）；
   带新进展词且被覆盖、或带「已读/此前/旧闻/复述/previously read」且被覆盖的句子 reject；
2. **来源角色漂白**：`syndicated` / `generated_rewrite` 或其他非 `primary` 报道句中出现
   「一手材料 / 官方一手 / primary source」时 reject。

模型 verdict 与确定性判定取逻辑 AND；缺失 verdict 默认 reject（fail-closed）。

### 4.3 二共识门

`qa()` 中仅当 `verifier == accept AND critic == accept AND rail_safe` 时保留句子：

- 保留句生成 `answer` 行：`{text} [证据: {evidence_id} | {source_url}]`，
  对应 `Citation` 含来源名、角色标签、发布时间与标题；
- 未通过句进入 `abstentions[]`，携带 `verifier` / `critic` verdict 与原因、
  `consensus: "rejected_strict_binary_gate"`；
- 全部被拒时 `answer = "基于当前可核验证据，无法确认该问题，已按 fail-closed 规则拒答。"`；
- 无 `MAAS_API_KEY` 与 `SUBQ_API_KEY` 且未注入测试模型时，`POST /api/companion/qa` 返回
  `503 LLM_NOT_CONFIGURED`，不编造输出（测试
  `tests/test_api_server.py::test_qa_fails_closed_when_llm_not_configured`）。

---

## 5. OPML 30 天信源审计数学

实现：`src/auratracer_companion/opml_audit.py`，端点 `POST /api/companion/opml-audit`
（支持 multipart 文件上传、JSON `opml_xml` 或原始 XML 请求体）。

### 5.1 解析与安全

- 字节上限 `MAX_OPML_BYTES = 1_000_000`，超限返回 413 `OPML_TOO_LARGE`；
- 显式拒绝 `<!DOCTYPE` / `<!ENTITY`（防 XXE / billion laughs），返回 400
  `OPML_UNSAFE_XML_DECLARATION`；
- 仅接受 UTF-8（含 BOM）解码；根元素必须是 `opml` 或 `outline`；
- 只接受 `xmlUrl` / `htmlUrl` 为 `http(s)` 的 outline；
- 按规范化 URL（去 `utm_*`/`spm`/`from` 等追踪参数）或 domain 去重，统计
  `duplicates_removed` 与 `warnings`。

### 5.2 指标定义（严格区分匹配数与样本量）

设锚点时间 `anchor_time = corpus.anchor_now`（由 `seed_events.json` 的
`data_as_of = 2026-12-18T13:33:47+00:00` 解析），窗口 `window_days` 默认 30
（夹取 1–365），`min_sample` 默认 3（夹取 1–1000）。

对每个订阅源域名 `d`：

- **样本量 `sample_size`**：窗口 `[anchor - window_days, anchor]` 内，语料中
  `rep.domain == d` 的报道条数（一篇报道计 1）；
- **匹配文章数 `match_count`**：窗口内至少含 1 条 `domain == d` 报道的事件数；
- **滞后中位数 `median_lag_minutes`**：对每个匹配事件，取该域名在本事件全部带时间戳
  报道中的最早时间 `first_dt`，与事件全部报道的最早时间 `earliest_dt` 相减：
  `lag = max(0, (first_dt - earliest_dt).total_seconds() / 60)`，再取所有匹配事件 lag 的中位数。
  这避免把「转载源晚于首发源」误判为「领先」。

评级（`rating`）：

| 条件 | `rating` | `median_lag_minutes` | 说明 |
|---|---|---|---|
| `sample_size < min_sample` | `insufficient_sample` | `null` | **只列出、不评价**，不计算中位数 |
| 无匹配文章 | `no_match` | `null` | 窗口内未匹配到语料文章 |
| 有匹配但缺可用时间戳 | `insufficient_sample` | `null` | 只列出、不评价 |
| 其他 | `rated` | 中位数（保留 2 位） | 输出 `matched_event_ids` 与前 5 条 `examples` |

响应 `contract` 字段显式声明 `match_count` / `sample_size` /
`unrated_when_insufficient_sample=true` / `lag_reference`。

测试：`tests/test_opml_audit.py`（4 个）覆盖解析安全与去重、样例 OPML 指标与
`match_count/sample_size` 分离、窗口可配置、bytes 输入与无匹配处理。

---

## 6. D6 64 案例真实事件评测与 RSI 阈值调优

实现：`src/auratracer_companion/evolving.py`，脚本 `scripts/run_eval_rsi.py`，
数据 `data/eval_dataset.json`，报告 `data/eval_report.json` 与 `docs/eval_report.md`。

### 6.1 数据集与零泄漏划分

- 来源：`data/seed_events.json` 的 21 个真实公开事件（真实 event_id / report_id /
  URL 追踪参数变体 / 时间戳 / 来源角色 / 公开投影 claim 文本），不含私有 `content_text`；
- 规模：**64 条案例** = train **40** + held-out test **24**；
- 类型分布：`duplicate` 21、`duplicate_negative_match` 13、`new_fact` 22、`correction` 8；
- 划分：`random.Random(20261218).shuffle(sorted(event_ids))` 按 `event_id` 划分
  13 个 train 事件 / 8 个 test 事件，`event_id_overlap=[]`，`leakage_verified=true`；
- 评测器：真实
  `openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator.batch_evaluate`
  （`Case` 来自 `openjiuwen.agent_evolving.dataset`，指标为 `Metric` 子类：
  `MatchAccuracyMetric`、`SubstantiveFalseDupRateMetric`、`CorrectionMissRateMetric`、
  `RepeatOpenReductionMetric`）。

### 6.2 四个指标

| 指标 | 方向 | 定义 |
|---|---|---|
| `match_accuracy` | ↑ | URL(规范化)/标题 Jaccard 探针是否解析到期望事件（负例期望 `null`） |
| `substantive_false_dup_rate` | ↓ | 实质更新（非重复类）被误判为 duplicate/abstain 的比例 |
| `correction_miss_rate` | ↓ | 更正类案例中未检出更正的比例 |
| `repeat_open_reduction` | ↑ | 每案例 50% × 实际 diff 抑制比 `suppressed/(suppressed+surfaced)` + 50% × 探针级决策（重复探针被抑制或实质探针被 surfaced），由真实 `compute_version_diff` 输出与预测决定，非硬编码 |

合成评分：`composite_goodness = (match_accuracy + (1 - substantive_false_dup_rate)
+ (1 - correction_miss_rate) + repeat_open_reduction) / 4`。

### 6.3 RSI 风格阈值网格（仅 train）

三个阈值：`url_title_match_threshold`、`diff_novelty_threshold`
（映射 `DiffThresholds.fact_overlap_threshold = 1 - diff_novelty_threshold`）、
`abstain_confidence_threshold`。

- 网格：`URL_TITLE_GRID=(0.35, 0.50, 0.65, 0.80)` ×
  `DIFF_NOVELTY_GRID=(0.20, 0.30, 0.38, 0.50, 0.62)` ×
  `ABSTAIN_GRID=(0.20, 0.35, 0.50, 0.65)` = **80 个候选**；
- 选择仅在 train 40 条上按 `composite_goodness` → `match_accuracy` 字典序择优，
  `test_used_for_tuning=false`；tuned 结果为
  `url_title_match_threshold=0.35`、`diff_novelty_threshold=0.5`、
  `abstain_confidence_threshold=0.65`，best train composite = `0.9181`；
- 上游说明：`openjiuwen.rsi` 在 `0.1.20.post1` 默认环境因未声明的
  `opentelemetry.exporter` 依赖无法导入（上游 issue 复现包 #1），因此本评测直接使用
  `agent_evolving` 公共 API 完成离线 RSI 风格调优，未伪造任何 RSI 执行轨迹。

### 6.4 真实评测结果（来自 `data/eval_report.json` 与 `docs/eval_report.md`）

阈值对照：

| 阈值 | Baseline | Tuned |
|---|---:|---:|
| `url_title_match_threshold` | 0.60 | 0.35 |
| `diff_novelty_threshold` | 0.38 | 0.50 |
| `abstain_confidence_threshold` | 0.35 | 0.65 |

Train（40 条）与 held-out test（24 条）：

| 指标 | 方向 | Train Baseline | Train Tuned | Test Baseline | Test Tuned | Test Δ |
|---|---|---:|---:|---:|---:|---:|
| `match_accuracy` | ↑ | 0.8250 | 1.0000 | 0.7917 (19/24) | **1.0000 (24/24)** | +0.2083 |
| `substantive_false_dup_rate` | ↓ | 0.0000 | 0.0000 | 0.0000 (0/11) | 0.0000 (0/11) | 0.0000 |
| `correction_miss_rate` | ↓ | 0.0000 | 0.0000 | 0.0000 (0/3) | 0.0000 (0/3) | 0.0000 |
| `repeat_open_reduction` | ↑ | 0.5850 | 0.6724 | 0.6160 | **0.6992** | +0.0832 |
| `composite_goodness` | ↑ | 0.8525 | 0.9181 | 0.8519 | **0.9248** | **+0.0729** |

补充计数：test baseline `suppressed_total=94`、`surfaced_total=221`；
test tuned `suppressed_total=94`、`surfaced_total=222`。

复现：

```powershell
.\.venv\Scripts\python.exe scripts\run_eval_rsi.py
```

测试：`tests/test_evolving_rsi.py`（6 个）覆盖数据集规模/划分/零泄漏、生成可复现、
指标为真实 openJiuwen `Metric` 子类、`repeat_open_reduction` 数据驱动非线性常数、
`MetricEvaluator.batch_evaluate` 真被调用、报告可复现且仅 train 调优。

### 6.5 评测局限（如实声明）

- 标签是基于真实公开报道的规则标注（provenance 随案例保存），**不是人工双盲标注**；
- 更正类标签覆盖显式更正词与正式官方更新，仅部分事件含更正类案例（test 仅 3 条）；
- test 规模 24 条，指标不能直接外推到其他语料或线上分布；
- 评测为离线确定性管线（不含真实 LLM 调用），与 LLM Q&A 质量评测是不同维度。

---

## 7. 诚实能力边界与 2026-12-27 后路线图

### 7.1 当前已实现且可验证

- 已读游标持久化、增量简报、语义标注（≤3 条）、事件追问三智能体共识、
  OPML 30 天审计、用户数据导出/删除、PWA 前端、Docker 单 worker 部署；
- 真实 openJiuwen `ReActAgent` / `AgentRail` / `LocalFunction` / `Workflow` /
  `LongTermMemory` 抽象 / `MetricEvaluator` 集成（均由测试覆盖）；
- 内部集成示例（`ecosystem/assets/`，降级保留，不作为社区通用资产上架）：只读 Skill、零依赖只读 MCP（4 工具）、Verifier+Critic Expert Team（10 案例夹具）；
- 跨项目通用生态资产（独立公开仓 [yklbigdata/openjiuwen-agent-kit](https://github.com/yklbigdata/openjiuwen-agent-kit) `main@a2abf58`，CI 全绿，`49/49 passed`）：3 个 Skill/专家团 + 3 个通用 `agent-plugin` 插件（`openjiuwen-memory-safe-plugin`、`openjiuwen-eval-holdout-plugin`、`openjiuwen-snapshot-paginator-plugin`）；
- 上游贡献：3 个中文 Issue（`#4366`–`#4368`，`status/ACCEPTED`）与 2 个中文修复 PR（`#4369`、`#4370`，`ci-successful`，待维护者合入）。

v9 双态界面区分访客与体验账号。Scheme A 行内发布方胶囊与「信息来源 Sources」展示出处，每日简报上限 40 条。模型榜包含 30px 官方状态条与 720px 详情抽屉，机会 / CFP 中心支持导出 `.ics`，移动端底部面板保留 44px 触控目标。

上游已提交 Issue：RSI 依赖 [#4366](https://github.com/openJiuwen-ai/agent-core/issues/4366)、记忆 ID 长度 [#4367](https://github.com/openJiuwen-ai/agent-core/issues/4367)、工具消息同步 [#4368](https://github.com/openJiuwen-ai/agent-core/issues/4368)。

### 7.2 当前边界（明确未实现或受限）

- **Web Push 未实现**：浏览器在普通 HTTP 演示站 <http://139.9.140.104> 上不会注册 Service Worker。请在 HTTPS 或 localhost 下验证离线外壳，私有 API 始终走网络。尚无 VAPID Web Push 订阅与后台增量提醒；
- **Miniflux / RSS 服务器连接器未实现**：当前仅支持 OPML 文件体检与已读游标导入，
  不直接拉取 RSS 服务器；
- **无账号体系**：演示使用 `X-Companion-User` 请求头区分本地用户（校验
  `[A-Za-z0-9_.-]{1,64}`），不提供登录/OAuth；
- **实时 LLM 问答依赖 `MAAS_API_KEY` 或备用 `SUBQ_API_KEY`**：未配置时返回 `503 LLM_NOT_CONFIGURED`
  （fail-closed），离线测试使用 `ScriptedCompanionModel` 并明确标记
  `openjiuwen_test_model`；
- **公开语料为静态快照**：`data/seed_events.json` 含 21 个真实事件，`build_id=20261218-3b893a5a920b22c7`，
  `data_as_of=2026-12-18T13:33:47+00:00`；不包含实时采集/抓取；
- **上游已知问题**：`openjiuwen.rsi` 默认不可导入；`SimpleMemoryIndex` 对非 24 字符 id
  静默丢列表；`after_tool_call` 仅改 `tool_result` 不同步 `tool_msg`——均已提供复现包与补丁建议；
- **评测为规则标注**：非人工双盲，test 仅 24 条。
- 线上 30 分钟压测（2026-12-24，`1800.0s`、`concurrency=4`、`34,244` 请求）已完成：客户端 `ok_2xx=29,349`、`4,892` 预期故障注入 `400`、`3` 次 `502`（均约 `5.01s`，`99.991%`，严格门禁 `passed=false`）；压测窗口内服务端 nginx 未见 5xx（`MainPID=418571`、`NRestarts=0`），详见 [docs/deployment.md](deployment.md)。

### 7.3 2026-12-27 后路线图（计划，尚未实现）

1. 跟踪已提交的 3 个上游 Issue（`#4366`–`#4368`）与 2 个 PR（`#4369`、`#4370`，均 `ci-successful`），上游合入并发布后移除 `evolving.py` 与 `memory.py` 中的 workaround；
2. 回填 [openjiuwen-agent-kit](https://github.com/yklbigdata/openjiuwen-agent-kit) 6 项通用资产在 Agentic Hub 的单品审核状态与公开链接（Git 源与 3 个新插件 ZIP 已上传，旧 `ecosystem/assets/` 仅作内部示例保留）；
3. 实现 Web Push（VAPID + Service Worker push 事件 + 增量简报通知）；
4. 实现 Miniflux / RSS 连接器，将已读状态与 OPML 体检接入真实阅读器；
5. 扩充人工双盲标注评测集并评估真实 MaaS 问答质量与用量成本；
6. 可选：接入反向代理/HTTPS、多租户鉴权与可观测性指标导出。
