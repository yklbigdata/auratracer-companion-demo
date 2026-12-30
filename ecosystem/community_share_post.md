# 智迹闻伴读实践：怎样让智能体只讲读者还没读过的进展？

一篇转载换了标题，读者就该再读一次吗？我们在智迹闻伴读（AuraTracer Companion）里把这个问题拆成两步：先确定读者看过哪些事实，再逐句核验候选回答。

## 从已读游标到逐句核验

用户标记读到哪篇报道后，`LongTermMemory` 保存已读游标。下次打开简报，差分引擎按游标重建已读范围，分开列出新增、更正和风险提示，保留未变化事件供回查。

用户追问时，`Workflow` 编排 Reader、Verifier 和 Critic 三个 `ReActAgent`。Reader 通过 `LocalFunction` 工具取证，Verifier 核对引用 ID 和来源链接，Critic 检查旧事实是否被包装成新进展、转载是否被称为一手来源。按句子索引合并两份裁决，缺一份就拒答。`AgentRail` 同时约束工具返回和最终输出。这样即使引用真实，重复报道也可能被拦下。

离线用 `MetricEvaluator.batch_evaluate` 调整匹配和差分阈值。`docs/eval_report.md` 记录了按事件隔离的 40 条训练样本和 24 条测试样本。仅在训练集选阈值后，留出集匹配准确率从 0.7917 提升到 1.0。这个结果只覆盖该组样本。

## 三个容易漏测的环节

- **先测干净安装。** 默认安装下导入 `openjiuwen.rsi`（`0.1.20.post1`）缺少 `opentelemetry.exporter`。我们直接从 `openjiuwen.agent_evolving` 使用 `Case`、`Metric` 和 `MetricEvaluator`（核查 `develop@3870f17` 已将相关导出器导入下沉至函数内按需加载）。[GitHub #4366](https://github.com/openJiuwen-ai/agent-core/issues/4366) ↔ [GitCode #2937](https://gitcode.com/openJiuwen/agent-core/issues/2937)
- **写完记忆再测分页。** `SimpleMemoryIndex` 按 24 字符切分 ID，变长 ID 可能按 ID 可查却在列表里消失。我们在应用层临时使用 24 字符定长 ID，并已提交向上兼容的修复 PR。[GitHub #4367](https://github.com/openJiuwen-ai/agent-core/issues/4367) ↔ [GitCode #2938](https://gitcode.com/openJiuwen/agent-core/issues/2938) · [PR #4369](https://github.com/openJiuwen-ai/agent-core/pull/4369)（`fcd7d18`，**`ci-successful`**，待维护者合入）
- **检查下一轮模型收到的消息。** 在 `AgentRail.after_tool_call` 里只改 `tool_result`，已经构造好的消息仍可能保留原值。我们同步净化 `tool_result` 和 `tool_msg.content`，并已提交 `ToolCallInputs.rewrite_tool_result` 辅助方法与文档 PR。[GitHub #4368](https://github.com/openJiuwen-ai/agent-core/issues/4368) ↔ [GitCode #2939](https://gitcode.com/openJiuwen/agent-core/issues/2939) · [PR #4370](https://github.com/openJiuwen-ai/agent-core/pull/4370)（`f507598`，**`ci-successful`**，待维护者合入）

## 可直接复用的独立通用套件（Apache-2.0）

我们把跨项目通用能力抽离成零业务耦合的独立公开仓库 **[yklbigdata/openjiuwen-agent-kit](https://github.com/yklbigdata/openjiuwen-agent-kit)**（`main@a2abf58`，隔离测试 **49/49 passed**；3 个 Skill/专家团 + 3 个通用 `agent-plugin`，支持 Agentic Hub「Git 源」批量导入，`main` / `skills`）：

- [**`openjiuwen-citation-gate-team`**](https://agentichub.openjiuwen.com/skills/9d73d252d113460790284dd742d9c620)（SwarmSkill / 专家团，**Agentic Hub 已上架**）：纯 `openjiuwen` 双 `ReActAgent` 逐句共识门禁，可配置权威层级与已知事实集，内置软件发布说明、学术文献综述与企业知识库问答 3 领域夹具；
- [**`openjiuwen-tool-output-guard`**](https://agentichub.openjiuwen.com/skills/94e60ce206214f918aad6076b9a292dd)（Skill / 通用 `AgentRail`，**Agentic Hub 已上架**）：零 `harness` 依赖挂普通 `ReActAgent`，覆盖嵌套 JSON 敏感键递归剥离、正则脱敏、`tool_result` + `tool_msg.content` 双写同步（防 `#4368`）、不可信内容边界标签与字节上限审计；
- [**`openjiuwen-compat-preflight`**](https://agentichub.openjiuwen.com/skills/5094859c906e457baa302b4b7123cc72)（Skill + 零依赖 CLI，**Agentic Hub 已上架**）：一键探测 `#4193`/`#4366`、`#4382`（`LogExportResult`）、`#4367`、`#4368` 及 `LongTermMemory.update_variables` 兼容性；
- [**`openjiuwen-memory-safe-plugin`**](https://agentichub.openjiuwen.com/assets/24c05ec6b1c04d78a0b480cf6c498169)（`agent-plugin`，已提交 Hub 审核中）：确定性 24 字符槽位映射解决变长 ID 静默丢弃（`#4367`），按 `(user, scope)` 加锁避免并发覆盖（`#4109`），并自动补注册缺失变量；
- [**`openjiuwen-eval-holdout-plugin`**](https://agentichub.openjiuwen.com/assets/4ab0ad33f43545cd8baba79b587ab41b)（`agent-plugin`，已提交 Hub 审核中）：按组防泄漏切分，直接调用 `MetricEvaluator`（避开 `#4366`），内置客服工单与企业文档夹具；
- [**`openjiuwen-snapshot-paginator-plugin`**](https://agentichub.openjiuwen.com/assets/814a35bb690c4b6c8c2b52824d1c1b94)（`agent-plugin`，已提交 Hub 审核中）：跨页快照一致，处理 `409` / `429` / `503`，并限制 SSRF、跨域重定向与响应上限。

```bash
git clone https://github.com/yklbigdata/openjiuwen-agent-kit.git
cd openjiuwen-agent-kit
python -m pip install ".[eval]" pytest
python -m pytest -v tests
python skills/openjiuwen-compat-preflight/compat_preflight.py
```

（另附本项目内部复现脚本：`ecosystem/upstream_contributions/*/repro.py` 针对 `openjiuwen==0.1.20.post1`，可与各目录 `VERIFIED_OUTPUT.txt` 对照。）

---

**参赛团队：智迹闻** ｜ 项目：[AuraTracer Companion 开源仓库](https://github.com/yklbigdata/auratracer-companion-demo)（Apache-2.0，`pytest` 60 passed） ｜ 在线 DEMO：<http://139.9.140.104>
