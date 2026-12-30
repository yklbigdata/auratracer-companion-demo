# 智迹闻伴读复赛行动指南

**最新排期口径（按官方群通知与官网实测交叉核对）**：

- 官方【重要通知】（用户转述原文，2026-12-28）：**复赛 DEMO 提交截止时间调整至 `2027-01-03 24:00`**；复赛评审时间调整为 **`2027-01-04`—`2027-01-10`**。原文提醒：「12月30日之后华为云大赛官网将进行维护，临时关闭。此期间请将作品提交至赛事邮箱：`contest@openjiuwen.com`；**已经在官网完成提交的队伍无需重复提交**。」
- 华为云大赛页头横幅当前显示 `DEMO提交截止时间：2027-01-31`（平台级展示字段），AtomGit 赛事页 `https://competitions.atomgit.com/competition/2101924684006498306/intro` 赛程表也显示 `DEMO 开发 2026/12/30`、`DEMO 评审 2027/1/31`，但 **AtomGit 赛事页当前只有「赛事介绍 / 赛题发布 / 作品投票 / 获奖名单 / 赛事QA」五个页签，无作品提交入口**；实际提交通道仍是华为云「提交作品」页，维护期备用通道为官方邮箱。
- **本队已于 `2026-12-30 20:19:45` 在华为云官网完成首次正式提交**（额度 `1/10`，状态 `评分中`），符合官方「已经在官网完成提交的队伍无需重复提交」豁免条件。完整回执见 [提交回执记录](submission_receipt_20261230.md)。

本页是进度的单点真相。每次功能变更、PR 状态变化或压测完成后，由经办人直接更新对应行，写明日期、责任人、状态和可复核路径。待办只在取得实际证据后勾选。

## 评分对照（满分 100 分）

| 维度 | 分值 | 当前状态与核验动作 | 责任归属 |
|---|---:|---|---|
| Agent 创新与应用价值 | 30 | 已实现已读版本差分。按 [README](../README.md) 标记已读并对照新增、更正与已读排除项 | 产品与演示负责人 |
| Agent 技术与系统设计 | 30 | 已实现逐句共识与拒答。核对 [架构](architecture.md)、[技术方案](technical_solution.md) 和下方稳定性记录 | 后端负责人 |
| openJiuwen 生态使用 | 20 | 已接入工作流、记忆与离线评测。核对 [评测报告](eval_report.md) 和 `src/auratracer_companion/team.py` | Agent 开发负责人 |
| openJiuwen 生态贡献 | 20 | 2 个上游修复 PR（`#4369`、`#4370`，均 **`ci-successful`**）+ 独立公开通用仓 [openjiuwen-agent-kit](https://github.com/yklbigdata/openjiuwen-agent-kit)（`main@a2abf58`，CI 全绿：**3 个 Skill/专家团 + 3 个通用 `agent-plugin` 插件**，49/49 独立测试通过） | 生态负责人 |

## 五类提交物

正式包名与 ZIP 内根目录为 **`DEMO-智迹闻-智迹闻伴读`**（与官网团队名「智迹闻」完全一致）。**赛事方明确要求：提交包内严禁放任何代码类文件，所有源码统一托管在 GitHub**（`auratracer-companion-demo` + `openjiuwen-agent-kit`）。提交包严格遵循官方《DEMO开发说明》4.2 目录结构，排除全部源码与代码类文件，压缩包远小于 500 MB。

| 类别 | 证据路径 | 状态 | 责任归属 |
|---|---|---|---|
| 项目说明 | [README.md](../README.md) | 已有，提交前复核入口 | 项目负责人 |
| 技术文档 | [docs/architecture.md](architecture.md)、[docs/technical_solution.md](technical_solution.md)、[docs/deployment.md](deployment.md) | 已有，按部署步骤复核 | 开发负责人 |
| 生态报告 | [ecosystem/ecosystem_report.md](../ecosystem/ecosystem_report.md) | 已回填 3 个已上架 Hub 链接、3 个审核中 Hub 条目链接、6 个匿名可访问公开源码目录与 #830 实践帖链接 | 生态负责人 |
| 演示视频 | `demo/demo_video.mp4` | 已生成并核验：1920×1080 H.264+AAC、176.2s（≤3 分钟）、6.6 MB、有声且全程烧录字幕 | 演示负责人 |
| 答辩材料 | `presentation/defense.pptx` | 已更新生成：18 页（10–25 页区间），团队名统一「智迹闻」，Hub/Issue/PR 信息已更新（可由 `python scripts/build_defense_pptx.py` 重建） | 答辩负责人 |

## 运行与稳定性

以下为 2026-12-24 用户提供的部署和实测记录。运维负责人负责复核和回填。

- [x] [演示站](http://139.9.140.104) 运行 `main@96da73a`，模型 `antdigital/ling-3.2-air`，缓存版本 `companion-shell-v9-2`，`source_bodies_included: false`。机会中心已修正为「复赛 / 总奖金 ¥38.5 万」。复核 `/health` 与首页。
- [x] 16:41 CST，`POST http://139.9.140.104/api/companion/qa` 返回 HTTP 200（约 25s），`execution_mode=openjiuwen_live_llm`，`workflow_id=companion-qa-workflow`，`workflow_state=COMPLETED`。7 条有证据引用（grounded citations），2 条 Verifier/Critic 弃答（abstentions），0 个 `content_text` 键。测试账号已清理（HTTP 200）。
- [x] 5 秒冒烟通过。140 请求，120 次 2xx，20 次预期故障注入 400，0 次 5xx，0 连接错误。`p50=64.04ms`，`p95=145.45ms`。复测入口为 `python scripts/soak_test.py --duration-seconds 5`。
- [x] 2026-12-25 18:17 CST 复核 [演示站](http://139.9.140.104)：`ok: true`，`PID 418571`，`NRestarts=0`，持续稳定 **25.6h+**，内存 `633 MiB / 1.7 GiB`，Swap `0 B`。
- [x] 30 分钟连续稳定性压测已完成（2026-12-24 16:39:41–17:09:50 CST，`concurrency=4`，`1800.0s`，`2,446` 轮，`34,244` 请求）：
  - **客户端实测（`soak_report_30m.json`）**：`29,349` 次 2xx、`4,892` 次预期故障注入 400（`malformed_opml` `2,446` + `missing_header` `2,446`）、`0` 连接错误、`0` 非预期状态；记录到 `3` 次 `502`（`/sw.js`、`/health`、`/api/companion/memory` 各 1 次，耗时均约 `5.01s`：`5008.87 / 5016.43 / 5007.73 ms`，成功率 `99.991%`），`mean=210.52ms`、`p50=69.93ms`、`p95=1090.73ms`、`max=5016.43ms`；因严格门禁要求客户端 `unhandled_5xx == 0`，报告 `passed=false`。
  - **服务端取证（`huawei-demo` nginx + systemd）**：压测窗口内 `auratracer-companion.service` 维持同一 `MainPID=418571`、`NRestarts=0`（内存 `622 MiB / 1.7 GiB`，Swap `0 B`）；`/var/log/nginx/access.log`（当日共 `34,825` 请求）与 `error.log` 在压测窗口内记录 **`0` 次 5xx**（全天唯一 1 次 `502` 在 `16:39:15`，即压测启动前 26 秒的发布重启窗口）。客户端 3 次 `5.01s` 的 `502` 未抵达服务端 nginx，具体网络/代理环节原因待查。

普通 HTTP 站点不注册 Service Worker，HTTPS 或 localhost 可用。BYOK 仅保留本地配置预览（界面明示「本地配置预览 · 未接入后端」，点击或保存草稿不切换通道），演示后端不接收也不转发用户 BYOK Key 到 `/api/companion/qa`。问答页提供显式「缓存问答 / 实时模型」切换：访客只能用缓存问答（标注「不实时调用模型」），缓存优先返回 `data/qa_cache.json` 中真模型预热且已核验的结果（`answer_origin=prewarmed_live_model_verified`）并附引用直链；界面不再展示硬编码余额。

## 上游贡献

生态负责人于 2026-12-24 将三个 GitHub Issue 全部改写为中文，保持 GitCode 自动双向同步。各目录含 `ISSUE.md`、`repro.py`、`VERIFIED_OUTPUT.txt` 和 `PROPOSED_PATCH.md`。

| 配对记录 | 本地证据 | `develop@0.1.23` 核查与下一步 |
|---|---|---|
| [GitHub #4366](https://github.com/openJiuwen-ai/agent-core/issues/4366) ↔ [GitCode #2937](https://gitcode.com/openJiuwen/agent-core/issues/2937) | [默认安装导入 openjiuwen.rsi 缺少 opentelemetry.exporter](../ecosystem/upstream_contributions/01-rsi-missing-opentelemetry-exporter/ISSUE.md) | 经 `develop@3870f17` 全仓核查，全部 6 处 `opentelemetry.exporter` 导入均已下沉至函数体内按需导入，且 `opentelemetry-sdk>=1.45.1` 已列为基础依赖；已补充[核查评论](https://github.com/openJiuwen-ai/agent-core/issues/4366#issuecomment-8027292989)，不重复提交 PR |
| [GitHub #4367](https://github.com/openJiuwen-ai/agent-core/issues/4367) ↔ [GitCode #2938](https://gitcode.com/openJiuwen/agent-core/issues/2938) | [SimpleMemoryIndex 静默漏列非 24 字符 ID](../ecosystem/upstream_contributions/02-simple-memory-index-24char-id-silent-drop/ISSUE.md) | 已提交中文 **[PR #4369](https://github.com/openJiuwen-ai/agent-core/pull/4369)**（`fcd7d18`，`68 passed`，**`ci-successful`**，待维护者合入） |
| [GitHub #4368](https://github.com/openJiuwen-ai/agent-core/issues/4368) ↔ [GitCode #2939](https://gitcode.com/openJiuwen/agent-core/issues/2939) | [AgentRail.after_tool_call 仅改 tool_result 不同步 tool_msg.content](../ecosystem/upstream_contributions/03-agent-rail-after-tool-call-msg-sync/ISSUE.md) | 已提交中文 **[PR #4370](https://github.com/openJiuwen-ai/agent-core/pull/4370)**（`f507598`，`37 passed`，**`ci-successful`**，待维护者合入） |

### 通用生态资产（独立公开仓，零本项目耦合）

> 原 `ecosystem/assets/` 下 3 个旧资产（`auratracer-readonly-skill`、`auratracer-readonly-mcp`、`news-verifier-critic-team`）存在本项目耦合，**已降级为「仅供本项目内部集成，不作为 Agentic Hub 通用资产上架」**。

独立公开仓（Apache-2.0，**`main@a2abf58`**，[verify 全绿](https://github.com/yklbigdata/openjiuwen-agent-kit/actions/runs/51571375220)，独立测试 **`49/49 passed`**）：**[yklbigdata/openjiuwen-agent-kit](https://github.com/yklbigdata/openjiuwen-agent-kit)**。本仓 `ecosystem/reusable_kit/` 已镜像上述 6 项资产及配套源码、清单、夹具、文档、测试、脚本、套件 `LICENSE`、`.gitignore`（41 个文件，不含 `.git/`、`.github/`）。打包校验扫描这 41 个文件：项目专属词 0、符号链接 0、常见密钥特征 0，清单与技能头 6 项通过。根目录 `LICENSE` 已换为完整 Apache-2.0 正文（202 行），版权行为 `Copyright 2026 AuraTracer Team (智迹闻队)`，无 `[yyyy]` / `[name of copyright owner]` 占位符。

| 通用资产 | 目录 / 类型 | 解决的跨项目问题 |
|---|---|---|
| `openjiuwen-citation-gate-team` | `skills/` · SwarmSkill / 专家团（`agent_group`） | 纯 `openjiuwen` 双 `ReActAgent` 逐句共识门禁，可配置 `source_tiers` 与 `prior_facts`，内置软件发布说明、学术文献综述、企业知识库问答 3 领域夹具 |
| `openjiuwen-tool-output-guard` | `skills/` · Skill / 通用 `AgentRail`（`plugin`） | 零 `harness` 依赖挂普通 `ReActAgent`；递归剥离嵌套敏感键、正则脱敏、双写同步 `tool_result` + `tool_msg.content`（防 `#4368`）、不可信边界标签与字节截断审计 |
| `openjiuwen-compat-preflight` | `skills/` · Skill + 零依赖诊断 CLI | 一键探测 `#4193`/`#4366`、`#4382`（`LogExportResult`）、`#4367`、`#4368` 与 `LongTermMemory.update_variables` 行为并给出修复建议 |
| `openjiuwen-memory-safe-plugin` | `plugins/` · `agent-plugin`（`package_type: "plugin"`） | 确定性 24 字符槽位映射解决 `SimpleMemoryIndex` 变长 ID 静默丢弃（`#4367`），按 `(user, scope)` 锁解决并发覆盖（`#4109`），并提供 `safe_upsert_variables` 自动补注册 |
| `openjiuwen-eval-holdout-plugin` | `plugins/` · `agent-plugin`（`package_type: "plugin"`） | 按组防泄漏切分 + 直接调用 `MetricEvaluator`（规避 `#4193`/`#4366`），内置客服工单与企业文档 2 个无关领域夹具 |
| `openjiuwen-snapshot-paginator-plugin` | `plugins/` · `agent-plugin`（`package_type: "plugin"`） | 跨页快照一致（`build_id`/`If-Match`+`ETag`）、`409` 自动重启、`429 Retry-After` 退避、`503` fail-closed 与 SSRF / 跨域重定向 / 响应上限防护 |

## 人工操作（用户登录浏览器完成）

- [x] 已用 `yklbigdata` 签署 **[CLA Assistant](https://cla-assistant.io/openJiuwen-ai/agent-core?pullRequest=4369)**，`#4369`、`#4370` 的 `license/cla=SUCCESS`（若同时参与 GitCode MR，可另签 [GitCode 个人 CLA](https://clasign.osinfra.cn/sign-cla/68ee0908765718ad08bab9ee/individual)）。
- [x] 用户已确认在 [Agentic Hub](https://agentichub.openjiuwen.com/) 完成 **Git 源接入** 与 **3 个新插件 ZIP 上传**：
  - 仓库 URL（https）：`https://github.com/yklbigdata/openjiuwen-agent-kit.git`
  - 分支或 tag：`main`
  - 技能根目录：`skills`
  - 已上传 ZIP：`openjiuwen-memory-safe-plugin`、`openjiuwen-eval-holdout-plugin`、`openjiuwen-snapshot-paginator-plugin`
  - 单品审核链接与状态：3 个 Skill 已上架（`APPROVED`，匿名可访问已实测），3 个 `agent-plugin` 已正确归入 `agent-plugin` 类型并处于「审核中」（`PENDING`，审核期间仅作者可见，公开源码目录可匿名核验；完整 URL 见 [ecosystem_report.md](../ecosystem/ecosystem_report.md) 第三节表格）。
- [x] 已将 [技术实践帖](../ecosystem/community_share_post.md) 发布到 [GitCode 赛事讨论区 #830](https://gitcode.com/org/openJiuwen/discussions/830#discussion-comment-b9657b1b525a4e5f9e8549578960bbc6)（2026-12-30，账号 `qq_42959513`）。
- [x] [yklbigdata/auratracer-companion-demo](https://github.com/yklbigdata/auratracer-companion-demo) 已公开（Public，Apache-2.0），匿名访问已验证。
- [x] 已按官方 4.2 规范生成零代码包 `DEMO-智迹闻-智迹闻伴读.zip` 并上传至[华为云提交页](https://developer.huaweicloud.com/competition/information/1300000328/submission)（2026-12-30 20:19:45 提交成功，额度 `1/10`，作品列表状态 `评分中`；详见 [提交回执记录](submission_receipt_20261230.md)）。若维护期官网临时关闭且本队需要提交更新版，可按官方通知发至 `contest@openjiuwen.com` 并在邮件中注明「团队：智迹闻（已在官网于 2026-12-30 20:19:45 完成首次提交，本次为优化更新版）」。
