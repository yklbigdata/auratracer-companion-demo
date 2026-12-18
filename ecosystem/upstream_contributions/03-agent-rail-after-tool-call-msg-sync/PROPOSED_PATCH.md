# Proposed patch — synchronize `tool_msg.content` with rewritten `tool_result`

**Status:** 待提交 / 仓库内附完整源码与验证脚本

## Root cause

In `openjiuwen/core/single_agent/ability_manager.py`:

1. `_execute_single_tool_call` returns `(result, ToolMessage(content=str(result), ...))`.
2. `_railed_execute_single_tool_call` stores those into
   `ctx.inputs.tool_result` and `ctx.inputs.tool_msg` before the
   `AFTER_TOOL_CALL` hook chain runs.
3. After hooks, `resolve_tool_message(inputs, None)` returns `inputs.tool_msg`
   whenever it is not `None`, and the final result tuple uses
   `tool_ctx.inputs.tool_msg` if present.

Therefore a rail that mutates only `ctx.inputs.tool_result` leaves
`inputs.tool_msg` (and thus the model-visible message) unchanged.

## Minimal patch (runtime sync after AFTER_TOOL_CALL hooks)

Detect whether the rail chain replaced `inputs.tool_result` with a different
object/value than the original tool result while `inputs.tool_msg` was not
replaced, then re-render the tool message:

```diff
--- a/openjiuwen/core/single_agent/ability_manager.py
+++ b/openjiuwen/core/single_agent/ability_manager.py
@@
     async def _railed_execute_single_tool_call(
             self,
             ctx: AgentCallbackContext,
             tool_call: ToolCall,
             session: Session,
             tag=None,
             tracker: Optional[_ToolResultTracker] = None,
     ) -> Tuple[Any, ToolMessage]:
@@
-        if isinstance(ctx.inputs, ToolCallInputs):
-            ctx.inputs.tool_call = tool_call
-            ctx.inputs.tool_name = tool_call.name
-            ctx.inputs.tool_args = tool_call.arguments
-            ctx.inputs.tool_result = result
-            ctx.inputs.tool_msg = tool_msg
+        if isinstance(ctx.inputs, ToolCallInputs):
+            ctx.inputs.tool_call = tool_call
+            ctx.inputs.tool_name = tool_call.name
+            ctx.inputs.tool_args = tool_call.arguments
+            ctx.inputs.tool_result = result
+            ctx.inputs.tool_msg = tool_msg
+            ctx.extra["_orig_tool_result"] = result
+            ctx.extra["_orig_tool_msg"] = tool_msg
@@
     def resolve_tool_message(
             inputs: ToolCallInputs,
             exception: BaseException | None,
     ) -> ToolMessage | None:
@@
         if inputs.tool_msg is not None:
+            # If an AFTER_TOOL_CALL rail rewrote tool_result but left the
+            # original tool_msg in place, re-render the model-facing content
+            # so both views stay consistent.
+            orig_msg = getattr(inputs, "_orig_tool_msg", None)
+            orig_result = getattr(inputs, "_orig_tool_result", None)
+            if (
+                orig_msg is not None
+                and inputs.tool_msg is orig_msg
+                and inputs.tool_result is not orig_result
+            ):
+                rendered = resolve_tool_result_text(
+                    ToolCallInputs(
+                        tool_call=inputs.tool_call,
+                        tool_name=inputs.tool_name,
+                        tool_args=inputs.tool_args,
+                        tool_result=inputs.tool_result,
+                        tool_msg=ToolMessage(
+                            content=str(inputs.tool_result),
+                            tool_call_id=getattr(orig_msg, "tool_call_id", ""),
+                        ),
+                    ),
+                    exception,
+                )
+                if rendered is not None:
+                    orig_msg.content = rendered
             return inputs.tool_msg
         if isinstance(exception, AbilityExecutionError):
             return exception.tool_message
         return None
```

(An equivalent simpler implementation can compare `str(inputs.tool_result)`
against `inputs.tool_msg.content` when `tool_msg` has not been replaced and
rewrite content on mismatch. Keep a flag/attribute so rails that intentionally
touch only `tool_result` for structured logging are not double-rendered.)

## Alternative patch (API + documentation)

If automatic re-rendering is undesirable (e.g. a tool returns a structured
object that intentionally renders differently), add an explicit helper:

```python
class ToolCallInputs:
    def rewrite_tool_result(self, value: Any, *, render: Callable[[Any], str] = str) -> None:
        self.tool_result = value
        if self.tool_msg is not None:
            self.tool_msg.content = render(value)
```

and update the `AgentRail.after_tool_call` documentation to state that
`tool_msg.content` is the model-facing payload.

## Regression test

```python
async def test_after_tool_call_tool_result_rewrite_reaches_model(tmp_path):
    # Same setup as repro.py: tool returns {"content_text": SECRET}
    # rail mutates only ctx.inputs.tool_result
    out = await agent.invoke({"query": "call", "conversation_id": "t"})
    seen = captured_tool_messages_seen_by_model
    assert "SECRET" not in seen
    assert "content_text" not in seen
```

## Verification in this repository

- `repro.py` shows `ResultOnlyRewriteRail` leaks the original tool payload to
  the model while `BothRewriteRail` protects it; observed output saved in
  `VERIFIED_OUTPUT.txt`.
- Downstream workaround: `src/auratracer_companion/rails.py`
  (`CompanionHarnessRail.after_tool_call`) sanitizes both
  `ctx.inputs.tool_result` and `ctx.inputs.tool_msg.content`, covered by
  `tests/test_rails_and_team.py::test_rail_r4_strips_private_content_text_from_tool_result_seen_by_model`.
