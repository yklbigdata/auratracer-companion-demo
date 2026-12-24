# `AgentRail.after_tool_call` 中仅改写 `ctx.inputs.tool_result` 不会更新模型可见的 `ctx.inputs.tool_msg.content`

双向同步： [GitHub #4368](https://github.com/openJiuwen-ai/agent-core/issues/4368) ↔ [GitCode #2939](https://gitcode.com/openJiuwen/agent-core/issues/2939)

**发现场景：** 智迹闻伴读（AuraTracer Companion，基于 `openjiuwen==0.1.20.post1` 构建）
**目标仓库：** `openJiuwen-ai/agent-core`
**复现版本：** `openjiuwen==0.1.20.post1`，Python 3.12（经核查，`develop@0.1.23` 的 `resolve_tool_message` 仍保持相同行为）

## 问题摘要

在 `AgentRail.after_tool_call` 钩子中，`ctx.inputs`（`ToolCallInputs`）同时暴露了结构化结果 `tool_result` 与发送给模型的消息 `tool_msg`（`ToolMessage`）。`AbilityManager._execute_single_tool_call` 在执行 `after_tool_call` 之前已经用原始工具返回值构造好了 `ToolMessage(content=str(result), ...)`；而在钩子执行完成后，`resolve_tool_message` 只要 `inputs.tool_msg` 非 `None` 就直接返回该对象。

因此，如果某个安全/脱敏 Rail 在 `after_tool_call` 中**只改写了 `ctx.inputs.tool_result` 而未同步改写 `ctx.inputs.tool_msg.content`**，模型在下一轮仍然会看到原始未脱敏的工具输出（包括私密字段），而结构化追踪日志中却显示已脱敏，容易形成隐蔽的数据泄漏风险。

## 复现环境

- `openjiuwen==0.1.20.post1`（且 `develop@0.1.23` 的 `ability_manager.py` 行为一致）
- Python 3.12

## 复现步骤

在仓库根目录运行，实测输出见 [VERIFIED_OUTPUT.txt](VERIFIED_OUTPUT.txt)。

```bash
python ecosystem/upstream_contributions/03-agent-rail-after-tool-call-msg-sync/repro.py
```

脚本使用真实的 `ReActAgent` + `LocalFunction` 工具（返回包含 `PRIVATE_BODY_SHOULD_NOT_REACH_MODEL` 的字典）以及记录模型所见 tool message 的桩模型，对比两个 `AgentRail` 实现：

- `ResultOnlyRewriteRail`：仅改写 `ctx.inputs.tool_result`；
- `BothRewriteRail`：同时改写 `ctx.inputs.tool_result` 与 `ctx.inputs.tool_msg.content`。

## 实际结果

- 使用 `ResultOnlyRewriteRail` 时，虽然钩子内 `ctx.inputs.tool_result` 已被替换为脱敏结果，但模型收到的 `tool` 消息仍包含原始隐私内容 `PRIVATE_BODY_SHOULD_NOT_REACH_MODEL`（`secret_reached_model: true`）；
- 使用 `BothRewriteRail` 时，模型仅收到脱敏后的 `{"ok": true}`（`secret_reached_model: false`）。

## 期望结果

- **方案 A（推荐）：** 在 `AFTER_TOOL_CALL` 钩子链结束后，若 `inputs.tool_result` 被 Rail 替换而 `inputs.tool_msg` 仍是原始对象，运行时应根据改写后的 `tool_result` 同步重新渲染 `tool_msg.content`（保持与钩子前一致的渲染规则）；或
- **方案 B：** 在 `ToolCallInputs` 上提供显式辅助方法（如 `rewrite_tool_result(value, render=str)`）并在 `AgentRail.after_tool_call` 文档中明确说明 `tool_msg.content` 才是模型可见载荷。

## 影响与下游绕过方式

- 只修改 `ctx.inputs.tool_result` 的脱敏/过滤 Rail 会在日志里看似生效，实际却未保护模型上下文。
- 下游项目（如智迹闻伴读）目前在 `CompanionHarnessRail.after_tool_call` 中同时净化 `ctx.inputs.tool_result` 与 `ctx.inputs.tool_msg.content` 来规避此问题。

> 我们将检查 `openJiuwen-ai/agent-core` 的 `develop` 分支中 `ability_manager.py` 的相关测试约定，并准备最小修复/辅助方法与单元测试 PR 并关联本 Issue。

应用层实现见 `src/auratracer_companion/rails.py`。
