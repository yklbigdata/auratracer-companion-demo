"""OpenAI-compatible LLM configuration + offline test models.

Live routes (automatic selection):
- MAAS_API_KEY: antdigital/ling-3.2-air at https://maas-api.antdigital.com/v1
- SUBQ_API_KEY: legacy fallback subq/subq-savant-1.4 at https://api.subq.ai/v1
- isolated usage ledger: ``data/runtime/demo-usage.jsonl``

Offline tests use real openJiuwen ``AssistantMessage`` / ``ToolCall`` objects
from deterministic test models. Execution mode is always tagged explicitly
(``openjiuwen_live_llm`` vs ``openjiuwen_test_model``) and test output is never
silently passed off as a live LLM.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from openjiuwen.core.foundation.llm import Model
from openjiuwen.core.foundation.llm.schema.config import (
    ModelClientConfig,
    ModelRequestConfig,
    ReasoningConfig,
)
from openjiuwen.core.foundation.llm.schema.message import AssistantMessage
from openjiuwen.core.foundation.llm.schema.tool_call import ToolCall

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ENV_DATA_DIR = os.environ.get("COMPANION_DATA_DIR", "").strip()
DEFAULT_USAGE_LEDGER = (
    Path(_ENV_DATA_DIR) / "demo-usage.jsonl"
    if _ENV_DATA_DIR
    else _REPO_ROOT / "data" / "runtime" / "demo-usage.jsonl"
)

SUBQ_MODEL = "subq-savant-1.4"
SUBQ_BASE_URL = "https://api.subq.ai/v1"
SUBQ_REASONING_EFFORT = "low"
SUBQ_TEMPERATURE = 1
SUBQ_MAX_TOKENS = 16384

ANTDIGITAL_PROVIDER = "antdigital"
ANTDIGITAL_MODEL = "ling-3.2-air"
ANTDIGITAL_BASE_URL = "https://maas-api.antdigital.com/v1"
ANTDIGITAL_TEMPERATURE = 0.2
ANTDIGITAL_MAX_TOKENS = 4096


class LLMNotConfiguredError(RuntimeError):
    """Raised when a live LLM is requested without the selected provider's key."""


@dataclass
class LLMConfig:
    provider: str = "subq"
    model_name: str = SUBQ_MODEL
    base_url: str = SUBQ_BASE_URL
    api_key: str = ""
    reasoning_effort: str = SUBQ_REASONING_EFFORT
    temperature: float = float(SUBQ_TEMPERATURE)
    max_tokens: int = SUBQ_MAX_TOKENS
    usage_ledger_path: str = str(DEFAULT_USAGE_LEDGER)
    timeout: float = 120.0

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def public_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model_name,
            "base_url": self.base_url,
            "configured": self.configured,
            "reasoning_effort": self.reasoning_effort,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "usage_ledger_path": self.usage_ledger_path,
        }


def load_llm_config(
    *,
    env: dict[str, str] | None = None,
    usage_ledger_path: str | Path | None = None,
) -> LLMConfig:
    source = env if env is not None else os.environ
    data_dir = str(source.get("COMPANION_DATA_DIR") or "").strip()
    fallback_ledger = (
        Path(data_dir) / "demo-usage.jsonl" if data_dir else DEFAULT_USAGE_LEDGER
    )
    ledger = str(usage_ledger_path or source.get("COMPANION_USAGE_LEDGER") or fallback_ledger)

    explicit_provider = str(source.get("COMPANION_LLM_PROVIDER") or "").strip().lower()
    maas_key = str(source.get("MAAS_API_KEY") or "").strip()
    subq_key = str(source.get("SUBQ_API_KEY") or "").strip()

    if explicit_provider == ANTDIGITAL_PROVIDER or (maas_key and explicit_provider != "subq"):
        base_url = str(source.get("COMPANION_LLM_BASE_URL") or ANTDIGITAL_BASE_URL).strip()
        model_name = str(source.get("COMPANION_LLM_MODEL") or ANTDIGITAL_MODEL).strip()
        return LLMConfig(
            provider=ANTDIGITAL_PROVIDER,
            api_key=maas_key,
            base_url=base_url,
            model_name=model_name,
            reasoning_effort="none",
            temperature=ANTDIGITAL_TEMPERATURE,
            max_tokens=ANTDIGITAL_MAX_TOKENS,
            usage_ledger_path=ledger,
        )

    base_url = str(source.get("SUBQ_BASE_URL") or SUBQ_BASE_URL).strip()
    model_name = str(source.get("SUBQ_MODEL") or SUBQ_MODEL).strip()
    return LLMConfig(
        api_key=subq_key,
        base_url=base_url,
        model_name=model_name,
        usage_ledger_path=ledger,
    )


def _build_request_config(config: LLMConfig) -> ModelRequestConfig:
    reasoning = (
        ReasoningConfig(mode="disabled")
        if config.provider == ANTDIGITAL_PROVIDER
        else ReasoningConfig(mode="enabled", effort=config.reasoning_effort)
    )
    return ModelRequestConfig(
        model_name=config.model_name,
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        reasoning=reasoning,
    )


def _build_client_config(config: LLMConfig) -> ModelClientConfig:
    return ModelClientConfig(
        client_id=f"auratracer-companion-{config.provider}",
        client_provider="openai",
        api_key=config.api_key,
        api_base=config.base_url,
        timeout=config.timeout,
    )


def _usage_dict(usage: Any) -> dict[str, Any]:
    if usage is None:
        return {}
    if hasattr(usage, "model_dump"):
        try:
            return usage.model_dump()
        except Exception:  # noqa: BLE001
            pass
    out: dict[str, Any] = {}
    for key in ("prompt_tokens", "completion_tokens", "total_tokens", "text_tokens", "cached_tokens"):
        val = getattr(usage, key, None)
        if val is not None:
            out[key] = val
    return out


class UsageLedgerModel(Model):
    """Real openJiuwen ``Model`` bound to the configured provider with isolated usage ledger."""

    def __init__(self, config: LLMConfig):
        self.companion_config = config
        super().__init__(
            model_client_config=_build_client_config(config),
            model_config=_build_request_config(config),
        )
        self.execution_mode = "openjiuwen_live_llm"

    def _append_ledger(self, record: dict[str, Any]) -> None:
        path = Path(self.companion_config.usage_ledger_path)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass

    async def invoke(self, messages: Any, **kwargs: Any) -> AssistantMessage:  # type: ignore[override]
        started = time.perf_counter()
        result = await super().invoke(messages, **kwargs)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        self._append_ledger({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "execution_mode": "openjiuwen_live_llm",
            "provider": self.companion_config.provider,
            "model": self.companion_config.model_name,
            "base_url": self.companion_config.base_url,
            "reasoning_effort": self.companion_config.reasoning_effort,
            "temperature": self.companion_config.temperature,
            "max_tokens": self.companion_config.max_tokens,
            "usage": _usage_dict(getattr(result, "usage_metadata", None)),
            "tool_call_count": len(getattr(result, "tool_calls", None) or []),
            "latency_ms": elapsed_ms,
        })
        return result

    async def stream(self, messages: Any, **kwargs: Any):  # type: ignore[override]
        started = time.perf_counter()
        last_usage: Any = None
        async for chunk in super().stream(messages, **kwargs):
            last_usage = getattr(chunk, "usage_metadata", None) or last_usage
            yield chunk
        self._append_ledger({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "execution_mode": "openjiuwen_live_llm",
            "provider": self.companion_config.provider,
            "model": self.companion_config.model_name,
            "base_url": self.companion_config.base_url,
            "reasoning_effort": self.companion_config.reasoning_effort,
            "temperature": self.companion_config.temperature,
            "max_tokens": self.companion_config.max_tokens,
            "usage": _usage_dict(last_usage),
            "streamed": True,
            "latency_ms": round((time.perf_counter() - started) * 1000.0, 2),
        })


def build_subq_model(
    config: LLMConfig | None = None,
    *,
    usage_ledger_path: str | Path | None = None,
) -> UsageLedgerModel:
    """Build the selected live model, requiring its provider key."""
    config = config or load_llm_config(usage_ledger_path=usage_ledger_path)
    if not config.api_key:
        raise LLMNotConfiguredError(
            "Set MAAS_API_KEY or legacy SUBQ_API_KEY to enable openjiuwen_live_llm Q&A"
        )
    if usage_ledger_path is not None:
        config.usage_ledger_path = str(usage_ledger_path)
    return UsageLedgerModel(config)


# ---------------------------------------------------------------------- #
# Deterministic offline test models (real openJiuwen message classes)
# ---------------------------------------------------------------------- #
def _model_attr_configs(model_name: str = "companion-test-model"):
    request_config = ModelRequestConfig(
        model_name=model_name,
        temperature=SUBQ_TEMPERATURE,
        max_tokens=SUBQ_MAX_TOKENS,
    )
    client_config = ModelClientConfig(
        client_id="companion-test-model",
        client_provider="openai",
        api_key="offline-test-model-no-network",
        api_base="http://offline.test/v1",
    )
    return request_config, client_config


class ScriptedChatModel:
    """Deterministic openJiuwen-compatible model returning scripted responses."""

    execution_mode = "openjiuwen_test_model"

    def __init__(
        self,
        responses: list[AssistantMessage | Callable[[list[Any], Any], AssistantMessage]] | None = None,
        *,
        model_name: str = "companion-scripted-test-model",
    ) -> None:
        self.model_config, self.model_client_config = _model_attr_configs(model_name)
        self._responses = list(responses or [])
        self.calls: list[dict[str, Any]] = []

    async def invoke(self, messages: Any, **kwargs: Any) -> AssistantMessage:
        self.calls.append({"messages": messages, "tools": kwargs.get("tools")})
        if not self._responses:
            return AssistantMessage(content="", finish_reason="stop")
        item = self._responses.pop(0)
        if callable(item):
            return item(messages, kwargs)
        return item

    async def stream(self, messages: Any, **kwargs: Any):
        yield await self.invoke(messages, **kwargs)


def _tool_call(call_id: str, name: str, arguments: dict[str, Any]) -> ToolCall:
    return ToolCall(
        id=call_id,
        type="function",
        name=name,
        arguments=json.dumps(arguments, ensure_ascii=False),
    )


def _parse_tool_content(content: Any) -> dict[str, Any]:
    if isinstance(content, dict):
        return content
    text = str(content or "")
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except (json.JSONDecodeError, TypeError):
        pass
    try:
        parsed = ast.literal_eval(text[:200_000])
        if isinstance(parsed, dict):
            return parsed
    except (ValueError, SyntaxError):
        pass
    return {"raw": text[:2000]}


def _extract_marker(text: str, marker: str) -> str | None:
    block = re.search(
        r"\[\[" + re.escape(marker) + r"\]\](.*?)\[\[/" + re.escape(marker) + r"\]\]",
        text,
        re.S,
    )
    if block:
        return block.group(1).strip()
    pattern = re.compile(r"\[" + re.escape(marker) + r":(.*?)\]", re.S)
    match = pattern.search(text)
    return match.group(1).strip() if match else None


class ScriptedCompanionModel:
    """Deterministic offline model driving real openJiuwen tool-calling agents.

    It simulates: Reader tool calls (all 4 tools), Verifier evidence lookup,
    Critic source-role/old-fact checks. No network calls; never reported as a
    live LLM (``execution_mode = openjiuwen_test_model``).
    """

    execution_mode = "openjiuwen_test_model"

    def __init__(
        self,
        *,
        reader_answer_sentences: list[str] | None = None,
        reader_tool_calls: bool = True,
        verifier_tool_calls: bool = True,
        critic_tool_calls: bool = True,
        verifier_reject_indices: dict[int, str] | None = None,
        critic_reject_indices: dict[int, str] | None = None,
        model_name: str = "companion-test-model",
        handler: Callable[[list[Any], Any, "ScriptedCompanionModel"], AssistantMessage] | None = None,
    ) -> None:
        self.model_config, self.model_client_config = _model_attr_configs(model_name)
        self.reader_answer_sentences = reader_answer_sentences
        self.reader_tool_calls = reader_tool_calls
        self.verifier_tool_calls = verifier_tool_calls
        self.critic_tool_calls = critic_tool_calls
        self.verifier_reject_indices = verifier_reject_indices or {}
        self.critic_reject_indices = critic_reject_indices or {}
        self.handler = handler
        self.calls: list[dict[str, Any]] = []
        self._counter = 0

    # ---- message helpers -------------------------------------------------
    @staticmethod
    def _system_text(messages: list[Any]) -> str:
        for msg in messages:
            if getattr(msg, "role", "") == "system":
                content = getattr(msg, "content", "")
                return content if isinstance(content, str) else str(content)
        return ""

    @staticmethod
    def _user_text(messages: list[Any]) -> str:
        parts: list[str] = []
        for msg in messages:
            if getattr(msg, "role", "") == "user":
                content = getattr(msg, "content", "")
                parts.append(content if isinstance(content, str) else str(content))
        return "\n".join(parts)

    @staticmethod
    def _tool_results(messages: list[Any]) -> dict[str, dict[str, Any]]:
        id_to_name: dict[str, str] = {}
        results: dict[str, dict[str, Any]] = {}
        for msg in messages:
            role = getattr(msg, "role", "")
            if role == "assistant":
                for tc in getattr(msg, "tool_calls", None) or []:
                    cid = str(getattr(tc, "id", "") or "")
                    name = str(getattr(tc, "name", "") or "")
                    if cid and name:
                        id_to_name[cid] = name
            elif role == "tool":
                cid = str(getattr(msg, "tool_call_id", "") or getattr(msg, "id", "") or "")
                name = id_to_name.get(cid, "")
                if not name:
                    content_text = str(getattr(msg, "content", ""))
                    for candidate in ("event_search", "event_version_diff", "evidence_lookup", "source_stats"):
                        if candidate in content_text:
                            name = candidate
                            break
                if name:
                    results[name] = _parse_tool_content(getattr(msg, "content", ""))
        return results

    @staticmethod
    def _available_tools(tools: Any) -> list[str]:
        names: list[str] = []
        for tool in tools or []:
            if isinstance(tool, dict):
                name = tool.get("name") or (tool.get("function") or {}).get("name")
            else:
                name = getattr(tool, "name", None)
            if name:
                names.append(str(name))
        return names

    @staticmethod
    def _role(system_text: str) -> str:
        for role in ("reader", "verifier", "critic"):
            if f"[COMPANION_ROLE:{role}]" in system_text:
                return role
        lower = system_text.lower()
        if "核验员" in system_text or "verifier" in lower:
            return "verifier"
        if "挑刺员" in system_text or "critic" in lower:
            return "critic"
        return "reader"

    # ---- invocation ------------------------------------------------------
    async def invoke(self, messages: Any, **kwargs: Any) -> AssistantMessage:
        self.calls.append({"messages": messages, "tools": kwargs.get("tools")})
        if self.handler is not None:
            result = self.handler(messages, kwargs, self)
            if hasattr(result, "__await__"):
                return await result  # type: ignore[misc]
            return result  # type: ignore[return-value]

        system_text = self._system_text(messages)
        role = self._role(system_text)
        if role == "reader":
            return self._reader(messages, kwargs)
        if role == "verifier":
            return self._verifier(messages, kwargs)
        return self._critic(messages, kwargs)

    async def stream(self, messages: Any, **kwargs: Any):
        yield await self.invoke(messages, **kwargs)

    def _next_id(self, prefix: str) -> str:
        self._counter += 1
        return f"call_{prefix}_{self._counter}"

    def _target_event_id(self, prompt: str) -> str:
        marker = _extract_marker(prompt, "TARGET_EVENT_ID")
        if marker:
            return marker
        m = re.search(r"(ce-[a-z0-9]+|\b[0-9a-f]{12}\b)", prompt)
        return m.group(1) if m else "ce-b529285c262b"

    def _user_id(self, prompt: str) -> str:
        marker = _extract_marker(prompt, "USER_ID")
        if marker:
            return marker
        m = re.search(r"user_id=([A-Za-z0-9_.-]+)", prompt)
        return m.group(1) if m else "demo-reader"

    def _reader(self, messages: list[Any], kwargs: Any) -> AssistantMessage:
        prompt = self._user_text(messages)
        event_id = self._target_event_id(prompt)
        user_id = self._user_id(prompt)
        available = self._available_tools(kwargs.get("tools"))
        tool_results = self._tool_results(messages)
        if self.reader_tool_calls and available and not tool_results:
            question = prompt
            marker_q = _extract_marker(prompt, "QUESTION")
            if marker_q:
                question = marker_q
            calls: list[ToolCall] = []
            call_specs = [
                ("event_search", {"query": question[:80] or "GPT", "limit": 5}),
                ("event_version_diff", {"user_id": user_id, "event_id": event_id}),
                ("evidence_lookup", {"event_id": event_id, "query": ""}),
                ("source_stats", {"event_id": event_id}),
            ]
            for name, args in call_specs:
                if name in available:
                    calls.append(_tool_call(self._next_id(name), name, args))
            if calls:
                return AssistantMessage(
                    content="",
                    tool_calls=calls,
                    finish_reason="tool_calls",
                )

        if self.reader_answer_sentences is not None:
            answer = "\n".join(self.reader_answer_sentences)
            return AssistantMessage(content=answer, finish_reason="stop")

        diff = tool_results.get("event_version_diff", {})
        evidence = tool_results.get("evidence_lookup", {})
        sentences: list[str] = []
        new_facts = diff.get("new_facts") if isinstance(diff, dict) else None
        if isinstance(new_facts, list):
            for fact in new_facts[:2]:
                if not isinstance(fact, dict):
                    continue
                eid = str(fact.get("evidence_id") or "")
                url = str(fact.get("source_url") or "")
                text = str(fact.get("text") or "").strip()
                if text and eid and url:
                    sentences.append(f"{text} [evidence: {eid}|{url}]")
        if not sentences and isinstance(evidence, dict):
            read_ids = set(diff.get("read_report_ids") or []) if isinstance(diff, dict) else set()
            for claim in (evidence.get("claims") or []):
                if not isinstance(claim, dict):
                    continue
                eid = str(claim.get("evidence_id") or "")
                if eid in read_ids:
                    continue
                url = str(claim.get("source_url") or "")
                text = str(claim.get("text") or "").strip()
                if text and eid and url:
                    sentences.append(f"{text} [evidence: {eid}|{url}]")
                    if len(sentences) >= 2:
                        break
        if not sentences:
            sentences.append("基于当前可核验证据，暂无可引用的新增事实。")
        return AssistantMessage(content="\n".join(sentences), finish_reason="stop")

    def _verifier(self, messages: list[Any], kwargs: Any) -> AssistantMessage:
        prompt = self._user_text(messages)
        event_id = self._target_event_id(prompt)
        available = self._available_tools(kwargs.get("tools"))
        tool_results = self._tool_results(messages)
        if self.verifier_tool_calls and "evidence_lookup" in available and "evidence_lookup" not in tool_results:
            return AssistantMessage(
                content="",
                tool_calls=[
                    _tool_call(
                        self._next_id("verifier"),
                        "evidence_lookup",
                        {"event_id": event_id, "query": ""},
                    )
                ],
                finish_reason="tool_calls",
            )
        candidates_raw = _extract_marker(prompt, "CANDIDATES_JSON") or "[]"
        valid_ids_raw = _extract_marker(prompt, "VALID_EVIDENCE_IDS_JSON") or "[]"
        try:
            candidates = json.loads(candidates_raw)
            valid_ids = set(json.loads(valid_ids_raw))
        except (json.JSONDecodeError, TypeError):
            candidates, valid_ids = [], set()
        verdicts: list[dict[str, Any]] = []
        for idx, cand in enumerate(candidates if isinstance(candidates, list) else []):
            if idx in self.verifier_reject_indices:
                verdicts.append({
                    "index": idx,
                    "verdict": "reject",
                    "reason": self.verifier_reject_indices[idx],
                    "rule": "verifier_support_check",
                })
                continue
            eid = str(cand.get("evidence_id") or "")
            url = str(cand.get("source_url") or "")
            text = str(cand.get("text") or "").strip()
            if not eid or eid not in valid_ids or not url.startswith(("http://", "https://")):
                verdicts.append({
                    "index": idx,
                    "verdict": "reject",
                    "reason": "missing_or_invalid_evidence_citation",
                    "rule": "citation_required",
                })
            elif not text:
                verdicts.append({
                    "index": idx,
                    "verdict": "reject",
                    "reason": "empty_sentence",
                    "rule": "citation_required",
                })
            else:
                verdicts.append({
                    "index": idx,
                    "verdict": "accept",
                    "reason": "evidence_id_and_url_verified",
                    "rule": "citation_required",
                })
        return AssistantMessage(
            content=json.dumps({"role": "verifier", "verdicts": verdicts}, ensure_ascii=False),
            finish_reason="stop",
        )

    @staticmethod
    def _covers_old_fact(text: str, excluded_texts: list[str]) -> bool:
        if not excluded_texts:
            return False
        low = text.lower()
        nums = set(re.findall(r"\d+(?:[.,]\d+)?%?", low))
        toks = set(re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]{2,}", low))
        for prior in excluded_texts:
            p_low = prior.lower()
            p_nums = {n.replace(",", "") for n in re.findall(r"\d+(?:[.,]\d+)?%?", p_low)}
            nums_norm = {n.replace(",", "") for n in nums}
            if nums_norm and p_nums and nums_norm.issubset(p_nums) and len(nums_norm & p_nums) >= min(2, len(nums_norm)):
                return True
            p_toks = set(re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]{2,}", p_low))
            inter = toks & p_toks
            if p_toks and len(inter) / max(1, len(p_toks)) >= 0.55:
                return True
        return False

    def _critic(self, messages: list[Any], kwargs: Any) -> AssistantMessage:
        prompt = self._user_text(messages)
        event_id = self._target_event_id(prompt)
        available = self._available_tools(kwargs.get("tools"))
        tool_results = self._tool_results(messages)
        if self.critic_tool_calls and "source_stats" in available and "source_stats" not in tool_results:
            return AssistantMessage(
                content="",
                tool_calls=[
                    _tool_call(self._next_id("critic"), "source_stats", {"event_id": event_id})
                ],
                finish_reason="tool_calls",
            )
        try:
            candidates = json.loads(_extract_marker(prompt, "CANDIDATES_JSON") or "[]")
        except json.JSONDecodeError:
            candidates = []
        try:
            excluded = json.loads(_extract_marker(prompt, "EXCLUDED_ALREADY_READ_JSON") or "[]")
        except json.JSONDecodeError:
            excluded = []
        try:
            roles = json.loads(_extract_marker(prompt, "REPORT_ROLES_JSON") or "{}")
        except json.JSONDecodeError:
            roles = {}
        excluded_texts = [
            str(item.get("text") or "") for item in (excluded if isinstance(excluded, list) else [])
            if isinstance(item, dict)
        ]
        newness_cue = re.compile(
            r"最新进展|新增|首次|突破|新突破|最新|刚发布|刚刚|new progress|latest|breakthrough",
            re.I,
        )
        verdicts: list[dict[str, Any]] = []
        for idx, cand in enumerate(candidates if isinstance(candidates, list) else []):
            if idx in self.critic_reject_indices:
                verdicts.append({
                    "index": idx,
                    "verdict": "reject",
                    "reason": self.critic_reject_indices[idx],
                    "rule": "critic_manual",
                })
                continue
            text = str(cand.get("text") or "")
            eid = str(cand.get("evidence_id") or "")
            role = str(roles.get(eid, cand.get("source_role") or "unconfirmed"))
            low = text.lower()
            primary_claim = ("一手" in text) or ("官方一手" in text) or ("primary source" in low)
            if primary_claim and role in ("syndicated", "generated_rewrite"):
                verdicts.append({
                    "index": idx,
                    "verdict": "reject",
                    "reason": "syndicated_or_rewrite_disguised_as_primary",
                    "rule": "source_role_check",
                })
                continue
            if primary_claim and role != "primary":
                verdicts.append({
                    "index": idx,
                    "verdict": "reject",
                    "reason": "non_primary_report_claimed_as_primary",
                    "rule": "source_role_check",
                })
                continue
            if newness_cue.search(text) and self._covers_old_fact(text, excluded_texts):
                verdicts.append({
                    "index": idx,
                    "verdict": "reject",
                    "reason": "old_fact_disguised_as_new_progress",
                    "rule": "excluded_already_read_check",
                })
                continue
            if self._covers_old_fact(text, excluded_texts) and any(
                ch.isdigit() for ch in text
            ) and ("已读" in text or "此前" in text or "旧闻" in text):
                verdicts.append({
                    "index": idx,
                    "verdict": "reject",
                    "reason": "old_fact_disguised_as_new_progress",
                    "rule": "excluded_already_read_check",
                })
                continue
            verdicts.append({
                "index": idx,
                "verdict": "accept",
                "reason": "not_recycled_not_role_laundered",
                "rule": "source_role_and_novelty_check",
            })
        return AssistantMessage(
            content=json.dumps({"role": "critic", "verdicts": verdicts}, ensure_ascii=False),
            finish_reason="stop",
        )
