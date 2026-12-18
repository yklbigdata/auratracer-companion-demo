"""Real registered openJiuwen AgentRail enforcing Companion Harness rules.

The rail subclasses ``openjiuwen.core.single_agent.rail.base.AgentRail`` and is
registered via ``await agent.register_rail(rail)``. Its lifecycle hooks
(``before_invoke``, ``after_invoke``, ``before_model_call``,
``after_model_call``, ``before_tool_call``, ``after_tool_call``) are invoked by
openJiuwen's own ReActAgent runtime, not called manually by the application.

Hard rules enforced:
- R1: Never delete or hide any report
- R2: Every claim / annotation / answer sentence must cite a valid evidence id
      and an http(s) source URL; abstain fail-closed when evidence is missing
- R3: Max 3 inline annotations per article
- R4: Never leak private ``content_text`` (or hide it in tool/model output)
"""

from __future__ import annotations

import ast
import json
from typing import Any

from openjiuwen.core.single_agent.rail.base import AgentCallbackContext, AgentRail

from .schema import (
    SOURCE_ROLE_LABELS,
    InlineAnnotation,
    VersionDiff,
)

_PRIVATE_KEYS = frozenset({
    "content_text", "raw_content_text", "original_content_text",
    "full_text", "article_body", "body_html",
})


def strip_private_content_text(value: Any) -> tuple[Any, int]:
    """Recursively remove private full-text keys; return (clean, removed_count)."""
    removed = 0
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key = str(k)
            if key.lower() in _PRIVATE_KEYS or key.lower().endswith("_content_text"):
                removed += 1
                continue
            clean_v, n = strip_private_content_text(v)
            removed += n
            out[key] = clean_v
        return out, removed
    if isinstance(value, list):
        out_list = []
        for item in value:
            clean_item, n = strip_private_content_text(item)
            removed += n
            out_list.append(clean_item)
        return out_list, removed
    if isinstance(value, tuple):
        out_list = []
        for item in value:
            clean_item, n = strip_private_content_text(item)
            removed += n
            out_list.append(clean_item)
        return tuple(out_list), removed
    if isinstance(value, str) and "content_text" in value:
        parsed: Any = None
        is_json = False
        try:
            parsed = json.loads(value)
            is_json = True
        except (TypeError, json.JSONDecodeError):
            try:
                parsed = ast.literal_eval(value)
            except (ValueError, SyntaxError):
                return value, removed
        clean_parsed, n = strip_private_content_text(parsed)
        if n:
            if is_json:
                return json.dumps(clean_parsed, ensure_ascii=False), n
            return str(clean_parsed), n
        return value, removed
    return value, removed


class CompanionHarnessRail(AgentRail):
    """Deterministic safety + grounding rail for Companion agents."""

    priority: int = 90

    def __init__(self, *, max_annotations: int = 3, role: str = "reader"):
        self.max_annotations = max(1, min(3, int(max_annotations)))
        self.role = role
        self.rail_registered_on: str = ""
        self.agent_card_id: str = ""
        self.agent_card_name: str = ""
        self.before_invoke_count = 0
        self.after_invoke_count = 0
        self.before_model_call_count = 0
        self.after_model_call_count = 0
        self.before_tool_call_count = 0
        self.after_tool_call_count = 0
        self.blocked_sentences = 0
        self.blocked_annotations = 0
        self.truncated_annotations = 0
        self.tool_calls_observed: list[str] = []
        self.hooks_observed: list[str] = []
        self.violations: list[str] = []

    # ------------------------------------------------------------------ #
    # AgentRail registration callback (invoked by openJiuwen register_rail)
    # ------------------------------------------------------------------ #
    def init(self, agent: Any) -> None:  # type: ignore[override]
        card = getattr(agent, "card", None)
        card_id = str(getattr(card, "id", "") or "")
        card_name = str(getattr(card, "name", "") or "")
        self.agent_card_id = card_id
        self.agent_card_name = card_name
        self.rail_registered_on = f"{type(agent).__name__}:{card_id or 'unknown'}"

    def _ensure_registered_marker(self, ctx: AgentCallbackContext) -> None:
        if not self.rail_registered_on:
            self.init(ctx.agent)

    def _record_violation(self, code: str) -> None:
        if len(self.violations) < 200:
            self.violations.append(code)

    # ------------------------------------------------------------------ #
    # Framework lifecycle hooks
    # ------------------------------------------------------------------ #
    async def before_invoke(self, ctx: AgentCallbackContext) -> None:
        self.before_invoke_count += 1
        self.hooks_observed.append("before_invoke")
        self._ensure_registered_marker(ctx)
        ctx.extra.setdefault(
            "harness_rules",
            [
                "R1:never_hide_articles",
                "R2:require_evidence_citation",
                "R3:max_3_annotations",
                "R4:never_leak_content_text",
            ],
        )
        ctx.extra["companion_agent_role"] = self.role

    async def after_invoke(self, ctx: AgentCallbackContext) -> None:
        self.after_invoke_count += 1
        self.hooks_observed.append("after_invoke")
        self._ensure_registered_marker(ctx)
        result = getattr(ctx.inputs, "result", None)
        if result is not None:
            clean, removed = strip_private_content_text(result)
            if removed:
                self._record_violation(f"R4:stripped_private_content_text_from_result:{removed}")
                try:
                    if isinstance(ctx.inputs, dict) or hasattr(ctx.inputs, "result"):
                        ctx.inputs.result = clean  # type: ignore[attr-defined]
                except Exception:  # noqa: BLE001
                    pass
        ctx.extra["harness_verified"] = True
        ctx.extra["harness_rules_enforced_by"] = self.rail_registered_on

    async def before_model_call(self, ctx: AgentCallbackContext) -> None:
        self.before_model_call_count += 1
        self.hooks_observed.append("before_model_call")
        self._ensure_registered_marker(ctx)

    async def after_model_call(self, ctx: AgentCallbackContext) -> None:
        self.after_model_call_count += 1
        self.hooks_observed.append("after_model_call")
        self._ensure_registered_marker(ctx)
        response = getattr(ctx.inputs, "response", None)
        content = getattr(response, "content", None)
        if isinstance(content, str) and "content_text" in content:
            self._record_violation("R4:model_response_mentioned_private_content_text")
            try:
                response.content = content.replace("content_text", "[REDACTED_PRIVATE_FIELD]")
            except Exception:  # noqa: BLE001
                pass
        tool_calls = getattr(response, "tool_calls", None)
        if isinstance(tool_calls, list):
            for tc in tool_calls:
                name = getattr(tc, "name", None)
                if name:
                    self.tool_calls_observed.append(str(name))

    async def before_tool_call(self, ctx: AgentCallbackContext) -> None:
        self.before_tool_call_count += 1
        self.hooks_observed.append("before_tool_call")
        self._ensure_registered_marker(ctx)
        tool_name = str(getattr(ctx.inputs, "tool_name", "") or "")
        if tool_name:
            ctx.extra["companion_tool_in_flight"] = tool_name

    async def after_tool_call(self, ctx: AgentCallbackContext) -> None:
        self.after_tool_call_count += 1
        self.hooks_observed.append("after_tool_call")
        self._ensure_registered_marker(ctx)
        tool_name = str(getattr(ctx.inputs, "tool_name", "") or "")
        if tool_name and (not self.tool_calls_observed or self.tool_calls_observed[-1] != tool_name):
            self.tool_calls_observed.append(tool_name)
        tool_result = getattr(ctx.inputs, "tool_result", None)
        if tool_result is not None:
            clean, removed = strip_private_content_text(tool_result)
            if removed:
                self._record_violation(
                    f"R4:stripped_private_content_text_from_tool_result:{tool_name}:{removed}"
                )
                try:
                    ctx.inputs.tool_result = clean  # type: ignore[attr-defined]
                except Exception:  # noqa: BLE001
                    pass
        tool_msg = getattr(ctx.inputs, "tool_msg", None)
        if tool_msg is not None and isinstance(getattr(tool_msg, "content", None), str):
            clean_content, removed = strip_private_content_text(tool_msg.content)
            if removed:
                self._record_violation(
                    f"R4:stripped_private_content_text_from_tool_message:{tool_name}"
                )
                try:
                    tool_msg.content = clean_content
                except Exception:  # noqa: BLE001
                    pass

    # ------------------------------------------------------------------ #
    # Deterministic rule enforcers (called by team/annotation pipeline)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _valid_ref(evidence_id: str, source_url: str, valid_report_ids: set[str]) -> bool:
        if not evidence_id or evidence_id not in valid_report_ids:
            return False
        return str(source_url or "").startswith(("http://", "https://"))

    def enforce_annotations(
        self,
        annotations: list[InlineAnnotation],
        *,
        valid_report_ids: set[str],
    ) -> tuple[list[InlineAnnotation], list[str]]:
        """Apply R2 (valid evidence ref) and R3 (max 3 annotations)."""
        violations: list[str] = []
        grounded: list[InlineAnnotation] = []
        for ann in annotations:
            if not self._valid_ref(ann.evidence_id, ann.source_url, valid_report_ids):
                self.blocked_annotations += 1
                violations.append(f"R2:stripped_uncited_annotation:{ann.text[:24]}")
                self._record_violation(violations[-1])
                continue
            grounded.append(ann)
        if len(grounded) > self.max_annotations:
            dropped = len(grounded) - self.max_annotations
            self.truncated_annotations += dropped
            violations.append(
                f"R3:truncated_annotations_{len(grounded)}_to_{self.max_annotations}"
            )
            self._record_violation(violations[-1])
            grounded = grounded[: self.max_annotations]
        return grounded, violations

    def enforce_qa(
        self,
        sentences: list[dict[str, Any]],
        *,
        valid_report_ids: set[str],
        report_roles: dict[str, str],
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """Apply R2 + primary/syndication honesty guard to Q&A sentences."""
        violations: list[str] = []
        safe: list[dict[str, Any]] = []
        for sent in sentences:
            eid = str(sent.get("evidence_id") or "")
            url = str(sent.get("source_url") or "")
            text = str(sent.get("text") or "")
            clean_text, removed = strip_private_content_text(text)
            if removed:
                self._record_violation("R4:stripped_private_content_text_from_sentence")
                text = str(clean_text)
            if not self._valid_ref(eid, url, valid_report_ids):
                self.blocked_sentences += 1
                violations.append(f"R2:blocked_uncited_qa_sentence:{text[:24]}")
                self._record_violation(violations[-1])
                continue
            role = report_roles.get(eid, "unconfirmed")
            item = dict(sent)
            item["text"] = text
            item["source_role"] = role
            item["source_role_label"] = SOURCE_ROLE_LABELS.get(role, "未证实/待核")
            if role in ("syndicated", "generated_rewrite") and "一手" in text:
                item["text"] = text.replace("一手", "聚合转述（非官方一手）")
                violations.append(f"R4:downgraded_rewrite_label:{eid}")
                self._record_violation(violations[-1])
            elif role != "primary" and ("一手材料" in text or "官方一手" in text):
                item["text"] = text.replace("一手材料", "公开报道（非一手材料）").replace(
                    "官方一手", "公开转述（非官方一手）"
                )
                violations.append(f"R4:downgraded_nonprimary_label:{eid}")
                self._record_violation(violations[-1])
            safe.append(item)
        return safe, violations

    def enforce_diff(
        self,
        diff: VersionDiff,
        *,
        valid_report_ids: set[str],
        challenged_claim_ids: dict[str, dict[str, str]] | None = None,
    ) -> tuple[VersionDiff, list[str]]:
        """Apply R2/R4 to a VersionDiff candidate and recompute status."""
        violations: list[str] = []
        challenged = challenged_claim_ids or {}
        kept_new = []
        for claim in diff.new_facts:
            if not self._valid_ref(claim.evidence_id, claim.source_url, valid_report_ids):
                self.blocked_sentences += 1
                violations.append(f"R2:stripped_uncited_claim:{claim.claim_id}")
                self._record_violation(violations[-1])
                continue
            if claim.claim_id in challenged:
                info = challenged[claim.claim_id]
                diff.excluded_already_read.append(claim.model_copy(update={
                    "exclusion_reason": "challenged",
                    "reason": info.get("reason", "verifier_or_critic_disagreement"),
                }))
                violations.append(f"R4:abstained_on_disagreement:{claim.claim_id}")
                self._record_violation(violations[-1])
                continue
            kept_new.append(claim)
        diff.new_facts = kept_new
        diff.corrections = [
            c for c in diff.corrections
            if self._valid_ref(c.evidence_id, c.source_url, valid_report_ids)
        ]
        diff.caveats = [
            c for c in diff.caveats
            if self._valid_ref(c.evidence_id, c.source_url, valid_report_ids)
        ]
        if diff.corrections:
            diff.status = "corrected_since_read"
        elif diff.new_facts:
            diff.status = "updated_since_read" if diff.last_read_at else "new_event"
        elif diff.last_read_at or diff.last_read_revision:
            diff.status = "updated_since_read" if diff.cursor_invalidated else "unchanged_since_read"
        else:
            diff.status = "new_event"
        return diff, violations

    def validate_report_preservation(
        self, all_report_ids: list[str], output_report_ids: list[str]
    ) -> bool:
        """R1: never delete or hide any report from an event output."""
        missing = [rid for rid in all_report_ids if rid not in set(output_report_ids)]
        if missing:
            self._record_violation(f"R1:hidden_or_deleted_reports:{','.join(missing[:5])}")
            return False
        return True

    def snapshot_trace(self) -> dict[str, Any]:
        return {
            "rail_class": type(self).__name__,
            "rail_registered_on": self.rail_registered_on,
            "agent_card_id": self.agent_card_id,
            "agent_card_name": self.agent_card_name,
            "before_invoke_count": self.before_invoke_count,
            "after_invoke_count": self.after_invoke_count,
            "before_model_call_count": self.before_model_call_count,
            "after_model_call_count": self.after_model_call_count,
            "before_tool_call_count": self.before_tool_call_count,
            "after_tool_call_count": self.after_tool_call_count,
            "blocked_sentences": self.blocked_sentences,
            "blocked_annotations": self.blocked_annotations,
            "truncated_annotations": self.truncated_annotations,
            "tool_calls_observed": list(self.tool_calls_observed),
            "hooks_observed": list(self.hooks_observed),
            "violations": list(self.violations),
        }
