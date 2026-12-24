# 智迹闻伴读实践：怎样让智能体只讲读者还没读过的进展？

一篇转载换了标题，读者就该再读一次吗？我们在智迹闻伴读（AuraTracer Companion）里把这个问题拆成两步：先确定读者看过哪些事实，再逐句核验候选回答。

## 从已读游标到逐句核验

用户标记读到哪篇报道后，`LongTermMemory` 保存已读游标。下次打开简报，差分引擎按游标重建已读范围，分开列出新增、更正和风险提示，保留未变化事件供回查。

用户追问时，`Workflow` 编排 Reader、Verifier 和 Critic 三个 `ReActAgent`。Reader 通过 `LocalFunction` 工具取证，Verifier 核对引用 ID 和来源链接，Critic 检查旧事实是否被包装成新进展、转载是否被称为一手来源。按句子索引合并两份裁决，缺一份就拒答。`AgentRail` 同时约束工具返回和最终输出。这样即使引用真实，重复报道也可能被拦下。

离线用 `MetricEvaluator.batch_evaluate` 调整匹配和差分阈值。`docs/eval_report.md` 记录了按事件隔离的 40 条训练样本和 24 条测试样本。仅在训练集选阈值后，留出集匹配准确率从 0.7917 提升到 1.0。这个结果只覆盖该组样本。

## 三个容易漏测的环节

- **先测干净安装。** 默认安装下导入 `openjiuwen.rsi`（`0.1.20.post1`）缺少 `opentelemetry.exporter`。我们直接从 `openjiuwen.agent_evolving` 使用 `Case`、`Metric` 和 `MetricEvaluator`（核查 `develop@3870f17` 已将相关导出器导入下沉至函数内按需加载）。[GitHub #4366](https://github.com/openJiuwen-ai/agent-core/issues/4366) ↔ [GitCode #2937](https://gitcode.com/openJiuwen/agent-core/issues/2937)
- **写完记忆再测分页。** `SimpleMemoryIndex` 按 24 字符切分 ID，变长 ID 可能按 ID 可查却在列表里消失。我们在应用层临时使用 24 字符定长 ID，并已提交向上兼容的修复 PR。[GitHub #4367](https://github.com/openJiuwen-ai/agent-core/issues/4367) ↔ [GitCode #2938](https://gitcode.com/openJiuwen/agent-core/issues/2938) · [PR #4369](https://github.com/openJiuwen-ai/agent-core/pull/4369)
- **检查下一轮模型收到的消息。** 在 `AgentRail.after_tool_call` 里只改 `tool_result`，已经构造好的消息仍可能保留原值。我们同步净化 `tool_result` 和 `tool_msg.content`，并已提交 `ToolCallInputs.rewrite_tool_result` 辅助方法与文档 PR。[GitHub #4368](https://github.com/openJiuwen-ai/agent-core/issues/4368) ↔ [GitCode #2939](https://gitcode.com/openJiuwen/agent-core/issues/2939) · [PR #4370](https://github.com/openJiuwen-ai/agent-core/pull/4370)

## 本地复现

[项目仓库](https://github.com/yklbigdata/auratracer-companion-demo) 的 `ecosystem/assets/` 下有三个 Apache-2.0 资产：只读 Skill 约定分页和引用格式，MCP Connector 用标准输入输出查询公开样例，Verifier + Critic Expert Team 可单独运行共识夹具。取得仓库后，在 Python 3.12 虚拟环境的仓库根目录执行：

```bash
python -m pip install -e '.[dev]'
python scripts/pack_agentichub_assets.py --validate-only
python -m pytest -q tests/test_ecosystem_assets.py
python ecosystem/assets/news-verifier-critic-team/verifier_critic_pack.py
for script in ecosystem/upstream_contributions/*/repro.py; do python "$script"; done
```

复现脚本针对 `openjiuwen==0.1.20.post1`，可与各目录的 `VERIFIED_OUTPUT.txt` 对照。专家团夹具使用离线判定，适合先验证无引用、旧闻翻新和来源误标能否被拦下。
