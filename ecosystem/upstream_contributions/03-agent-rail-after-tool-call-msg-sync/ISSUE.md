# Upstream Issue: mutating `ctx.inputs.tool_result` in `AgentRail.after_tool_call` does not update `ctx.inputs.tool_msg.content` seen by the model

**Status:** 已提交 https://github.com/openJiuwen-ai/agent-core/issues/4368 / 仓库内附完整复现脚本与验证输出
**Target upstream:** `github.com/openJiuwen-ai/agent-core` (openJiuwen core)
**Observed version:** `openjiuwen==0.1.20.post1`, Python 3.12

## Summary

Inside `AgentRail.after_tool_call`, the hook receives `ctx.inputs`
(`ToolCallInputs`) with both `tool_result` (structured result) and `tool_msg`
(`ToolMessage` sent to the model). `AbilityManager._execute_single_tool_call`
constructs `ToolMessage(content=str(result), ...)` before `after_tool_call`
rails run. Later, `resolve_tool_message` / the assembled `(tool_result, tool_msg)`
path prefers `inputs.tool_msg` whenever it is not `None`.

Consequently, a rail that sanitizes or rewrites `ctx.inputs.tool_result` in
`after_tool_call` **without also rewriting `ctx.inputs.tool_msg.content`** does
not change what the LLM sees: the stale `ToolMessage` content still carries the
original tool output (including any private data). This is surprising because
`tool_result` and `tool_msg` appear to be two views of the same call and
`ToolCallInputs` docs say AFTER_TOOL_CALL rails can rewrite
`tool_result/tool_msg`.

## Environment

- `openjiuwen==0.1.20.post1`
- Python 3.12

## Steps to reproduce

Run the standalone script:

```bash
python ecosystem/upstream_contributions/03-agent-rail-after-tool-call-msg-sync/repro.py
```

The script registers a real `ReActAgent` + `LocalFunction` tool whose result
contains a private field, plugs in a scripted model that records every tool
message it receives on the next turn, and installs two custom `AgentRail`
subclasses:

- `ResultOnlyRewriteRail`: rewrites `ctx.inputs.tool_result` only;
- `BothRewriteRail`: rewrites `ctx.inputs.tool_result` and
  `ctx.inputs.tool_msg.content`.

## Actual result

- With `ResultOnlyRewriteRail`, the second model call still receives a tool
  message containing the original private payload (`PRIVATE_BODY_SHOULD_NOT_REACH_MODEL`
  / `content_text`), even though `ctx.inputs.tool_result` was rewritten during
  `after_tool_call`.
- With `BothRewriteRail`, the model receives the sanitized content as intended.

## Expected result

Option A (recommended): after `after_tool_call` rails run, if a rail changed
`ctx.inputs.tool_result` but did not explicitly replace `tool_msg`, the runtime
should re-render `tool_msg.content` from the `ToolOutput` / rewritten
`tool_result` using the same `str(result)` default it used before hooks (or
expose both views consistently).

Option B: document explicitly that `after_tool_call` rails must mutate
`ctx.inputs.tool_msg.content` and/or that mutating `tool_result` alone is not
propagated to model context, and provide a helper on `ToolCallInputs`
(e.g. `set_tool_result(value, render=str)`).

## Impact

- Safety / privacy rails that redact tool outputs via `ctx.inputs.tool_result`
  appear to work on structured traces but silently fail to protect the model
  context.
- Downstream workaround: AuraTracer Companion's `CompanionHarnessRail.after_tool_call`
  explicitly sanitizes both `ctx.inputs.tool_result` and
  `ctx.inputs.tool_msg.content` (`src/auratracer_companion/rails.py`).
