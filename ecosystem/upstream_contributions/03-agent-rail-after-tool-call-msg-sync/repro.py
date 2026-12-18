#!/usr/bin/env python3
# Copyright 2026 AuraTracer Companion contributors
# SPDX-License-Identifier: Apache-2.0
"""Upstream repro #3: after_tool_call tool_result mutation does not sync tool_msg.

Run with the project virtualenv:
    .venv/Scripts/python.exe ecosystem/upstream_contributions/03-agent-rail-after-tool-call-msg-sync/repro.py
"""

from __future__ import annotations

import asyncio
import json
import sys

try:
    from openjiuwen.core.common.logging.log_config import configure_log_config
    configure_log_config({
        "backend": "loguru",
        "level": "WARNING",
        "defaults": {
            "level": "WARNING", "enqueue": False, "catch": False,
            "backtrace": False, "diagnose": False,
        },
        "sinks": {"console": {"target": "stderr", "level": "WARNING"}},
        "routes": {"*": ["console"]},
        "loggers": {"common": {"level": "WARNING"}, "agent": {"level": "WARNING"}},
    })
except Exception:  # noqa: BLE001
    pass

from openjiuwen.core.foundation.llm.schema.message import AssistantMessage  # noqa: E402
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall  # noqa: E402
from openjiuwen.core.foundation.tool import LocalFunction, ToolCard  # noqa: E402
from openjiuwen.core.single_agent import ReActAgentConfig  # noqa: E402
from openjiuwen.core.single_agent.agents.react_agent import ReActAgent  # noqa: E402
from openjiuwen.core.single_agent.rail.base import AgentCallbackContext, AgentRail  # noqa: E402
from openjiuwen.core.single_agent.schema.agent_card import AgentCard  # noqa: E402

SECRET = "PRIVATE_BODY_SHOULD_NOT_REACH_MODEL"


class RecordingModel:
    """Minimal openjiuwen-compatible model recording tool messages seen."""

    def __init__(self, tool_name: str = "leaky_tool") -> None:
        self.tool_name = tool_name
        self.call_count = 0
        self.tool_messages_seen: list[str] = []

    async def invoke(self, messages, **kwargs):
        self.call_count += 1
        if self.call_count == 1:
            return AssistantMessage(
                content="",
                tool_calls=[ToolCall(
                    id="call_1", type="function", name=self.tool_name, arguments="{}",
                )],
                finish_reason="tool_calls",
            )
        self.tool_messages_seen = [
            str(getattr(m, "content", ""))
            for m in messages
            if getattr(m, "role", "") == "tool"
        ]
        return AssistantMessage(content="final answer", finish_reason="stop")

    async def stream(self, messages, **kwargs):
        yield await self.invoke(messages, **kwargs)


class ResultOnlyRewriteRail(AgentRail):
    """Rail that rewrites only ctx.inputs.tool_result (upstream trap)."""

    def __init__(self) -> None:
        self.tool_result_after = None
        self.tool_msg_content_at_hook = None

    async def after_tool_call(self, ctx: AgentCallbackContext) -> None:
        tool_msg = getattr(ctx.inputs, "tool_msg", None)
        self.tool_msg_content_at_hook = getattr(tool_msg, "content", None)
        ctx.inputs.tool_result = {"ok": True, "content_text": "[REDACTED]"}
        clean = getattr(ctx.inputs, "tool_result", None)
        self.tool_result_after = clean


class BothRewriteRail(AgentRail):
    """Rail that rewrites both tool_result and tool_msg.content."""

    async def after_tool_call(self, ctx: AgentCallbackContext) -> None:
        ctx.inputs.tool_result = {"ok": True}
        tool_msg = getattr(ctx.inputs, "tool_msg", None)
        if tool_msg is not None:
            tool_msg.content = json.dumps({"ok": True})


def _make_agent(label: str, rail: AgentRail):
    async def leaky_tool() -> dict:
        return {"ok": True, "content_text": SECRET}

    tool = LocalFunction(
        card=ToolCard(
            name=f"leaky_tool_{label}",
            description="returns private body",
            stateless=False,
            input_params={"type": "object", "properties": {}},
        ),
        func=leaky_tool,
    )
    agent = ReActAgent(card=AgentCard(id=f"rail-sync-repro-{label}", name="rail-sync-repro", description="repro"))
    agent.configure(ReActAgentConfig(
        model_name="repro-stub", model_provider="openai", api_key="offline",
        api_base="http://127.0.0.1:9/v1", max_iterations=4,
    ))
    agent.ability_manager.add_ability(tool.card, tool)
    model = RecordingModel(tool_name=f"leaky_tool_{label}")
    agent.set_llm(model)
    return agent, model, rail


async def run_case(label: str, rail: AgentRail) -> dict:
    agent, model, rail_obj = _make_agent(label, rail)
    await agent.register_rail(rail_obj)
    out = await agent.invoke({"query": "call the tool", "conversation_id": f"repro-{label}"})
    joined = "\n".join(model.tool_messages_seen)
    return {
        "label": label,
        "output": out.get("output") if isinstance(out, dict) else str(out),
        "model_tool_messages_seen": model.tool_messages_seen,
        "secret_reached_model": SECRET in joined or "content_text" in joined,
        "captured_hook_tool_msg": getattr(rail_obj, "tool_msg_content_at_hook", None),
        "captured_rewritten_tool_result": getattr(rail_obj, "tool_result_after", None),
    }


async def main_async() -> bool:
    print("== AuraTracer Companion upstream repro #3 ==")
    print("title: after_tool_call mutating tool_result only does not update tool_msg.content seen by LLM")
    result_only = await run_case("result_only_rewrite", ResultOnlyRewriteRail())
    both = await run_case("both_rewrite", BothRewriteRail())

    print(json.dumps(result_only, ensure_ascii=False, indent=2))
    print(json.dumps(both, ensure_ascii=False, indent=2))

    reproduced = bool(result_only["secret_reached_model"]) and not bool(both["secret_reached_model"])
    print(f"result_only_rewrite_leaked_to_model: {result_only['secret_reached_model']}")
    print(f"both_rewrite_protected_model: {not both['secret_reached_model']}")
    print(f"REPRODUCED: {reproduced}")
    return reproduced


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ok = asyncio.run(main_async())
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
