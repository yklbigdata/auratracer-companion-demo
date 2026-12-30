# openJiuwen 生态资产与上游贡献总报告（v9）

[AuraTracer Companion](https://github.com/yklbigdata/auratracer-companion-demo)（已公开开源，Apache-2.0）。

v9 双态界面区分访客与体验账号。Scheme A 行内发布方胶囊与「信息来源 Sources」展示出处，每日简报上限 40 条。模型榜包含 30px 官方状态条与 720px 详情抽屉，机会 / CFP 中心支持导出 `.ics`，移动端底部面板保留 44px 触控目标。

D6 使用 `data/seed_events.json` 中 21 个真实公开事件（不含 `content_text` 正文键或正文值，仅保留字段名审计元数据）生成规则标注，直接调用 `openjiuwen.agent_evolving` 绕过 `openjiuwen.rsi` 缺少导出器依赖的问题。

---

## 一、openJiuwen `0.1.20.post1` 组件使用清单

| # | openJiuwen 组件 / 类 | 仓库接入位置 | 具体使用方式 | 验证测试 / 证据 |
|---|---|---|---|---|
| 1 | `openjiuwen.core.single_agent.agents.react_agent.ReActAgent`<br/>`openjiuwen.core.single_agent.schema.agent_card.AgentCard`<br/>`openjiuwen.core.single_agent.ReActAgentConfig` | `src/auratracer_companion/team.py :: CompanionAgentSystem._build_agent()`；`ecosystem/assets/news-verifier-critic-team/verifier_critic_pack.py :: _make_agent()` | 创建 Reader / Verifier / Critic 三个真实 ReActAgent，`configure(max_iterations=6)`、`add_prompt_builder_section`、`set_llm`；资产包创建 Verifier/Critic 两个真实 ReActAgent | `tests/test_rails_and_team.py::test_harness_rail_hooks_invoked_by_openjiuwen_react_agent`、`::test_team_qa_verifier_critic_consensus_and_rail_proofs`；`tests/test_ecosystem_assets.py::test_verifier_critic_team_fixture_blocks_bad_claims` |
| 2 | `openjiuwen.core.single_agent.rail.base.AgentRail`<br/>`AgentCallbackContext` | `src/auratracer_companion/rails.py :: CompanionHarnessRail` | `await agent.register_rail(rail)` 注册真实 Rail；openJiuwen 运行时自动触发 `before_invoke` / `after_invoke` / `before_model_call` / `after_model_call` / `before_tool_call` / `after_tool_call`；R1–R4 确定性执行器与 `snapshot_trace()` | `test_harness_rail_hooks_invoked_by_openjiuwen_react_agent`（断言 8 个钩子序列与计数）、`test_rail_r4_strips_private_content_text_from_tool_result_seen_by_model`、`test_rail_enforcement_helpers_r1_r2_r3_r4`、`test_ecosystem_assets.py::test_verifier_critic_team_fixture_blocks_bad_claims` |
| 3 | `openjiuwen.core.foundation.tool.LocalFunction`<br/>`openjiuwen.core.foundation.tool.ToolCard` | `src/auratracer_companion/tools.py :: build_companion_tools()`；`verifier_critic_pack.py :: _build_tools()` | 注册 4 个真实工具：`event_search`、`event_version_diff`、`evidence_lookup`、`source_stats`；资产包暴露 `verify_citation`、`inspect_source_role` | `test_all_four_tools_are_real_local_functions_and_invocable_via_react_tool_calling`；`test_verifier_critic_team_fixture_blocks_bad_claims`（断言 agent 已注册工具） |
| 4 | `openjiuwen.core.workflow.Workflow`、`WorkflowCard`、`Start`、`End`、`WorkflowComponent`、`create_workflow_session` | `src/auratracer_companion/team.py :: CompanionAgentSystem.ensure_agents()` / `qa()` | 构建并执行 `Start → reader → verifier → critic → End` 四段工作流，`WorkflowCard(id="companion-qa-workflow")`，`_StageComponent(WorkflowComponent)` 包装异步阶段 | `tests/test_rails_and_team.py::test_team_qa_verifier_critic_consensus_and_rail_proofs`；`QA` 响应 `team_audit.workflow_id == "companion-qa-workflow"` |
| 5 | `openjiuwen.core.memory.LongTermMemory`、`AgentMemoryConfig`、`MemoryEngineConfig` | `src/auratracer_companion/memory.py :: CompanionMemory.ensure_ready()` 等 | `LongTermMemory.register_store(...)` 绑定 SQLite 四类存储；`add_messages(..., gen_mem=False)`、`get_recent_messages`、`get_variables`、`search_user_mem`、`get_user_mem_by_page`、`delete_variables`、`delete_messages_by_user_and_scope`、`delete_mem_by_user_id` | `tests/test_memory_persistence.py::test_sqlite_stores_are_real_openjiuwen_store_subclasses_and_live_in_one_db`、`::test_cursor_and_qa_turn_persist_through_real_openjiuwen_long_term_memory`、`::test_user_isolation_export_and_delete` |
| 6 | `openjiuwen.core.foundation.store.BaseKVStore` / `BaseVectorStore` / `BaseMessageStore` / `BaseEmbedding`（`Embedding`） | `src/auratracer_companion/memory.py :: SQLiteKVStore`、`SQLiteVectorStore`、`SQLiteMessageStore`、`HashEmbedding` | 四个 SQLite 实现均为真实抽象基类子类；无 Milvus / Chroma 外部服务 | `test_sqlite_stores_are_real_openjiuwen_store_subclasses_and_live_in_one_db` |
| 7 | `openjiuwen.core.foundation.store.index.simple_memory_index.SimpleMemoryIndex`、`MemoryDoc` | `src/auratracer_companion/memory.py :: record_qa_turn` / `record_episodic_note`（经 `LongTermMemory.memory_index`） | 写入情景问答笔记并向量检索；因上游固定 24 字符槽位缺陷，ID 严格生成为 24 字符 | `test_cursor_and_qa_turn_persist_through_real_openjiuwen_long_term_memory`；上游复现包 #2 |
| 8 | `VariableManager.add_memories` / `VariableUnit` / `MemoryType` | `src/auratracer_companion/memory.py :: save_read_cursor` | 绕过 `0.1.20.post1` 的 `update_variables` 不能新建变量限制，真实批量写入已读游标变量；`memory_trace` 记录该适配 | `test_cursor_and_qa_turn_persist_through_real_openjiuwen_long_term_memory`（断言 `memory_trace` 含 `VariableManager:add_memories`） |
| 9 | `openjiuwen.core.foundation.llm.Model`、`ModelClientConfig`、`ModelRequestConfig`、`ReasoningConfig` | `src/auratracer_companion/llm_config.py :: UsageLedgerModel` / `build_subq_model()` | 真实 `Model` 子类默认通过 `MAAS_API_KEY` 使用 `antdigital/ling-3.2-air`（`https://maas-api.antdigital.com/v1`），备用 `SUBQ_API_KEY`；独立用量账本 | `tests/test_rails_and_team.py::test_subq_config_and_usage_ledger_are_wired_without_hardcoded_secrets`；`tests/test_api_server.py::test_qa_fails_closed_when_llm_not_configured` |
| 10 | `openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator`、`dataset.Case`、`evaluator.metrics.base.Metric` | `src/auratracer_companion/evolving.py` | `MetricEvaluator(metrics=..., aggregate="mean").batch_evaluate(...)`；四个 `Metric` 子类完成 64 案例评测与 train-only 阈值调优 | `tests/test_evolving_rsi.py::test_metrics_are_real_openjiuwen_metric_subclasses`、`::test_evaluate_split_calls_real_openjiuwen_batch_evaluate`、`::test_repeat_open_reduction_metric_is_data_driven_not_constant` |
| 11 | `openjiuwen.rsi` | 未在运行时调用（仅复现上游缺陷） | 默认安装下 `import openjiuwen.rsi` 抛 `ModuleNotFoundError: No module named 'opentelemetry.exporter'`；如实记录于 `data/eval_report.json.upstream_notes` 与复现包 #1 | `ecosystem/upstream_contributions/01-rsi-missing-opentelemetry-exporter/VERIFIED_OUTPUT.txt` |
| 12 | `openjiuwen.harness_protocol.tools.McpServerConfig` / `openjiuwen.core.foundation.tool.mcp.base.McpServerConfig` | `ecosystem/assets/auratracer-readonly-mcp/README.md` | 仅提供 MCP stdio 连接器接入配置示例（文档兼容说明，未在运行时调用这两个配置类） | `tests/test_ecosystem_assets.py::test_ecosystem_assets_manifests_and_examples` 校验 README 含配置片段 |

---

## 二、可核验的 Before / After 影响

> 下表的 Before 指**本仓库内可对照的基线状态/基线阈值/未加门禁时的候选句行为**，
> After 为接入当前实现与测试后的真实结果；所有数字均来自 `data/eval_report.json` 或
> 自动化测试输出，不引用任何未验证的外部指标。

| 维度 | Before（基线） | After（当前仓库实现） | 证据 |
|---|---|---|---|
| 旧闻重复阅读 | 无已读游标时，同一事件全部 claims 均作为 `new_facts` 展示（`_unread diff`），用户需自行比对旧报道 | 已读游标 + `compute_version_diff` 排除 `in_read_report` 与 `duplicate_of_already_read`；D6 held-out test 的 `repeat_open_reduction` 随阈值调优从 **0.6160 → 0.6992**（train 0.5850 → 0.6724） | `data/eval_report.json`、`docs/eval_report.md`、`tests/test_corpus_diff.py` |
| 评测匹配准确性 | 基线阈值（0.60 / 0.38 / 0.35）held-out test `match_accuracy = 0.7917 (19/24)`，`composite = 0.8519` | 仅 train 80 候选调优后 `match_accuracy = 1.0000 (24/24)`，`composite = 0.9248`（**+0.0729**） | `data/eval_report.json`、`tests/test_evolving_rsi.py` |
| 离线调优与在线参数脱节 | 在线差分使用未调优默认 `fact_overlap_threshold=0.62` | 默认加载 `eval_report.json` tuned 阈值并映射 `fact_overlap_threshold=0.5`，`strict_numeric_grounding=true`（`/health.thresholds` 可查） | `src/auratracer_companion/evolving.py`、`tests/test_p0_truthfulness.py::test_tuned_thresholds_loaded_and_propagated` |
| 检索无命中与核验失真 | `evidence_lookup` 无匹配时回退塞入前 10 条 claims；只校验引用 ID 不校验内容支撑 | 无匹配返回空列表 + `no_match=true`；强制 `evidence_support_check` 证据与数字锚定；拒答不写情景记忆；前端去伪余额/明示缓存与 BYOK 边界 | `src/auratracer_companion/tools.py`、`team.py`、`web/app.js`、`tests/test_p0_truthfulness.py` |
| 问答引用合规 | 未加门禁时模型候选可能无引用 / 非法 URL / 未知 report id | Verifier 确定性核验 + Critic + Rail R2 三重门，缺失即 fail-closed 拒答并写入 `abstentions` | `tests/test_rails_and_team.py::test_team_qa_verifier_critic_consensus_and_rail_proofs`、`tests/test_api_server.py::test_qa_fails_closed_when_llm_not_configured` |
| 旧事实伪装新进展 | 无检测时「最新进展 + 已读事实」可进入最终答案 | Critic 剥离新进展词后做 token/数字覆盖检查，命中即 reject；10 案例夹具中 2 个旧闻案例全部拦截 | `ecosystem/assets/news-verifier-critic-team/` 夹具与 `test_verifier_critic_team_fixture_blocks_bad_claims` |
| 来源角色诚实 | 无角色约束时转载/自动改写可被表述为「一手材料」 | 6 类 `SourceRole` + `CompanionHarnessRail.enforce_qa` 降级 + Critic 拒绝；夹具中 3 个角色漂白案例全部拦截 | `src/auratracer_companion/schema.py`、`rails.py`、`tests/test_rails_and_team.py::test_critic_rejects_syndicated_report_disguised_as_primary` |
| 私有正文保护 | 若上游投影误带 `content_text` 可能泄漏到 HTTP/模型/工具结果 | 递归净化入口 + 出口 + Rail 钩子；`schema.py` 无 `content_text` 字段；夹具与测试断言 0 泄漏 | `tests/test_corpus_diff.py::test_seed_corpus_loading_and_public_safety`、`test_rail_r4_strips_private_content_text_from_tool_result_seen_by_model`、`test_readonly_mcp_stdio_jsonrpc_all_four_tools` |
| 项目内集成 | 需自行实现只读查询、MCP 接入、核验/挑刺逻辑 | 3 个内部集成示例：只读 Skill（含 3 个端到端示例）、零依赖 MCP（4 工具）、新闻核验专家团（10 案例夹具，8 拦截 / 2 通过） | `ecosystem/assets/`、`tests/test_ecosystem_assets.py` |
| 上游贡献 | 使用 `openjiuwen 0.1.20.post1` 期间发现 3 个真实缺陷但无复现/补丁 | 3 个独立复现包（`ISSUE.md` + `repro.py` + `PROPOSED_PATCH.md` + `VERIFIED_OUTPUT.txt`），全部 `REPRODUCED: True` | `ecosystem/upstream_contributions/` |
| 工程质量 | 无部署套件 / 无并发浸泡测试 / 无完整竞赛文档 | `Dockerfile` + `docker-compose.yml` + `.env.example` + `scripts/soak_test.py` + README/架构/技术方案/部署/本报告 | 根目录、`docs/`、`tests/test_ecosystem_assets.py` |

---

## 三、可跨项目复用的通用生态资产（主力贡献）

[openjiuwen-agent-kit](https://github.com/yklbigdata/openjiuwen-agent-kit) 按 Apache-2.0 独立公开，当前为 `main@a2abf58`。[CI 的 verify 任务](https://github.com/yklbigdata/openjiuwen-agent-kit/actions/runs/51571375220) 已通过。本仓 [ecosystem/reusable_kit/](reusable_kit/) 镜像该提交的源码、清单、夹具、文档、测试、脚本、`LICENSE` 与 `.gitignore`，不含 `.git/` 与 `.github/`。

在 `ecosystem/reusable_kit/` 清空 `PYTHONPATH` 后执行 `pytest -v tests`，结果为 **49/49 passed**。

[打包校验脚本](reusable_kit/scripts/pack_and_verify.py) 扫描 41 个文件，结果为项目专属词 0、符号链接 0、常见密钥特征 0，清单与技能头通过 6 项。以下 SHA-256 来自该脚本生成的 6 个 ZIP。

**Agentic Hub**　已完成 Git 源接入：`https://github.com/yklbigdata/openjiuwen-agent-kit.git`，分支 `main`，技能根目录 `skills`。其中 **3 个 Skill 已审核通过上架（`APPROVED`）**，**3 个通用 `agent-plugin` 已于 2026-12-30 上传并提交审核，当前状态为「审核中」（`PENDING`）**。发布者 `yklbigdata`。

链接可见性说明（2026-12-30 20:23 实测）：前 3 个 Skill 的 Hub 详情页已在未登录匿名环境实测可公开访问（公开列表接口 `asset_id` 查询返回 `total=1`）；后 3 个 `agent-plugin` 在审核期间仅作者登录态可见（匿名查询 `total=0`），审核通过后自动对公众开放。为保证任何评审专家随时都能核验代码与说明，下表对每项资产同时给出**公开 GitHub 源码目录**（匿名可直接访问）与 **Hub 详情页**：

| 资产 | 类型 | Hub 状态（2026-12-30 核验） | 公开源码目录（立即可核验） | Agentic Hub 详情页 |
|---|---|---|---|---|
| `openjiuwen-citation-gate-team` | Skill / SwarmSkill | 已上架（`APPROVED`） | <https://github.com/yklbigdata/openjiuwen-agent-kit/tree/main/skills/openjiuwen-citation-gate-team> | <https://agentichub.openjiuwen.com/skills/9d73d252d113460790284dd742d9c620>（已公开） |
| `openjiuwen-tool-output-guard` | Skill / AgentRail | 已上架（`APPROVED`） | <https://github.com/yklbigdata/openjiuwen-agent-kit/tree/main/skills/openjiuwen-tool-output-guard> | <https://agentichub.openjiuwen.com/skills/94e60ce206214f918aad6076b9a292dd>（已公开） |
| `openjiuwen-compat-preflight` | Skill + CLI | 已上架（`APPROVED`） | <https://github.com/yklbigdata/openjiuwen-agent-kit/tree/main/skills/openjiuwen-compat-preflight> | <https://agentichub.openjiuwen.com/skills/5094859c906e457baa302b4b7123cc72>（已公开） |
| `openjiuwen-memory-safe-plugin` | `agent-plugin` | 审核中（`PENDING`） | <https://github.com/yklbigdata/openjiuwen-agent-kit/tree/main/plugins/openjiuwen-memory-safe-plugin> | <https://agentichub.openjiuwen.com/assets/24c05ec6b1c04d78a0b480cf6c498169>（审核通过后公开） |
| `openjiuwen-eval-holdout-plugin` | `agent-plugin` | 审核中（`PENDING`） | <https://github.com/yklbigdata/openjiuwen-agent-kit/tree/main/plugins/openjiuwen-eval-holdout-plugin> | <https://agentichub.openjiuwen.com/assets/4ab0ad33f43545cd8baba79b587ab41b>（审核通过后公开） |
| `openjiuwen-snapshot-paginator-plugin` | `agent-plugin` | 审核中（`PENDING`） | <https://github.com/yklbigdata/openjiuwen-agent-kit/tree/main/plugins/openjiuwen-snapshot-paginator-plugin> | <https://agentichub.openjiuwen.com/assets/814a35bb690c4b6c8c2b52824d1c1b94>（审核通过后公开） |

说明：3 个插件在首次上传时因目录同时含 `SKILL.md` 被平台自动归类为 `skill`，我们已清理误分类记录、将 `SKILL.md` 移入包内 `docs/SKILL.md` 后重新上传，现已正确归为 `agent-plugin` 类型并进入审核队列。按官方《DEMO开发说明》，尚未完成发布的贡献内容可提交源码、配置、说明文档或链接作为阶段性证明；本报告如实区分「已上架（匿名可访问）」与「审核中（作者可见，附公开源码目录供即时核验）」，不计为已上架。

## 三.附　社区实践分享

已于 2026-12-30 在官方 [GitCode 赛事讨论区 #830](https://gitcode.com/org/openJiuwen/discussions/830) 发布中文技术实践帖《智迹闻伴读实践：怎样让智能体只讲读者还没读过的进展？》，内容涵盖已读游标差分、`Workflow` 三角色共识与 `AgentRail` 护栏、3 个上游缺陷踩坑与修复 PR、6 个通用资产的复用方式与 Agentic Hub 链接：

- 帖子直达链接：<https://gitcode.com/org/openJiuwen/discussions/830#discussion-comment-b9657b1b525a4e5f9e8549578960bbc6>
- 底稿存档：[community_share_post.md](community_share_post.md)

### 3.1 [openjiuwen-citation-gate-team](reusable_kit/skills/openjiuwen-citation-gate-team/)（`skills/` · SwarmSkill / 专家团，`agent_group`）

不同领域的来源等级不同，引用可能错配，旧事实也可能被写成新进展。两个本地规则驱动的 `ReActAgent` 分别核对证据 ID 与 URL、按可配置来源等级和历史事实检查夸大与重复。两票同意且引用护栏通过才放行。规则不判断证据是否在语义上支持结论。

[夹具测试](reusable_kit/tests/test_citation_gate_team.py) 覆盖软件发布说明、学术综述、企业知识库问答三个非新闻领域，共 24 条，每组放行 2 条、拦截 6 条，均符合预期。

ZIP SHA-256 `7d1f27bd2a30d0a8af116829851cb8432b0163cc6a32ff478f47c606be6667b7`

### 3.2 [openjiuwen-tool-output-guard](reusable_kit/skills/openjiuwen-tool-output-guard/)（`skills/` · Skill / 通用 `AgentRail`）

工具返回值可能夹带敏感字段，单改返回值还可能留下模型可见的旧消息。护栏可直接注册到普通 `ReActAgent`，零 `harness` 依赖。它递归剥离敏感键、按正则脱敏，在 `after_tool_call` 同步改写 `tool_result` 和 `tool_msg.content`，支持不可信内容边界和按字节截断。

[工具往返测试](reusable_kit/tests/test_tool_output_guard.py) 验证第二轮模型输入与审计记录均未出现模拟敏感值，安全文本保留，脱敏和截断标记可见。

ZIP SHA-256 `f15af9b4f9fefc3b2670f3f1e8c692cdbccdd9a3cb89264b6430db1cf4d10153`

### 3.3 [openjiuwen-compat-preflight](reusable_kit/skills/openjiuwen-compat-preflight/)（`skills/` · Skill + 零依赖诊断 CLI）

同一应用在不同依赖组合下可能出现导入或回读差异。CLI 仅用 Python 标准库启动，在独立子进程中探测实际行为并给出修复建议。[本机预检](reusable_kit/skills/openjiuwen-compat-preflight/compat_preflight.py) 使用 Python 3.12.12、openjiuwen 0.1.20.post1、opentelemetry-sdk 1.46.2。

| 探测项 | 状态 | 实测证据 |
|---|---|---|
| #4193 / #4366 | `fail` | 导入 `openjiuwen.rsi` 缺少 `opentelemetry.exporter` |
| #4382 | `warn` | `LogExportResult=False` |
| #4367 | `warn` | 24 字符 ID 回读 1 条，34 字符 ID 回读 0 条 |
| #4368 | `warn` | `rewrite_tool_result=False`，仅改结果时消息未同步 |
| `LongTermMemory.update_variables` | `warn` | 未注册变量写入失败 |

ZIP SHA-256 `65cde366cf9a7e8fc816206ab9f5d52fc73f91120bb1969b7d3b0c16e15d87c5`

### 3.4 [openjiuwen-memory-safe-plugin](reusable_kit/plugins/openjiuwen-memory-safe-plugin/)（`plugins/` · `agent-plugin`，`package_type: "plugin"`）

`SimpleMemoryIndex` 会静默漏列非 24 字符 ID（`#4367`）。并发写入还可能覆盖同一追踪键（`#4109`）。插件用确定性 24 字符槽位映射保留原 ID，按 `(user, scope)` 加锁，并在 `update_variables` 前自动补注册缺失变量。

[插件测试](reusable_kit/tests/test_memory_safe_plugin.py) 覆盖变长 ID 回读、并发写入零丢失，以及变量补注册。

ZIP SHA-256 `d17d158230d724ae839cf2a3bb00469d20e967d026e7a257136a79da8444e2f7`

### 3.5 [openjiuwen-eval-holdout-plugin](reusable_kit/plugins/openjiuwen-eval-holdout-plugin/)（`plugins/` · `agent-plugin`，`package_type: "plugin"`）

插件直接调用 `openjiuwen.agent_evolving.MetricEvaluator`，避开默认安装导入 `openjiuwen.rsi` 缺少 `opentelemetry.exporter` 的问题（`#4193` / `#4366`）。它按组切分训练集与留出集，只在训练集搜索阈值。夹具为客服工单与企业文档两个非新闻领域。

[插件测试](reusable_kit/tests/test_eval_holdout_plugin.py) 覆盖防泄漏切分、真实 `MetricEvaluator` 调用，以及阈值选择不可见留出集。

ZIP SHA-256 `2c0f7089eb7cbd0b57fa965492707bfbfc3e68ec28b05af912c187d1898dbd80`

### 3.6 [openjiuwen-snapshot-paginator-plugin](reusable_kit/plugins/openjiuwen-snapshot-paginator-plugin/)（`plugins/` · `agent-plugin`，`package_type: "plugin"`）

插件面向 REST、知识库或搜索接口保持跨页快照。客户端携带 `build_id` / `If-Match` 与 `ETag`。收到 `409` 时重新开始分页，收到 `429` 时遵守 `Retry-After`，收到 `503` 时 fail-closed。它同时限制 SSRF、跨域重定向、响应体积和条目数。

[插件测试](reusable_kit/tests/test_snapshot_paginator_plugin.py) 覆盖多页快照一致、`409` 重启、`429`/`503` 处理，以及 SSRF 与跨域重定向防护。

ZIP SHA-256 `cbcf21f33988b459673cbe23260b84196ddc472fb9157cfd6fc21cc624b43018`

### 3.7 原项目内集成示例（降级说明，不作为社区通用资产上架）

[ecosystem/assets/](assets/) 中的 `auratracer-readonly-skill` 和 `auratracer-readonly-mcp` 绑定伴读只读接口，`news-verifier-critic-team` 绑定新闻来源角色与已读事实规则。三者仅供内部演示与集成，原清单“待上架”为历史标记，不作为 Agentic Hub 跨项目通用贡献申报。

## 四、上游社区贡献（中文 Issue 与修复 PR）

三个中文 Issue 的当前标签均为 `status/ACCEPTED`，状态仍为 open。各 Issue 均有 GitCode 双向同步编号。各[复现目录](upstream_contributions/) 保留脚本、修复建议和 `VERIFIED_OUTPUT.txt`。

| 中文 Issue | 状态 | 复现与跟进 |
|---|---|---|
| [GitHub #4366](https://github.com/openJiuwen-ai/agent-core/issues/4366) ↔ [GitCode #2937](https://gitcode.com/openJiuwen/agent-core/issues/2937) | `status/ACCEPTED` | [默认安装导入 RSI 失败](upstream_contributions/01-rsi-missing-opentelemetry-exporter/)。据[核查评论](https://github.com/openJiuwen-ai/agent-core/issues/4366#issuecomment-8027292989)，`develop@3870f17` 的 6 处 `opentelemetry.exporter` 导入均已下沉到函数内，未重复提交 PR。 |
| [GitHub #4367](https://github.com/openJiuwen-ai/agent-core/issues/4367) ↔ [GitCode #2938](https://gitcode.com/openJiuwen/agent-core/issues/2938) | `status/ACCEPTED` | [SimpleMemoryIndex 漏列非 24 字符 ID](upstream_contributions/02-simple-memory-index-24char-id-silent-drop/)。伴读使用固定 24 字符笔记 ID。修复见 PR `#4369`。 |
| [GitHub #4368](https://github.com/openJiuwen-ai/agent-core/issues/4368) ↔ [GitCode #2939](https://gitcode.com/openJiuwen/agent-core/issues/2939) | `status/ACCEPTED` | [AgentRail.after_tool_call 单改结果未同步工具消息](upstream_contributions/03-agent-rail-after-tool-call-msg-sync/)。伴读同时净化返回值与模型可见消息。修复见 PR `#4370`。 |

两项中文修复 PR 的记录状态均为 **`ci-successful`**，当前仍为 open，待维护者合入。二者已通过 CLA Assistant 签署协议，`license/cla=SUCCESS`。下表保留[行动指南](../docs/demo_action_guide.md)记录的上游本地回归结果。

| 修复 PR | 对应问题 | CI | 审查修复 | 本地测试 |
|---|---|---|---|---|
| [#4369](https://github.com/openJiuwen-ai/agent-core/pull/4369) · `fcd7d18` | #4367 记忆索引 | `ci-successful`（待维护者合入） | 已处理 P2 | `68 passed` |
| [#4370](https://github.com/openJiuwen-ai/agent-core/pull/4370) · `f507598` | #4368 工具消息同步 | `ci-successful`（待维护者合入） | 已处理 P2/P3 | `37 passed` |

## 五、稳定性实测与复现命令

### 5.1 最新线上运行（2026-12-25 18:17 CST）

[演示站](http://139.9.140.104) 返回 `ok: true`。进程为 `PID 418571`，`NRestarts=0`，持续稳定 **25.6h+**。内存 `633 MiB / 1.7 GiB`，Swap `0 B`。

### 5.2 30 分钟长稳压测

据[部署记录](../docs/deployment.md)和[复赛行动指南](../docs/demo_action_guide.md)，2026-12-24 16:39:41–17:09:50 CST，`1800.0s`、`concurrency=4`，共 2,446 轮、34,244 次请求。

- **客户端**记录 `ok_2xx=29,349`，预期故障注入 400 共 4,892 次，连接错误 0 次。`/sw.js`、`/health`、`/api/companion/memory` 各出现 1 次 502，均约 5.01s。含预期 400 的成功率为 99.991%。3 次 502 未满足 `unhandled_5xx == 0`，严格判定 **`passed=false`**。
- **服务端**全程 `MainPID=418571`、`NRestarts=0`。nginx 压测窗口内记录 **0 次 5xx**，全天唯一 1 次 502 在 16:39:15 重启预热时出现，早于压测 26 秒。客户端三次 502 的具体原因尚未确认。

### 5.3 伴读仓库根目录

在已安装开发依赖的环境中执行。最后一条为上述线上压测命令。

```sh
pytest -q
python ecosystem/upstream_contributions/01-rsi-missing-opentelemetry-exporter/repro.py
python ecosystem/upstream_contributions/02-simple-memory-index-24char-id-silent-drop/repro.py
python ecosystem/upstream_contributions/03-agent-rail-after-tool-call-msg-sync/repro.py
python ecosystem/assets/news-verifier-critic-team/verifier_critic_pack.py
python scripts/run_eval_rsi.py
docker compose up -d --build
python scripts/soak_test.py --duration-seconds 5 --concurrency 2
python scripts/soak_test.py --base-url http://139.9.140.104 --minutes 30 --concurrency 4
```

### 5.4 独立套件

在独立 Python 3.11+ 虚拟环境中进入公开仓根目录或本仓 `ecosystem/reusable_kit/`。预检命中 `fail` 时按设计返回退出码 1。

```sh
python -m pip install '.[agents]' pytest openjiuwen==0.1.20.post1
python -B -m pytest tests -q
python scripts/pack_and_verify.py --output ../kit-dist
python skills/openjiuwen-compat-preflight/compat_preflight.py --json
```

按赛事方最新要求，最终提交 `.zip` 不含任何代码类文件。源码统一托管在 GitHub：本仓与 [openjiuwen-agent-kit](https://github.com/yklbigdata/openjiuwen-agent-kit)。

## 六、验证范围与合规说明

- 通用套件按 Apache-2.0 发布。已完成 Agentic Hub Git 源接入（`main` / `skills`），3 个 Skill 已审核通过上架，3 个 `agent-plugin` 已上传并处于平台「审核中」（公开链接见第三节表格）。PR `#4369`、`#4370` 记录为 `ci-successful`，当前仍为 open，尚未合入。GitCode #830 技术实践分享帖已发布。
- 伴读评测使用公开事件投影，密钥通过运行环境提供。D6 调用 `openjiuwen.agent_evolving`，已发布版本的 RSI 导入问题由复现脚本单独验证。
- 普通 HTTP 演示站 <http://139.9.140.104> 不注册 Service Worker。离线外壳需在 HTTPS 或 localhost 下验证，私有 API 始终走网络。
