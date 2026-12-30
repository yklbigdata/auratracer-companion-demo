# 智迹闻「伴读」· AuraTracer Companion

> 基于 **openJiuwen `0.1.20.post1`** 的个人已读版本差分核读 AI 新闻智能体
> —— 不重复读旧闻、每句结论必有出处、转载不冒充一手、旧事实不包装成新进展。

- **开源协议**：Apache-2.0（见根目录 `LICENSE`，所有生态资产同协议）
- **核心依赖**：`openjiuwen==0.1.20.post1`（见 `pyproject.toml`）、FastAPI、uvicorn、httpx、Pydantic v2
- **仓库**：[AuraTracer Companion](https://github.com/yklbigdata/auratracer-companion-demo)（Apache-2.0，已公开开源）；通用生态套件：[openjiuwen-agent-kit](https://github.com/yklbigdata/openjiuwen-agent-kit)
- **最终提交包**：按赛事方最新要求，提交 `.zip` 不含任何代码类文件，源码统一托管在 GitHub。
- **在线 DEMO**：<http://139.9.140.104>（非 editable wheel + systemd），[Judge Quick-Tour](http://139.9.140.104/?tour=1)
- **可复现验证**：`.venv\Scripts\python.exe -m pytest -v`（需 Node.js，详见[复赛行动指南](docs/demo_action_guide.md)）

### 决赛提交材料索引（对应提交包 `DEMO-智迹闻-智迹闻伴读.zip`）

| 材料 | 包内路径 / 链接 |
|---|---|
| 源代码仓库（公开开源，Apache-2.0） | <https://github.com/yklbigdata/auratracer-companion-demo>（通用生态套件：<https://github.com/yklbigdata/openjiuwen-agent-kit>） |
| 在线体验地址 | <http://139.9.140.104>（评委导览：<http://139.9.140.104/?tour=1>） |
| 系统架构设计 | [`docs/architecture.md`](docs/architecture.md) |
| 核心技术方案 | [`docs/technical_solution.md`](docs/technical_solution.md) |
| 部署说明 | [`docs/deployment.md`](docs/deployment.md) |
| DEMO 演示视频 | `demo/demo_video.mp4`（1080P / 约 2 分 56 秒 / 含语音与烧录字幕） |
| 生态使用与贡献说明 | [`ecosystem/ecosystem_report.md`](ecosystem/ecosystem_report.md)（含 3 个已上架 Hub 链接、3 个审核中 Hub 条目链接与公开源码目录、3 条上游 Issue / 2 条 PR 链接） |
| 决赛答辩 PPT | `presentation/defense.pptx`（18 页，生成脚本 `scripts/build_defense_pptx.py`） |

> 首次正式提交已于 `2026-12-30 20:19:45` 在华为云官网完成（作品列表状态 `评分中`，额度 `1/10`），按官方「已经在官网完成提交的队伍无需重复提交」通知无需在 12 月 30 日官网维护关闭后重复提交。回执详情见 [`docs/submission_receipt_20261230.md`](docs/submission_receipt_20261230.md)。

---

## 一、项目定位

「伴读」不是又一个新闻摘要器，而是**个人已读版本差分核读智能体**：

1. 记住「你上次读到了哪个事件的哪几篇报道」（openJiuwen `LongTermMemory` 持久化已读游标）；
2. 当同一事件出现新报道时，只提示**真正新增的事实、更正与口径风险**；
3. 把**用户已读旧事实**从「新增」中排除，并压制「旧事实伪装成最新进展」；
4. 所有输出句都必须带 `evidence_id` + `http(s)` 来源链接，缺证据就 **fail-closed 拒答**；
5. 对来源角色保持诚实：`primary` / `syndicated` / `generated_rewrite` / `unconfirmed`
   严格区分，转载或自动改写不得称为「一手材料」；
6. 绝不读取、缓存或输出私有 `content_text` 原文正文，所有公开投影在入口与出口二次净化。

一句话：**让 AI 帮你读「变化」，而不是替你重读「全文」。**

---

## 二、四个核心工作流

| # | 工作流 | 入口 | 核心能力 | 关键实现 |
|---|---|---|---|---|
| 1 | **已读游标 → 增量简报** | `POST /api/companion/read`、`GET /api/companion/briefing` | 记录读到哪篇报道 / 哪个来源版本；输出 `new_facts`、`corrections`、`caveats`、`excluded_already_read`；**未变化事件仍保留在信息流（R1）** | `src/auratracer_companion/diff_engine.py`（`compute_version_diff`、`fact_is_covered`）、`team.py`（`build_briefing`） |
| 2 | **原文语义标注** | `GET /api/companion/annotate/{event_id}` | 最多 3 条语义标注：`already_read → <small>`、`new_fact → <ins>`、`caveat → <sup>`；保留全部报道链接 | `diff_engine.py`（`build_annotations`、`render_annotated_html`、`annotate_event`）、`rails.py`（`enforce_annotations`） |
| 3 | **事件追问（多智能体核验）** | `POST /api/companion/qa` | Reader → Verifier → Critic 工作流；4 个真实 `LocalFunction` 工具；严格双人共识 + Harness Rail；未配置 `MAAS_API_KEY` 与备用 `SUBQ_API_KEY` 时返回 503 fail-closed | `team.py`（`CompanionAgentSystem`）、`tools.py`（`build_companion_tools`）、`rails.py`（`CompanionHarnessRail`） |
| 4 | **信源体检（OPML 审计）** | `POST /api/companion/opml-audit` | 30 天窗口内计算每个订阅源相对「最早确认报道」的中位滞后；严格区分 `match_count` 与 `sample_size`；`sample_size < min_sample(3)` 时**只列出、不评价** | `src/auratracer_companion/opml_audit.py`（`parse_opml`、`audit_opml`） |

另外提供：`POST /api/companion/read/sync`（需显式 `consent=true` 的本地已读数据导入）、
`GET /api/companion/memory/export` 与 `DELETE /api/companion/memory`（用户数据可携带/可删除）、
`GET /api/companion/eval-summary`（读取真实 `data/eval_report.json`）、
`GET /api/companion/sample-opml`、以及可安装 PWA 前端（`/`、`/manifest.json`、`/sw.js`、`/icons/*`）。

---

## 三、openJiuwen `0.1.20.post1` 深度集成亮点

所有集成均为**仓库内真实调用**，不是伪框架名或假轨迹：

- **`ReActAgent` + `AgentCard` + `ReActAgentConfig`**：Reader / Verifier / Critic 三个真实 ReAct 智能体，
  在 `src/auratracer_companion/team.py` 的 `CompanionAgentSystem._build_agent` 中创建，
  调用 `agent.configure(...)`、`agent.add_prompt_builder_section(...)`、
  `agent.ability_manager.add_ability(tool.card, tool)` 注册 4 个工具、`agent.set_llm(...)`、
  `await agent.register_rail(rail)` 注册护栏。
- **`AgentRail` 生命周期钩子**：`CompanionHarnessRail`（`src/auratracer_companion/rails.py`）
  继承 `openjiuwen.core.single_agent.rail.base.AgentRail`，由 openJiuwen 运行时真实触发
  `before_invoke` / `after_invoke` / `before_model_call` / `after_model_call` /
  `before_tool_call` / `after_tool_call`；测试
  `tests/test_rails_and_team.py::test_harness_rail_hooks_invoked_by_openjiuwen_react_agent`
  验证钩子调用序列与计数。
- **4 个真实 `LocalFunction` / `ToolCard` 工具**：`event_search`、`event_version_diff`、
  `evidence_lookup`、`source_stats`（`src/auratracer_companion/tools.py`），
  由 `tests/test_rails_and_team.py::test_all_four_tools_are_real_local_functions_and_invocable_via_react_tool_calling` 验证可经 ReAct 工具调用触发。
- **`Workflow` 编排**：`Start → reader → verifier → critic → End` 四段工作流，
  经 `WorkflowCard(id="companion-qa-workflow")`、`_StageComponent(WorkflowComponent)`、
  `create_workflow_session` 真实执行（`team.py::CompanionAgentSystem.ensure_agents` / `qa`）。
- **`LongTermMemory` 轻量持久化**：SQLite 实现四个真实抽象基类
  `BaseKVStore` / `BaseVectorStore` / `BaseMessageStore` / `Embedding`，
  通过 `LongTermMemory.register_store(...)` 注册；已读游标写入 `VariableManager.add_memories`，
  问答轮次写入消息存储，情景笔记写入 `SimpleMemoryIndex`（`src/auratracer_companion/memory.py`）。
  无需 Milvus / Chroma 外部服务，单 SQLite 文件即可运行。
- **`openjiuwen.agent_evolving` 离线评测**：使用真实
  `openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator`、`Case`、
  `Metric` 子类（`MatchAccuracyMetric`、`SubstantiveFalseDupRateMetric`、
  `CorrectionMissRateMetric`、`RepeatOpenReductionMetric`）完成 64 条真实事件案例评测与
  train-only RSI 网格调优（80 个候选），见 `src/auratracer_companion/evolving.py` 与
  `data/eval_report.json` / `docs/eval_report.md`。
  > 如实记录上游缺陷：`openjiuwen.rsi` 在默认安装下因未声明 `opentelemetry.exporter`
  > 无法导入（见 `ecosystem/upstream_contributions/01-rsi-missing-opentelemetry-exporter/`），
  > 因此评测直接调用 `agent_evolving` 公共 API，不伪造任何 RSI 轨迹。
- **`openjiuwen.core.foundation.llm.Model`**：`UsageLedgerModel` 默认通过 `MAAS_API_KEY` 使用
  `antdigital/ling-3.2-air`（`https://maas-api.antdigital.com/v1`），未配置时可用
  `SUBQ_API_KEY` 启用旧渠道。独立用量账本位于 `data/runtime/demo-usage.jsonl`。
  离线测试模型 `ScriptedCompanionModel` 明确标记 `execution_mode="openjiuwen_test_model"`，
  绝不冒充真实 LLM（`src/auratracer_companion/llm_config.py`）。

---

## 四、一键启动

### 方式 A：Docker Compose（推荐，2 vCPU / 2 GB ECS 可直接运行）

```bash
cp .env.example .env

# 可选：启用真实 LLM 问答时填写 MAAS_API_KEY（两种密钥均未配置则问答接口 503 fail-closed，
# 其余差分/标注/简报/OPML/记忆功能全部可用）
# MAAS_API_KEY=<YOUR_API_KEY>

docker compose up -d --build
curl http://127.0.0.1:8000/health
```

- 镜像：`python:3.12-slim` + `openjiuwen==0.1.20.post1`，非 root 用户 `appuser`，`EXPOSE 8000`；
- 进程：`uvicorn auratracer_companion.server:create_app --factory --host 0.0.0.0 --port 8000 --workers 1`
  （单 worker + 纯 SQLite，避免多进程内存翻倍）；
- 资源限制：`docker-compose.yml` 设置 `mem_limit: 1200m`、`restart: unless-stopped`；
- 持久化：`./data/runtime:/app/data/runtime` 挂载 SQLite 记忆库与用量账本；
- 健康检查：`/health` 返回 `ok: true`、`openjiuwen_version: 0.1.20.post1`、`seed_build_id`、`event_count: 21`。

### 方式 B：本地 Python 3.12

```powershell
# Windows PowerShell / Git Bash 同理
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m uvicorn auratracer_companion.server:create_app `
    --factory --host 127.0.0.1 --port 8000
```

浏览器打开 <http://127.0.0.1:8000>。

更多部署细节（前置条件、环境变量、30 分钟并发浸泡测试、隐私与故障排查）见
[`docs/deployment.md`](docs/deployment.md)。

---

## 五、评委 3 分钟 Quick-Tour

点击页脚「评委体验」或用 `/?tour=1` 展开顶部工具条。建议先点①，再点④和⑤，最后按需点③清理记忆。

1. **① 体验完整闭环：GPT-6 Cyber**：使用当前账号（访客按输入框账号登录），
   标记 IT之家 11-06 已读，打开事件页查看增量与语义标注。追问和体检由各自按钮触发。
2. **② 模拟小林 11-06 读完 IT之家**：对事件 `ce-b529285c262b` 写入已读游标
   （`up_to_source_name=IT之家`，`read_at=2026-11-06T12:00:00+00:00`），
   简报中该事件应变为 `updated_since_read`，已读报道中的事实进入 `excluded_already_read`，
   后续新报道事实出现在 `new_facts`。
3. **③ 重置已读记忆**：调用 `DELETE /api/companion/memory`（带 `X-Companion-User`）清空当前体验用户数据。
4. **④ 追问出处**（「事件追问」视图）：提交实时问题时调用 `POST /api/companion/qa`。
   - 已配置 `MAAS_API_KEY` 或备用 `SUBQ_API_KEY`：真实 `openjiuwen_live_llm` 路径；
   - 未配置：接口明确返回 `503 LLM_NOT_CONFIGURED`，不编造答案；
   - 离线测试路径可注入 `ScriptedCompanionModel`（标记 `openjiuwen_test_model`）。
   回答中每条保留句带 `[证据: <report_id> | <url>]`，未通过 Verifier/Critic 共识的句子进入 `abstentions` 并附带原因。
5. **⑤ 示例 OPML 体检**（「信源体检」视图）：上传或加载内置 `data/sample_feeds.opml`，
   查看每个源的 `match_count`、`sample_size`、`median_lag_minutes` 与 `rating`
   （样本不足的源只列出、不计算中位数）。

v9 双态界面区分访客与体验账号。Scheme A 行内发布方胶囊与「信息来源 Sources」展示出处，每日简报上限 40 条。模型榜包含 30px 官方状态条与 720px 详情抽屉，机会 / CFP 中心支持导出 `.ics`，移动端底部面板保留 44px 触控目标。

**问答双模式与 BYOK 边界（P0 真实性整改后）**：

- 「事件追问」提供显式「缓存问答 / 实时模型」切换：访客仅可使用缓存问答（界面标注「不实时调用模型」），登录体验账号后可手动选择实时模型或缓存问答；前端明确展示 `response_origin`（`live_model` / `preset_cache` / 测试模型）与是否本次真实调用模型。
- 缓存问答优先返回**真模型预热缓存**（`data/qa_cache.json`，由 `scripts/prewarm_qa_cache.py` 调用真实模型生成并经 Verifier/Critic 链路把关通过，`answer_origin=prewarmed_live_model_verified`），每条附原文引用直链；响应中同时标明 `llm_invoked=false` 与本次费用为 0（`cost_note=free_public_cache`），不冒充当次实时模型调用。
- 可选 BYOK（`<YOUR_API_KEY>`）仅作浏览器本地配置预览（徽标为「本地配置预览 · 未接入后端」），保存预览草稿或点击卡片均不切换问答通道；后端不接收、不转发用户密钥。实时追问统一使用网站服务端默认模型通道，界面已移除硬编码「可用余额 ¥12.40」等示意数字。

浏览器在普通 HTTP 演示站 <http://139.9.140.104> 上不会注册 Service Worker。请在 HTTPS 或 localhost 下验证离线外壳，私有 API 始终走网络。

---

## 六、D6 评测结果速览（真实数据，非硬编码）

来源：`data/eval_report.json`、`data/eval_dataset.json`、`docs/eval_report.md`，
复现命令：`.venv\Scripts\python.exe scripts\run_eval_rsi.py`。

- D6 使用 `data/seed_events.json` 中 21 个真实公开事件（不含 `content_text` 正文键或正文值，仅保留字段名审计元数据）生成规则标注，直接调用 `openjiuwen.agent_evolving` 绕过 `openjiuwen.rsi` 缺少导出器依赖的问题。
- 数据集：基于 `data/seed_events.json` 的 **21 个真实多源公开事件**构建 **64 条案例**
  （train 40 / held-out test 24；按 `event_id` 划分 13 / 8 个事件，事件重叠 0，`leakage_verified=true`）。
- 评测器：真实 `openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator.batch_evaluate`；
  RSI 阈值搜索仅在 train 上进行，80 个候选组合，`test_used_for_tuning=false`。
- 阈值：baseline `url_title_match_threshold=0.6`、`diff_novelty_threshold=0.38`、
  `abstain_confidence_threshold=0.35` →
  tuned `0.35 / 0.5 / 0.65`。
- **调优参数线上闭环**：后端默认通过 `evolving.py::load_default_thresholds()` 读取 `data/eval_report.json` 的 `thresholds.tuned`（缺失时回退基线并如实记录），映射 `diff_novelty_threshold=0.5` 到运行时差分 `fact_overlap_threshold=0.5`（原先未接入调优报告时默认 `DiffThresholds.fact_overlap_threshold=0.62`），并开启 `strict_numeric_grounding=True`；可在 `GET /health` 的 `thresholds` 字段核验 `profile=tuned_eval_report`。`url_title_match_threshold` 与 `abstain_confidence_threshold` 用于 `evolving.py` 的探针级匹配/抑制判定。
- **P0 检索与核验防注水整改**：`evidence_lookup` 关键词无匹配时返回空 `claims` 与 `no_match=true`（不再静默回退塞入前 10 条无关事实），并附带 `report_id` 供引用；核验阶段喂入被引报道的公开证据片段，除引用 ID/URL 归属外强制通过 `evidence_support_check`（主题词覆盖/相似度 + 数字锚定，杜绝编造数值）；全句被拒（拒答）时不写入用户情景记忆（`memory_persisted=false`）；Reader 误用 `clm_` claim_id 或把引用放到下一行时会安全归一到真实 `report.id`（URL 不匹配仍 fail-closed），Critic 输出格式轻微损坏时仅恢复显式给出的 `index+verdict` 判定。回归测试见 `tests/test_p0_truthfulness.py`（全量 `pytest` 共 69 项通过）。
- held-out test（24 条）：

| 指标 | 方向 | Baseline | Tuned | Δ |
|---|---|---:|---:|---:|
| `match_accuracy` | ↑ | 0.7917 (19/24) | **1.0 (24/24)** | +0.2083 |
| `substantive_false_dup_rate` | ↓ | 0.0 (0/11) | 0.0 (0/11) | 0.0 |
| `correction_miss_rate` | ↓ | 0.0 (0/3) | 0.0 (0/3) | 0.0 |
| `repeat_open_reduction` | ↑ | 0.6160 | **0.6992** | +0.0832 |
| `composite_goodness` | ↑ | 0.8519 | **0.9248** | **+0.0729** |

- train（40 条）：`composite_goodness` 0.8525 → 0.9181；`match_accuracy` 0.825 → 1.0；
  `repeat_open_reduction` 0.5850 → 0.6724。

---

## 七、目录结构

```text
.
├── Dockerfile / docker-compose.yml / .env.example   # D7 2GB ECS 部署套件
├── pyproject.toml / LICENSE                          # Apache-2.0、openjiuwen==0.1.20.post1
├── README.md
├── data/
│   ├── seed_events.json          # 21 个真实公开事件投影（无 content_text）
│   ├── sample_feeds.opml         # 示例 OPML
│   ├── eval_dataset.json         # 64 条评测案例（40 train / 24 test）
│   └── eval_report.json          # D6 真实评测与 RSI 调优报告
├── docs/
│   ├── architecture.md           # 系统架构（含 Mermaid 图）
│   ├── technical_solution.md     # 技术方案深度说明
│   ├── deployment.md             # 部署与浸泡测试手册
│   └── eval_report.md            # D6 评测报告（脚本生成）
├── scripts/
│   ├── run_eval_rsi.py           # 生成并评测 64 案例 + train-only 阈值调优
│   ├── generate_icons.py         # 生成真实 PNG PWA 图标
│   └── soak_test.py              # D7 多评委并发稳定性 + 故障注入测试
├── src/auratracer_companion/
│   ├── corpus.py / schema.py / diff_engine.py / opml_audit.py
│   ├── tools.py / rails.py / team.py / memory.py / llm_config.py
│   ├── evolving.py / server.py
│   └── web/                      # v9 双态 PWA 界面（无外部 CDN 依赖）
├── ecosystem/
│   ├── ecosystem_report.md       # 生态资产与上游贡献总报告
│   ├── reusable_kit/             # 公开通用套件镜像（6 项资产，main@a2abf58）
│   ├── assets/                   # 仅供本项目内部集成演示
│   │   ├── auratracer-readonly-skill/      # Skill 资产
│   │   ├── auratracer-readonly-mcp/        # stdio MCP 连接器（零第三方依赖）
│   │   └── news-verifier-critic-team/      # 新闻核验专家团 + 10 案例夹具
│   └── upstream_contributions/
│       ├── 01-rsi-missing-opentelemetry-exporter/
│       ├── 02-simple-memory-index-24char-id-silent-drop/
│       └── 03-agent-rail-after-tool-call-msg-sync/
└── tests/                        # 测试（含 v8、v9 回归）
```

---

## 八、openJiuwen 生态资产与上游贡献

独立公开套件 [openjiuwen-agent-kit](https://github.com/yklbigdata/openjiuwen-agent-kit)（`main@a2abf58`，[verify 全绿](https://github.com/yklbigdata/openjiuwen-agent-kit/actions/runs/51571375220)，隔离测试 **49/49 passed**）提供 6 项通用资产：3 个 Skill/专家团与 3 个 `agent-plugin`。

| 资产 | 位置 | 作用 |
|---|---|---|
| [`openjiuwen-citation-gate-team`](https://agentichub.openjiuwen.com/skills/9d73d252d113460790284dd742d9c620) | `skills/` · SwarmSkill / 专家团 | 双 `ReActAgent` 逐句共识门禁，含 3 个非新闻领域夹具（**Hub 已上架**） |
| [`openjiuwen-tool-output-guard`](https://agentichub.openjiuwen.com/skills/94e60ce206214f918aad6076b9a292dd) | `skills/` · Skill / `AgentRail` | 脱敏工具输出，并同步 `tool_result` 与 `tool_msg.content`（**Hub 已上架**） |
| [`openjiuwen-compat-preflight`](https://agentichub.openjiuwen.com/skills/5094859c906e457baa302b4b7123cc72) | `skills/` · Skill + CLI | 探测 `#4193`/`#4366`、`#4382`、`#4367`、`#4368` 与 `update_variables`（**Hub 已上架**） |
| [`openjiuwen-memory-safe-plugin`](https://github.com/yklbigdata/openjiuwen-agent-kit/tree/main/plugins/openjiuwen-memory-safe-plugin) | `plugins/` · `agent-plugin` | 24 字符槽位映射（`#4367`）、按 `(user, scope)` 加锁（`#4109`）、变量补注册（**已提交 Hub 审核**，[Hub 条目](https://agentichub.openjiuwen.com/assets/24c05ec6b1c04d78a0b480cf6c498169)审核通过后公开） |
| [`openjiuwen-eval-holdout-plugin`](https://github.com/yklbigdata/openjiuwen-agent-kit/tree/main/plugins/openjiuwen-eval-holdout-plugin) | `plugins/` · `agent-plugin` | 按组防泄漏切分，直接调用 `MetricEvaluator`（避开 `#4366`）（**已提交 Hub 审核**，[Hub 条目](https://agentichub.openjiuwen.com/assets/4ab0ad33f43545cd8baba79b587ab41b)审核通过后公开） |
| [`openjiuwen-snapshot-paginator-plugin`](https://github.com/yklbigdata/openjiuwen-agent-kit/tree/main/plugins/openjiuwen-snapshot-paginator-plugin) | `plugins/` · `agent-plugin` | 快照一致分页，处理 `409`/`429`/`503`，并限制 SSRF 与跨域重定向（**已提交 Hub 审核**，[Hub 条目](https://agentichub.openjiuwen.com/assets/814a35bb690c4b6c8c2b52824d1c1b94)审核通过后公开） |

已完成 Agentic Hub Git 源接入（仓库 `https://github.com/yklbigdata/openjiuwen-agent-kit.git`，分支 `main`，技能目录 `skills`）。前 3 个 Skill 已通过审核上架（`APPROVED`，未登录公开可访问）；后 3 个通用 `agent-plugin` 已于 2026-12-30 上传，当前平台状态为「审核中」（`PENDING`，审核期间详情页仅作者登录可见，故上表主链接指向匿名可访问的公开源码目录，符合官方对尚未完成发布贡献的阶段性证明口径）。

GitCode 社区实践分享：已在 [GitCode 赛事讨论区 #830](https://gitcode.com/org/openJiuwen/discussions/830) 发布技术实践帖（[评论直达](https://gitcode.com/org/openJiuwen/discussions/830#discussion-comment-b9657b1b525a4e5f9e8549578960bbc6)）。

通用套件源码见 [ecosystem/reusable_kit/](ecosystem/reusable_kit/)。[ecosystem/assets/](ecosystem/assets/) 仅供本项目内部集成演示，不作为社区通用资产上架。

上游修复 [PR #4369](https://github.com/openJiuwen-ai/agent-core/pull/4369)（`fcd7d18`）与 [PR #4370](https://github.com/openJiuwen-ai/agent-core/pull/4370)（`f507598`）均为 **`ci-successful`**，待维护者合入。进展见[复赛行动指南](docs/demo_action_guide.md)。

| 上游缺陷复现包（目标 `github.com/openJiuwen-ai/agent-core`） | 复现结果 |
|---|---|
| [#4366](https://github.com/openJiuwen-ai/agent-core/issues/4366) `01-rsi-missing-opentelemetry-exporter` | `REPRODUCED: True`（`ModuleNotFoundError: No module named 'opentelemetry.exporter'`） |
| [#4367](https://github.com/openJiuwen-ai/agent-core/issues/4367) `02-simple-memory-index-24char-id-silent-drop` | `REPRODUCED: True`（34 字符 ID 写入成功但 `list_memories` 返回 0 条） |
| [#4368](https://github.com/openJiuwen-ai/agent-core/issues/4368) `03-agent-rail-after-tool-call-msg-sync` | `REPRODUCED: True`（只改 `tool_result` 不更新 `tool_msg.content`，模型仍收到原始私有内容） |

每个复现包均包含 `ISSUE.md`、`repro.py`、`PROPOSED_PATCH.md` 与真实运行输出
`VERIFIED_OUTPUT.txt`。

---

## 九、测试与验证

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

- `pytest -v` 覆盖核心 API、真实 openJiuwen 运行时与离线模型、记忆、评测、生态资产及 v8/v9 界面契约。
- `python ecosystem/assets/news-verifier-critic-team/verifier_critic_pack.py`：10 条案例，`all_passed=true`。
- 线上浸泡命令：`python scripts/soak_test.py --base-url http://139.9.140.104 --minutes 30`。进度见[复赛行动指南](docs/demo_action_guide.md)。

---

## 十、隐私与开源协议

- **零私有正文**：数据模型 `schema.py` 无 `content_text` 字段；
  `corpus.sanitize_public_payload` 与 `rails.strip_private_content_text`
  在加载、响应与模型/工具钩子两侧递归剥离 `content_text` / `*_content_text` / `full_text` 等私有字段。
- **零密钥入库**：服务端 `MAAS_API_KEY` 与 `SUBQ_API_KEY` 仅从环境变量读取，`.env` 被 `.gitignore` 忽略；
  仓库与文档不含任何密钥；`GET /health` 不返回密钥。
- **零数据库入库**：`*.db`、`*.db-wal`、`*.db-shm` 与 `data/runtime/` 均被 `.gitignore` 忽略；
  运行期 SQLite 仅存放于持久化卷 `data/runtime/`。
- **用户数据可控**：`GET /api/companion/memory/export` 导出全部游标/消息/笔记；
  `DELETE /api/companion/memory` 删除该用户全部数据；同步接口必须 `consent=true`。
- **开源协议**：代码、评测数据投影、生态资产与复现脚本均为 **Apache-2.0**，见根目录 `LICENSE`。
---

## 十一、文档索引

- 架构图与分层设计：[`docs/architecture.md`](docs/architecture.md)
- 技术方案与评测细节：[`docs/technical_solution.md`](docs/technical_solution.md)
- 部署、环境变量与 30 分钟浸泡测试：[`docs/deployment.md`](docs/deployment.md)
- D6 评测报告：[`docs/eval_report.md`](docs/eval_report.md)
- 生态资产与上游贡献报告：[`ecosystem/ecosystem_report.md`](ecosystem/ecosystem_report.md)
- [通用套件接入与验证](https://github.com/yklbigdata/openjiuwen-agent-kit) · [复赛行动指南与上游 PR 跟进](docs/demo_action_guide.md)
