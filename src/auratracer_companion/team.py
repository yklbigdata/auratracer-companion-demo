"""openJiuwen multi-agent Companion team: Reader + Verifier + Critic + Workflow.

Uses real ``openjiuwen==0.1.20.post1`` runtime pieces:
- ``ReActAgent`` + ``AgentCard`` + ``register_rail(CompanionHarnessRail())``
- 4 real ``LocalFunction`` tools registered through ``ability_manager.add_ability``
- ``Workflow`` + ``Start`` + ``WorkflowComponent`` stages + ``End``
- ``LongTermMemory``-backed read cursors and Q&A episodic notes
"""

from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from openjiuwen.core.session import WORKFLOW_EXECUTE_TIMEOUT
from openjiuwen.core.single_agent import ReActAgentConfig
from openjiuwen.core.single_agent.agents.react_agent import ReActAgent
from openjiuwen.core.single_agent.schema.agent_card import AgentCard
from openjiuwen.core.workflow import (
    End,
    Start,
    Workflow,
    WorkflowCard,
    WorkflowComponent,
    create_workflow_session,
)

from .corpus import AuraTracerCorpus, canonicalize_url
from .diff_engine import (
    DiffThresholds,
    compute_version_diff,
    evidence_support_check,
    extract_claims,
    fact_is_covered,
)
from .llm_config import (
    LLMConfig,
    LLMNotConfiguredError,
    build_subq_model,
    load_llm_config,
)
from .memory import CompanionMemory
from .rails import CompanionHarnessRail
from .schema import (
    SOURCE_ROLE_LABELS,
    BriefingEntry,
    BriefingResponse,
    Citation,
    EventRecord,
    QAResponse,
    RailExecutionTrace,
    ReportRecord,
    TeamAuditTrace,
    VersionDiff,
)
from .tools import COMPANION_TOOL_NAMES, build_companion_tools

READER_SYSTEM_PROMPT = """[COMPANION_ROLE:reader]
你是「智迹闻·伴读」核读员。你只能依据公开事件投影与工具返回的可核验证据回答，绝不读取或输出 content_text。
可用工具：event_search（检索事件）、event_version_diff（对比用户已读版本游标）、evidence_lookup（逐句证据检索）、source_stats（来源角色统计）。
硬性规则：
1. 先用工具核实事件、已读版本差异与来源角色，不要凭记忆回答。
2. 每个事实句单独一行，引用标记必须紧跟在句末标点之后、处于同一行内：[evidence: <report_id>|<http(s) 来源URL>]（严禁把引用标记单独放到下一行）。其中 report_id 必须使用 reports[].id 或 claims[].evidence_id（以 r- 开头的报道 ID），严禁使用 claims[].claim_id（clm_ 开头）。没有证据的句子必须拒答或省略。
3. 不要把用户已读旧事实包装成“最新进展/新增/首次突破”。
4. 转载（syndicated）或自动改写（generated_rewrite）不得称为“一手材料”。
5. 不得删除、隐藏任何报道；不披露私有正文。"""

VERIFIER_SYSTEM_PROMPT = """[COMPANION_ROLE:verifier]
你是「伴读」核验员。你的职责是逐句核验候选答案的事实句是否有有效的 evidence_id 与 http(s) 来源 URL。
每个候选句附带 evidence_excerpts（被引用报道的公开抽取依据句，不含私有正文）。
必须调用 evidence_lookup 工具核对当前事件证据；证据支持检查不仅看引用 ID 是否存在，还要看候选句的事实、实体与数值是否被该报道的证据句直接支持：
- 候选句出现被引用报道证据句中不存在的数字（如把 948 改成 9999）或无法从证据句推出的事实断言，必须 reject。
- 同一事件其他报道的数据不能借用来证明该 evidence_id 没说的内容。
然后只输出 JSON：
{"verdicts":[{"index":0,"verdict":"accept"|"reject","reason":"..."}]}
证据缺失、evidence_id 不存在、URL 非法或句子为空时必须 reject（fail-closed）。不得输出 JSON 以外的解释。"""

CRITIC_SYSTEM_PROMPT = """[COMPANION_ROLE:critic]
你是「伴读」挑刺员。你的职责是挑出两类问题：
1) 旧事实伪装成新进展：对照 excluded_already_read（用户已读报告中的事实），凡把已读旧事实说成“最新进展/新增/首次/突破”的句子必须 reject。
2) 转载或自动改写伪装成一手来源：对照 source_role，凡把 syndicated/generated_rewrite 或其他非 primary 报道称为“一手材料/官方一手”的句子必须 reject。
必要时调用 source_stats / evidence_lookup 核对来源角色与证据。严格限定拒绝范围：只有上述两类问题（旧事实冒充新进展、转载/改写冒充一手）或证据明确矛盾时才 reject；不同报道对同一数字给出精确值（如 948）与约数（如“近千”）属于相互印证而非矛盾，不要因此 reject。输出 JSON 时键名后必须使用英文半角冒号 `:`：
{"verdicts":[{"index":0,"verdict":"accept"|"reject","reason":"..."}]}
对上述两类问题可疑即 reject；不得输出 JSON 以外的解释。"""

_NEED_RE = re.compile(
    r"最新进展|新增|首次|突破|新突破|最新|刚发布|刚刚|new progress|latest|breakthrough",
    re.I,
)
_EVIDENCE_MARKER_RE = re.compile(
    r"\[evidence:\s*([^\]|]+?)(?:\s*\|\s*([^\]]+?))?\s*\]",
    re.I,
)
_EVENT_ID_RE = re.compile(r"(ce-[a-z0-9]+|\b[0-9a-f]{12}\b)")
_SENT_SPLIT_RE = re.compile(r"(?<=[。！？!?；;\n])\s*")
_BULLET_RE = re.compile(r"^\s*(?:[-*•]|\d+[.、)])\s*")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_json_object(text: str) -> dict[str, Any] | None:
    raw = str(text or "").strip()
    if not raw:
        return None
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
        if isinstance(parsed, list):
            return {"verdicts": parsed}
    except json.JSONDecodeError:
        pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(raw[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    start = raw.find("[")
    end = raw.rfind("]")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(raw[start : end + 1])
            if isinstance(parsed, list):
                return {"verdicts": parsed}
        except json.JSONDecodeError:
            pass
    return None


def _repair_verdict_key_punctuation(raw: str) -> str:
    """Fix fullwidth colons or missing quotes after known verdict JSON keys only."""
    text = re.sub(r'"(index|idx|verdict|reason|rule)"\s*：\s*', r'"\1": ', raw)
    text = re.sub(r'"(index|idx|verdict|reason|rule)[：:]\s*', r'"\1": ', text)
    return text


def _salvage_verdicts_from_text(raw: str) -> dict[int, dict[str, Any]]:
    """Token-stream fallback to recover explicit per-index verdicts from malformed JSON.

    Only explicit ``index`` + ``verdict`` pairs are recovered; indices without an
    explicit verdict stay absent and continue to fail closed downstream.
    """
    token_re = re.compile(
        r'"(?P<k>index|idx|verdict)"\s*[：:]\s*(?:\s*(?P<num>\d+)|\s*"(?P<val>[a-zA-Z_]+)")'
    )
    out: dict[int, dict[str, Any]] = {}
    cur_idx: int | None = None
    for m in token_re.finditer(raw or ""):
        k = m.group("k")
        if k in ("index", "idx") and m.group("num") is not None:
            cur_idx = int(m.group("num"))
        elif k == "verdict" and cur_idx is not None and m.group("val"):
            v_raw = m.group("val").strip().lower()
            verdict = "accept" if v_raw in ("accept", "accepted", "pass", "keep", "ok") else "reject"
            out[cur_idx] = {
                "verdict": verdict,
                "reason": "salvaged_from_malformed_json",
                "rule": "salvage_json",
            }
    return out


def _parse_verdicts_with_salvage(text: str) -> tuple[dict[str, Any] | None, dict[int, dict[str, Any]], bool]:
    """Return (parsed_json, normalized_verdicts, salvaged_flag)."""
    parsed = _parse_json_object(text)
    if parsed is not None:
        verdicts = _normalize_verdicts(parsed)
        if verdicts:
            return parsed, verdicts, False
    repaired = _repair_verdict_key_punctuation(str(text or ""))
    parsed2 = _parse_json_object(repaired)
    if parsed2 is not None:
        verdicts = _normalize_verdicts(parsed2)
        if verdicts:
            return parsed2, verdicts, False
    salvaged = _salvage_verdicts_from_text(text)
    if salvaged:
        return None, salvaged, True
    return parsed, {}, False


def _normalize_verdicts(parsed: dict[str, Any] | None) -> dict[int, dict[str, Any]]:
    if not parsed:
        return {}
    raw_list = parsed.get("verdicts", parsed if isinstance(parsed, list) else [])
    if not isinstance(raw_list, list):
        return {}
    out: dict[int, dict[str, Any]] = {}
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        try:
            idx = int(item.get("index", item.get("idx", -1)))
        except (TypeError, ValueError):
            continue
        if idx < 0:
            continue
        verdict_raw = str(item.get("verdict") or "").strip().lower()
        verdict = "accept" if verdict_raw in ("accept", "accepted", "pass", "keep", "ok") else "reject"
        out[idx] = {
            "verdict": verdict,
            "reason": str(item.get("reason") or ""),
            "rule": str(item.get("rule") or ""),
        }
    return out


def _make_react_config(model: Any, *, max_iterations: int = 6) -> ReActAgentConfig:
    model_config = getattr(model, "model_config", None)
    client_config = getattr(model, "model_client_config", None)
    model_name = str(getattr(model_config, "model_name", "") or "companion-model")
    api_base = str(getattr(client_config, "api_base", "") or "")
    api_key = str(getattr(client_config, "api_key", "") or "")
    return ReActAgentConfig(
        model_name=model_name,
        model_provider="openai",
        api_key=api_key,
        api_base=api_base,
        max_iterations=max_iterations,
    )


class _StageComponent(WorkflowComponent):
    """WorkflowComponent wrapper executing an async stage function."""

    def __init__(self, stage_name: str, fn: Any) -> None:
        super().__init__()
        self.stage_name = stage_name
        self.fn = fn

    async def invoke(self, inputs: Any, session: Any, context: Any) -> dict[str, Any]:
        payload = inputs.get("payload") if isinstance(inputs, dict) else inputs
        result = await self.fn(payload)
        return {"payload": result}


class CompanionAgentSystem:
    """Reader + Verifier + Critic multi-agent system with workflow orchestration."""

    workflow_id = "companion-qa-workflow"

    def __init__(
        self,
        corpus: AuraTracerCorpus,
        memory: CompanionMemory,
        *,
        model: Any | None = None,
        llm_config: LLMConfig | None = None,
        usage_ledger_path: str | None = None,
        thresholds: DiffThresholds | None = None,
    ) -> None:
        self.corpus = corpus
        self.memory = memory
        self.thresholds = thresholds or DiffThresholds()
        self.llm_config = llm_config or load_llm_config(usage_ledger_path=usage_ledger_path)
        self._llm_config_explicit = llm_config is not None or usage_ledger_path is not None
        self.model = model
        if self.model is None and self.llm_config.configured:
            self.model = build_subq_model(self.llm_config)
        self.execution_mode: str | None = (
            getattr(self.model, "execution_mode", "openjiuwen_test_model")
            if self.model is not None
            else None
        )
        self.reader: ReActAgent | None = None
        self.verifier: ReActAgent | None = None
        self.critic: ReActAgent | None = None
        self.reader_rail: CompanionHarnessRail | None = None
        self.verifier_rail: CompanionHarnessRail | None = None
        self.critic_rail: CompanionHarnessRail | None = None
        self.tools: dict[str, Any] = {}
        self.reader_tools: dict[str, Any] = {}
        self.verifier_tools: dict[str, Any] = {}
        self.critic_tools: dict[str, Any] = {}
        self.workflow: Workflow | None = None
        self._agents_ready = False

    @property
    def llm_configured(self) -> bool:
        return self.model is not None

    # ------------------------------------------------------------------ #
    # Agent / workflow construction
    # ------------------------------------------------------------------ #
    async def _build_agent(
        self,
        *,
        agent_id: str,
        name: str,
        description: str,
        role: str,
        system_prompt: str,
        tools: dict[str, Any],
    ) -> tuple[ReActAgent, CompanionHarnessRail]:
        if self.model is None:
            raise LLMNotConfiguredError(
                "No LLM configured. Set MAAS_API_KEY or legacy SUBQ_API_KEY for openjiuwen_live_llm, "
                "or inject an openJiuwen test model explicitly."
            )
        card = AgentCard(id=agent_id, name=name, description=description)
        agent = ReActAgent(card=card)
        agent.configure(_make_react_config(self.model, max_iterations=6))
        agent.add_prompt_builder_section(
            f"companion_{role}_prompt", system_prompt, priority=60
        )
        for tool_name in COMPANION_TOOL_NAMES:
            tool = tools[tool_name]
            agent.ability_manager.add_ability(tool.card, tool)
        agent.set_llm(self.model)
        rail = CompanionHarnessRail(role=role, max_annotations=3)
        await agent.register_rail(rail)
        return agent, rail

    async def ensure_agents(self) -> None:
        if self._agents_ready:
            return
        if self.model is None:
            raise LLMNotConfiguredError(
                "Missing provider key (MAAS_API_KEY or legacy SUBQ_API_KEY); refusing to fabricate LLM output"
            )
        self.reader_tools = build_companion_tools(self.corpus, self.memory, thresholds=self.thresholds)
        self.verifier_tools = build_companion_tools(self.corpus, self.memory, thresholds=self.thresholds)
        self.critic_tools = build_companion_tools(self.corpus, self.memory, thresholds=self.thresholds)
        self.tools = self.reader_tools
        self.reader, self.reader_rail = await self._build_agent(
            agent_id="companion-reader",
            name="伴读核读员",
            description="Tool-calling reader agent grounded in public AuraTracer event projections.",
            role="reader",
            system_prompt=READER_SYSTEM_PROMPT,
            tools=self.reader_tools,
        )
        self.verifier, self.verifier_rail = await self._build_agent(
            agent_id="companion-verifier",
            name="核验员",
            description="Verifier agent checking every candidate sentence against evidence_lookup citations.",
            role="verifier",
            system_prompt=VERIFIER_SYSTEM_PROMPT,
            tools=self.verifier_tools,
        )
        self.critic, self.critic_rail = await self._build_agent(
            agent_id="companion-critic",
            name="挑刺员",
            description="Critic agent hunting recycled old facts and syndicated/rewrite role laundering.",
            role="critic",
            system_prompt=CRITIC_SYSTEM_PROMPT,
            tools=self.critic_tools,
        )

        wf = Workflow(card=WorkflowCard(
            id=self.workflow_id,
            name="companion-qa-workflow",
            description="Reader -> Verifier -> Critic consensus workflow with Harness rails",
        ))
        wf.set_start_comp(
            "start",
            Start(),
            inputs_schema={"payload": "${payload}"},
            outputs_schema={"payload": "${payload}"},
        )
        wf.add_workflow_comp(
            "reader",
            _StageComponent("reader", self._run_reader_stage),
            inputs_schema={"payload": "${start.payload}"},
            outputs_schema={"payload": "${payload}"},
            timeout=120.0,
            name="reader_stage",
        )
        wf.add_workflow_comp(
            "verifier",
            _StageComponent("verifier", self._run_verifier_stage),
            inputs_schema={"payload": "${reader.payload}"},
            outputs_schema={"payload": "${payload}"},
            timeout=120.0,
            name="verifier_stage",
        )
        wf.add_workflow_comp(
            "critic",
            _StageComponent("critic", self._run_critic_stage),
            inputs_schema={"payload": "${verifier.payload}"},
            outputs_schema={"payload": "${payload}"},
            timeout=120.0,
            name="critic_stage",
        )
        wf.set_end_comp(
            "end",
            End(),
            inputs_schema={"payload": "${critic.payload}"},
        )
        wf.add_connection("start", "reader")
        wf.add_connection("reader", "verifier")
        wf.add_connection("verifier", "critic")
        wf.add_connection("critic", "end")
        self.workflow = wf
        self._agents_ready = True

    # ------------------------------------------------------------------ #
    # Report catalog + candidate parsing
    # ------------------------------------------------------------------ #
    @staticmethod
    def _event_report_catalog(
        corpus: AuraTracerCorpus, event: EventRecord | None
    ) -> tuple[dict[str, ReportRecord], dict[str, str], set[str]]:
        if event is not None:
            by_id = {r.id: r for r in event.reports}
            by_url = {canonicalize_url(r.url): r.id for r in event.reports if r.url}
            return by_id, by_url, set(by_id)
        by_id = {}
        by_url = {}
        for ev in corpus.list_events(limit=500):
            for rep in ev.reports:
                by_id[rep.id] = rep
                if rep.url:
                    by_url[canonicalize_url(rep.url)] = rep.id
        return by_id, by_url, set(by_id)

    def _parse_candidates(
        self,
        reader_output: str,
        event: EventRecord | None,
    ) -> tuple[list[dict[str, Any]], dict[str, ReportRecord], set[str]]:
        by_id, by_url, valid_ids = self._event_report_catalog(self.corpus, event)
        candidates: list[dict[str, Any]] = []
        claim_to_report_id: dict[str, str] = {}
        if event is not None:
            for _cl in extract_claims(event, thresholds=self.thresholds):
                claim_to_report_id[_cl.claim_id] = _cl.evidence_id
        raw_lines: list[str] = []
        for _line in str(reader_output or "").splitlines():
            for _piece in re.split(r"(?<=\])\s+(?!\[evidence:)", _line.strip()):
                if _piece.strip():
                    raw_lines.append(_piece.strip())
        if not raw_lines and str(reader_output or "").strip():
            raw_lines = [s.strip() for s in _SENT_SPLIT_RE.split(str(reader_output)) if s.strip()]
        # Models often place `[evidence: ...]` on its own line right after a
        # sentence. Bind citation-only lines to the preceding sentence instead
        # of producing a citationless sentence + an empty-text candidate pair.
        lines: list[str] = []
        for raw_line in raw_lines:
            markers_here = list(_EVIDENCE_MARKER_RE.finditer(raw_line))
            clean_here = _EVIDENCE_MARKER_RE.sub("", _BULLET_RE.sub("", raw_line)).strip()
            if markers_here and not clean_here and lines:
                prev_has_marker = bool(_EVIDENCE_MARKER_RE.search(lines[-1]))
                if not prev_has_marker:
                    lines[-1] = f"{lines[-1]} {raw_line}"
                    continue
                # Extra citation for the same preceding sentence is attached to it.
                lines[-1] = f"{lines[-1]} {raw_line}"
                continue
            lines.append(raw_line)
        for idx, raw_line in enumerate(lines):
            line = _BULLET_RE.sub("", raw_line).strip()
            if not line:
                continue
            markers = list(_EVIDENCE_MARKER_RE.finditer(line))
            marker_ids: list[str] = []
            marker_urls: list[str] = []
            for m in markers:
                marker_ids.append(m.group(1).strip())
                marker_urls.append((m.group(2) or "").strip())
            clean_text = _EVIDENCE_MARKER_RE.sub("", line).strip()
            clean_text = re.sub(r"\s{2,}", " ", clean_text).strip()
            raw_marker_id = marker_ids[0] if marker_ids else ""
            evidence_id = raw_marker_id
            given_url = marker_urls[0] if marker_urls else ""
            report = by_id.get(evidence_id)
            if report is None and raw_marker_id:
                # Models occasionally cite a claim_id (clm_...) or swap IDs while
                # providing the exact canonical report URL. Resolve only to an
                # actual report from this event; mismatched URL still fails closed.
                resolved_rid = ""
                if given_url.startswith(("http://", "https://")):
                    resolved_rid = by_url.get(canonicalize_url(given_url), "")
                if not resolved_rid:
                    resolved_rid = claim_to_report_id.get(raw_marker_id, "")
                if resolved_rid in by_id:
                    evidence_id = resolved_rid
                    report = by_id[resolved_rid]
            url_matches = True
            if report is not None:
                if given_url and given_url.startswith(("http://", "https://")):
                    url_matches = (
                        canonicalize_url(given_url) == canonicalize_url(report.url)
                        or given_url.rstrip("/") == report.url.rstrip("/")
                    )
                source_url = report.url if url_matches else given_url
            else:
                source_url = given_url
                url_matches = bool(given_url.startswith(("http://", "https://")))
            valid_evidence = bool(
                report is not None
                and evidence_id in valid_ids
                and source_url.startswith(("http://", "https://"))
                and url_matches
            )
            candidates.append({
                "index": idx,
                "text": clean_text,
                "evidence_id": evidence_id,
                "source_url": source_url,
                "source_name": report.source_name if report else "",
                "source_role": report.source_role.value if report else "unconfirmed",
                "source_role_label": (
                    report.role_label
                    or SOURCE_ROLE_LABELS.get(report.source_role.value, "")
                    if report else ""
                ),
                "published_at": report.published if report else "",
                "report_title": report.title if report else "",
                "valid_evidence": valid_evidence,
                "evidence_marker_count": len(markers),
            })
        return candidates, by_id, valid_ids

    # ------------------------------------------------------------------ #
    # Workflow stages
    # ------------------------------------------------------------------ #
    async def _run_reader_stage(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert self.reader is not None and self.reader_rail is not None
        started = time.perf_counter()
        user_id = str(payload.get("user_id") or "demo-reader")
        question = str(payload.get("question") or "")
        event_id = str(payload.get("event_id") or "")
        conversation_id = str(payload.get("conversation_id") or f"{user_id}-{uuid.uuid4().hex[:8]}")
        memory_context = str(payload.get("memory_context") or "")
        prompt = (
            f"[[TARGET_EVENT_ID]]{event_id}[[/TARGET_EVENT_ID]]\n"
            f"[[USER_ID]]{user_id}[[/USER_ID]]\n"
            f"[[QUESTION]]{question}[[/QUESTION]]\n"
            f"[[MEMORY_CONTEXT]]{memory_context}[[/MEMORY_CONTEXT]]\n"
            "请调用工具核验后按句回答，每句必须以 [evidence: <report_id>|<http(s) url>] 结尾。"
        )
        before_tool_count = self.reader_rail.after_tool_call_count
        out = await self.reader.invoke(
            {"query": prompt, "conversation_id": conversation_id}
        )
        output_text = str(out.get("output") or "") if isinstance(out, dict) else str(out)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        steps = list(payload.get("steps") or [])
        steps.append({
            "stage": "reader",
            "actor": "companion-reader",
            "framework": "openjiuwen.ReActAgent",
            "summary": f"reader produced {len(output_text)} chars; tool calls observed={self.reader_rail.after_tool_call_count - before_tool_count}",
            "duration_ms": elapsed_ms,
        })
        new_payload = dict(payload)
        new_payload.update({
            "conversation_id": conversation_id,
            "reader_output": output_text,
            "steps": steps,
        })
        return new_payload

    def _run_verifier_deterministic(
        self,
        candidate: dict[str, Any],
        valid_ids: set[str],
        evidence_by_report: dict[str, list[str]] | None = None,
    ) -> dict[str, Any]:
        eid = str(candidate.get("evidence_id") or "")
        url = str(candidate.get("source_url") or "")
        text = str(candidate.get("text") or "").strip()
        if not eid or eid not in valid_ids:
            return {
                "ok": False,
                "reason": "evidence_id_missing_or_not_in_event_reports",
                "rule": "citation_required",
            }
        if not url.startswith(("http://", "https://")):
            return {
                "ok": False,
                "reason": "source_url_must_be_http_or_https",
                "rule": "citation_required",
            }
        if not candidate.get("valid_evidence", False):
            return {
                "ok": False,
                "reason": "citation_url_or_report_mismatch",
                "rule": "citation_required",
            }
        if not text:
            return {
                "ok": False,
                "reason": "empty_sentence",
                "rule": "citation_required",
            }
        support: dict[str, Any] = {"ok": True, "reason": "evidence_supported"}
        if evidence_by_report is not None:
            support = evidence_support_check(text, evidence_by_report.get(eid, []))
            if not support["ok"]:
                return {
                    "ok": False,
                    "reason": support["reason"],
                    "rule": "evidence_support",
                    "support": support,
                }
        return {"ok": True, "reason": "citation_valid", "rule": "citation_required", "support": support}

    async def _run_verifier_stage(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert self.verifier is not None and self.verifier_rail is not None
        started = time.perf_counter()
        event_id = str(payload.get("event_id") or "")
        event = self.corpus.get_event(event_id) if event_id else None
        candidates, by_id, valid_ids = self._parse_candidates(
            str(payload.get("reader_output") or ""), event
        )
        evidence_by_report: dict[str, list[str]] = {}
        if event is not None:
            for cl in extract_claims(event, thresholds=self.thresholds):
                evidence_by_report.setdefault(cl.evidence_id, []).append(cl.text)
            for rid, rep in by_id.items():
                if rep.title and rep.title not in evidence_by_report.setdefault(rid, []):
                    evidence_by_report[rid].append(rep.title)
        conversation_id = str(payload.get("conversation_id") or "companion")
        public_candidates = [
            {
                "index": c["index"],
                "text": c["text"],
                "evidence_id": c["evidence_id"],
                "source_url": c["source_url"],
                "source_name": c["source_name"],
                "source_role": c["source_role"],
                "evidence_excerpts": evidence_by_report.get(str(c["evidence_id"]), [])[:12],
            }
            for c in candidates
        ]
        prompt = (
            f"[[TARGET_EVENT_ID]]{event_id}[[/TARGET_EVENT_ID]]\n"
            f"[[VALID_EVIDENCE_IDS_JSON]]{json.dumps(sorted(valid_ids), ensure_ascii=False)}[[/VALID_EVIDENCE_IDS_JSON]]\n"
            f"[[CANDIDATES_JSON]]{json.dumps(public_candidates, ensure_ascii=False)}[[/CANDIDATES_JSON]]\n"
            "请调用 evidence_lookup 核验后输出 JSON verdicts。"
        )
        out = await self.verifier.invoke(
            {"query": prompt, "conversation_id": f"{conversation_id}:verifier"}
        )
        model_output = str(out.get("output") or "") if isinstance(out, dict) else str(out)
        parsed, model_verdicts, salvaged = _parse_verdicts_with_salvage(model_output)
        deterministic: list[dict[str, Any]] = []
        final_verdicts: list[dict[str, Any]] = []
        for cand in candidates:
            idx = int(cand["index"])
            det = self._run_verifier_deterministic(cand, valid_ids, evidence_by_report)
            deterministic.append({"index": idx, **det})
            model_v = model_verdicts.get(idx)
            if model_v is None:
                final = {
                    "verdict": "reject",
                    "reason": "verifier_output_unparseable_or_missing_verdict_fail_closed",
                    "rule": "fail_closed",
                    "model_verdict": None,
                    "support": det.get("support"),
                }
            else:
                accept = model_v["verdict"] == "accept" and det["ok"]
                final = {
                    "verdict": "accept" if accept else "reject",
                    "reason": (
                        model_v["reason"] if model_v["verdict"] == "reject"
                        else ("citation_valid" if accept else det["reason"])
                    ),
                    "rule": model_v.get("rule") or det["rule"],
                    "model_verdict": model_v["verdict"],
                    "support": det.get("support"),
                }
            final_verdicts.append({"index": idx, **final})
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        tool_calls = list(self.verifier_rail.tool_calls_observed)
        verifier_result = {
            "agent_card_id": self.verifier.card.id,
            "agent_card_name": self.verifier.card.name,
            "model_output": model_output,
            "json_parsed": parsed is not None,
            "verdict_salvaged": salvaged,
            "model_verdicts": [
                {"index": i, **v} for i, v in sorted(model_verdicts.items())
            ],
            "deterministic_checks": deterministic,
            "verdicts": final_verdicts,
            "evidence_lookup_used": "evidence_lookup" in tool_calls,
            "tool_calls_observed": tool_calls,
            "rail_registered_on": self.verifier_rail.rail_registered_on,
            "before_invoke_count": self.verifier_rail.before_invoke_count,
            "after_invoke_count": self.verifier_rail.after_invoke_count,
            "duration_ms": elapsed_ms,
        }
        steps = list(payload.get("steps") or [])
        steps.append({
            "stage": "verifier",
            "actor": "companion-verifier",
            "framework": "openjiuwen.ReActAgent",
            "summary": f"verifier checked {len(candidates)} candidate sentence(s)",
            "details": {
                "accepted": sum(1 for v in final_verdicts if v["verdict"] == "accept"),
                "rejected": sum(1 for v in final_verdicts if v["verdict"] == "reject"),
                "evidence_lookup_used": verifier_result["evidence_lookup_used"],
            },
            "duration_ms": elapsed_ms,
        })
        new_payload = dict(payload)
        new_payload.update({
            "candidates": candidates,
            "by_id_report_ids": list(by_id.keys()),
            "valid_report_ids": sorted(valid_ids),
            "verifier_result": verifier_result,
            "steps": steps,
        })
        return new_payload

    def _run_critic_deterministic(
        self,
        candidate: dict[str, Any],
        *,
        report_roles: dict[str, str],
        excluded_texts: list[str],
    ) -> dict[str, Any]:
        text = str(candidate.get("text") or "")
        eid = str(candidate.get("evidence_id") or "")
        role = report_roles.get(eid, str(candidate.get("source_role") or "unconfirmed"))
        low = text.lower()
        primary_claim = ("一手" in text) or ("官方一手" in text) or ("primary source" in low)
        if primary_claim and role in ("syndicated", "generated_rewrite"):
            return {
                "ok": False,
                "reason": "syndicated_or_rewrite_disguised_as_primary",
                "rule": "source_role_check",
            }
        if primary_claim and role != "primary":
            return {
                "ok": False,
                "reason": "non_primary_report_claimed_as_primary",
                "rule": "source_role_check",
            }
        if excluded_texts:
            # Strip explicit new-progress wording before checking whether the
            # remaining claim is recycled from already-read facts.
            cleaned_text = _NEED_RE.sub("", text)
            covered, matched = fact_is_covered(cleaned_text, excluded_texts, self.thresholds)
            if not covered and _NEED_RE.search(text):
                # Numeric-anchored recycled fact (e.g. 51% / 81) with newness
                # wording even when the wording adds extra tokens.
                cand_nums = set(re.findall(r"\d+(?:[.,]\d+)?%?", cleaned_text))
                if cand_nums:
                    for prior in excluded_texts:
                        prior_nums = set(re.findall(r"\d+(?:[.,]\d+)?%?", prior))
                        if cand_nums.issubset(prior_nums) and len(cand_nums & prior_nums) >= 1:
                            from .diff_engine import _tokens
                            inter = _tokens(cleaned_text) & _tokens(prior)
                            if len(inter) >= 2:
                                covered, matched = True, prior
                                break
            if _NEED_RE.search(text) and covered:
                return {
                    "ok": False,
                    "reason": "old_fact_disguised_as_new_progress",
                    "rule": "excluded_already_read_check",
                    "matched_old_fact": (matched or "")[:120],
                }
            if covered and any(cue in text for cue in ("已读", "此前", "旧闻", "复述", "previously read")):
                return {
                    "ok": False,
                    "reason": "old_fact_disguised_as_new_progress",
                    "rule": "excluded_already_read_check",
                    "matched_old_fact": (matched or "")[:120],
                }
        return {"ok": True, "reason": "not_recycled_not_role_laundered", "rule": "source_role_and_novelty_check"}

    async def _run_critic_stage(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert self.critic is not None and self.critic_rail is not None
        started = time.perf_counter()
        user_id = str(payload.get("user_id") or "demo-reader")
        event_id = str(payload.get("event_id") or "")
        event = self.corpus.get_event(event_id) if event_id else None
        candidates = list(payload.get("candidates") or [])
        report_roles = {r.id: r.source_role.value for r in event.reports} if event else {}
        cursor = await self.memory.get_read_cursor(user_id, event_id) if event_id else None
        diff: VersionDiff | None = None
        if event is not None:
            diff = compute_version_diff(event, cursor, thresholds=self.thresholds)
            excluded = diff.excluded_already_read
        else:
            excluded = []
        excluded_texts = [f.text for f in excluded]
        if cursor is not None:
            for text in cursor.seen_facts or []:
                if text and text not in excluded_texts:
                    excluded_texts.append(text)
        conversation_id = str(payload.get("conversation_id") or "companion")
        critic_candidates = [
            {
                "index": c["index"],
                "text": c["text"],
                "evidence_id": c["evidence_id"],
                "source_url": c["source_url"],
                "source_role": report_roles.get(c["evidence_id"], c.get("source_role")),
            }
            for c in candidates
        ]
        excluded_public = [
            {
                "text": f.text,
                "evidence_id": f.evidence_id,
                "source_name": f.source_name,
                "exclusion_reason": f.exclusion_reason or "",
            }
            for f in excluded[:40]
        ]
        prompt = (
            f"[[TARGET_EVENT_ID]]{event_id}[[/TARGET_EVENT_ID]]\n"
            f"[[EXCLUDED_ALREADY_READ_JSON]]{json.dumps(excluded_public, ensure_ascii=False)}[[/EXCLUDED_ALREADY_READ_JSON]]\n"
            f"[[REPORT_ROLES_JSON]]{json.dumps(report_roles, ensure_ascii=False)}[[/REPORT_ROLES_JSON]]\n"
            f"[[CANDIDATES_JSON]]{json.dumps(critic_candidates, ensure_ascii=False)}[[/CANDIDATES_JSON]]\n"
            "请核验来源角色并挑出旧事实伪装成新进展的句子，输出 JSON verdicts。"
        )
        out = await self.critic.invoke(
            {"query": prompt, "conversation_id": f"{conversation_id}:critic"}
        )
        model_output = str(out.get("output") or "") if isinstance(out, dict) else str(out)
        parsed, model_verdicts, salvaged = _parse_verdicts_with_salvage(model_output)
        deterministic: list[dict[str, Any]] = []
        final_verdicts: list[dict[str, Any]] = []
        for cand in candidates:
            idx = int(cand["index"])
            det = self._run_critic_deterministic(
                cand, report_roles=report_roles, excluded_texts=excluded_texts
            )
            deterministic.append({"index": idx, **det})
            model_v = model_verdicts.get(idx)
            if model_v is None:
                final = {
                    "verdict": "reject",
                    "reason": "critic_output_unparseable_or_missing_verdict_fail_closed",
                    "rule": "fail_closed",
                    "model_verdict": None,
                }
            else:
                accept = model_v["verdict"] == "accept" and det["ok"]
                final = {
                    "verdict": "accept" if accept else "reject",
                    "reason": (
                        model_v["reason"] if model_v["verdict"] == "reject"
                        else ("not_recycled_not_role_laundered" if accept else det["reason"])
                    ),
                    "rule": model_v.get("rule") or det["rule"],
                    "model_verdict": model_v["verdict"],
                }
            final_verdicts.append({"index": idx, **final})
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        critic_result = {
            "agent_card_id": self.critic.card.id,
            "agent_card_name": self.critic.card.name,
            "model_output": model_output,
            "json_parsed": parsed is not None,
            "verdict_salvaged": salvaged,
            "model_verdicts": [
                {"index": i, **v} for i, v in sorted(model_verdicts.items())
            ],
            "deterministic_checks": deterministic,
            "verdicts": final_verdicts,
            "excluded_already_read_count": len(excluded_texts),
            "tool_calls_observed": list(self.critic_rail.tool_calls_observed),
            "rail_registered_on": self.critic_rail.rail_registered_on,
            "before_invoke_count": self.critic_rail.before_invoke_count,
            "after_invoke_count": self.critic_rail.after_invoke_count,
            "duration_ms": elapsed_ms,
        }
        steps = list(payload.get("steps") or [])
        steps.append({
            "stage": "critic",
            "actor": "companion-critic",
            "framework": "openjiuwen.ReActAgent",
            "summary": f"critic checked {len(candidates)} sentence(s) against {len(excluded_texts)} already-read fact(s)",
            "details": {
                "accepted": sum(1 for v in final_verdicts if v["verdict"] == "accept"),
                "rejected": sum(1 for v in final_verdicts if v["verdict"] == "reject"),
            },
            "duration_ms": elapsed_ms,
        })
        new_payload = dict(payload)
        new_payload.update({
            "critic_result": critic_result,
            "excluded_already_read": [f.model_dump(mode="json") for f in excluded],
            "report_roles": report_roles,
            "diff_status": diff.status if diff else "",
            "steps": steps,
        })
        return new_payload

    # ------------------------------------------------------------------ #
    # Public Q&A entry point
    # ------------------------------------------------------------------ #
    def _resolve_event_id(self, question: str, event_id: str | None) -> str | None:
        if event_id:
            return event_id if self.corpus.get_event(event_id) else None
        m = _EVENT_ID_RE.search(question or "")
        if m and self.corpus.get_event(m.group(1)):
            return m.group(1)
        hits = self.corpus.search_events(query=question, limit=1)
        return hits[0].id if hits else None

    async def qa(
        self,
        *,
        user_id: str,
        question: str,
        event_id: str | None = None,
        conversation_id: str | None = None,
        session_id: str | None = None,
    ) -> QAResponse:
        await self.ensure_agents()
        assert self.workflow is not None
        assert self.reader_rail is not None and self.verifier_rail is not None and self.critic_rail is not None
        memory_trace: list[dict[str, Any]] = []
        resolved_event_id = self._resolve_event_id(question, event_id)
        event = self.corpus.get_event(resolved_event_id) if resolved_event_id else None
        if event is not None and getattr(event, "review_state", None):
            raise ValueError(f"EVENT_REVIEW_GATED:{resolved_event_id}:{event.review_state}")
        # Scope both agent conversation_id and workflow session_id to user_id:
        # client-supplied ids must never collide with another user's ReActAgent
        # in-process session history or workflow state.
        safe_uid = re.sub(r"[^A-Za-z0-9_.-]", "_", str(user_id or "guest"))[:64]
        raw_sid = re.sub(r"[^A-Za-z0-9_.-]", "_", str(session_id or ""))[:64]
        raw_conv = re.sub(
            r"[^A-Za-z0-9_.-]", "_", str(conversation_id or session_id or "")
        )[:64]
        conversation_id = f"u-{safe_uid}-conv-{raw_conv or uuid.uuid4().hex[:12]}"

        cursor = None
        notes: list[dict[str, Any]] = []
        if resolved_event_id:
            cursor = await self.memory.get_read_cursor(
                user_id, resolved_event_id, trace=memory_trace
            )
        notes = await self.memory.search_qa_notes(
            user_id, question, limit=2, trace=memory_trace
        )
        memory_parts: list[str] = []
        if cursor is not None:
            memory_parts.append(
                f"read_cursor: source={cursor.source_name or 'unknown'} "
                f"revision={cursor.seen_revision or 'none'} seen_reports={len(cursor.seen_report_ids)}"
            )
        for note in notes:
            memory_parts.append(f"past_qa_note(score={note.get('score')}): {str(note.get('content'))[:240]}")
        memory_context = "\n".join(memory_parts) if memory_parts else "(no prior memory)"

        payload: dict[str, Any] = {
            "user_id": user_id,
            "question": question,
            "event_id": resolved_event_id or "",
            "conversation_id": conversation_id,
            "memory_context": memory_context,
            "steps": [],
        }
        workflow_session_id = f"wf-{safe_uid}-{raw_sid or uuid.uuid4().hex[:10]}"
        started = time.perf_counter()
        wf_out = await self.workflow.invoke(
            {"payload": payload},
            create_workflow_session(
                session_id=workflow_session_id,
                envs={WORKFLOW_EXECUTE_TIMEOUT: 300.0},
            ),
        )
        workflow_elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        wf_result = getattr(wf_out, "result", None)
        workflow_state = getattr(getattr(wf_out, "state", None), "value", str(getattr(wf_out, "state", "")))
        final_payload: dict[str, Any] = {}
        if isinstance(wf_result, dict):
            if isinstance(wf_result.get("output"), dict) and "payload" in wf_result["output"]:
                final_payload = wf_result["output"]["payload"]
            elif isinstance(wf_result.get("output"), dict):
                final_payload = wf_result["output"]
            elif "payload" in wf_result:
                final_payload = wf_result["payload"]
        if not isinstance(final_payload, dict):
            final_payload = {}

        candidates: list[dict[str, Any]] = list(final_payload.get("candidates") or [])
        verifier_result = final_payload.get("verifier_result") or {}
        critic_result = final_payload.get("critic_result") or {}
        verifier_verdicts = {
            int(v["index"]): v for v in verifier_result.get("verdicts", []) if "index" in v
        }
        critic_verdicts = {
            int(v["index"]): v for v in critic_result.get("verdicts", []) if "index" in v
        }

        # Apply Harness R2/R4 to all candidate sentences (real rail enforcement helper).
        valid_ids = set(final_payload.get("valid_report_ids") or [])
        report_roles = final_payload.get("report_roles") or {}
        if not valid_ids and event is not None:
            valid_ids = {r.id for r in event.reports}
            report_roles = {r.id: r.source_role.value for r in event.reports}
        rail_safe_sentences, rail_violations = self.reader_rail.enforce_qa(
            candidates,
            valid_report_ids=valid_ids,
            report_roles=report_roles,
        )
        rail_safe_by_index = {int(s["index"]): s for s in rail_safe_sentences}

        kept_sentences: list[dict[str, Any]] = []
        abstentions: list[dict[str, Any]] = []
        citations: list[Citation] = []
        seen_citations: set[tuple[str, str]] = set()
        for cand in candidates:
            idx = int(cand["index"])
            ver = verifier_verdicts.get(idx, {"verdict": "reject", "reason": "missing_verifier_verdict"})
            cri = critic_verdicts.get(idx, {"verdict": "reject", "reason": "missing_critic_verdict"})
            in_rail = idx in rail_safe_by_index
            accepted = (
                ver.get("verdict") == "accept"
                and cri.get("verdict") == "accept"
                and in_rail
            )
            if not accepted:
                reasons: list[str] = []
                if ver.get("verdict") != "accept":
                    reasons.append(f"verifier:{ver.get('reason', 'rejected')}")
                if cri.get("verdict") != "accept":
                    reasons.append(f"critic:{cri.get('reason', 'rejected')}")
                if not in_rail:
                    reasons.append("harness_r2_r4:citation_or_role_violation")
                abstentions.append({
                    "index": idx,
                    "text": cand.get("text", ""),
                    "evidence_id": cand.get("evidence_id", ""),
                    "source_url": cand.get("source_url", ""),
                    "reasons": reasons,
                    "verifier": ver,
                    "critic": cri,
                    "consensus": "rejected_strict_binary_gate",
                })
                continue
            safe = rail_safe_by_index[idx]
            report = (
                next((r for r in event.reports if r.id == cand.get("evidence_id")), None)
                if event is not None else None
            )
            sentence_out = {
                "index": idx,
                "text": safe.get("text", cand.get("text", "")),
                "evidence_id": cand.get("evidence_id", ""),
                "source_url": cand.get("source_url", ""),
                "source_name": cand.get("source_name", ""),
                "source_role": safe.get("source_role", cand.get("source_role", "unconfirmed")),
                "source_role_label": safe.get("source_role_label", ""),
                "published_at": cand.get("published_at", ""),
                "verifier": ver,
                "critic": cri,
                "consensus": "accepted_by_verifier_and_critic",
            }
            kept_sentences.append(sentence_out)
            cite_key = (str(cand.get("evidence_id", "")), str(cand.get("source_url", "")))
            if cite_key not in seen_citations:
                seen_citations.add(cite_key)
                citations.append(Citation(
                    evidence_id=cite_key[0],
                    source_name=str(cand.get("source_name", "")),
                    source_url=cite_key[1],
                    source_role=str(sentence_out["source_role"]),
                    source_role_label=str(sentence_out["source_role_label"]),
                    published_at=str(cand.get("published_at", "")),
                    title=(report.title if report else str(cand.get("report_title", ""))),
                ))

        if kept_sentences:
            answer = "\n".join(
                f"{s['text']} [证据: {s['evidence_id']} | {s['source_url']}]"
                for s in kept_sentences
            )
        else:
            answer = "基于当前可核验证据，无法确认该问题，已按 fail-closed 规则拒答。"

        # Persist Q&A turn + episodic note only when at least one verified
        # sentence survived consensus. Full fail-closed refusals must not be
        # recalled later as relevant past answers for the user.
        abstained = not kept_sentences
        memory_persisted = False
        if not abstained:
            await self.memory.record_qa_turn(
                user_id=user_id,
                question=question,
                answer=answer,
                event_id=resolved_event_id,
                citations=[c.model_dump(mode="json") for c in citations],
                session_id=conversation_id,
                trace=memory_trace,
            )
            memory_persisted = True
        else:
            memory_trace.append({
                "backend": "openjiuwen",
                "skipped": "record_qa_turn",
                "reason": "full_abstention_not_written_to_episodic_memory",
            })

        steps = list(final_payload.get("steps") or [])
        steps.append({
            "stage": "consensus_gate",
            "actor": "companion-team",
            "framework": "openjiuwen.Workflow",
            "summary": f"strict binary gate kept {len(kept_sentences)} / dropped {len(abstentions)} sentence(s)",
            "duration_ms": 0.0,
        })
        steps.append({
            "stage": "workflow_complete",
            "actor": "companion-team",
            "framework": "openjiuwen.Workflow",
            "summary": f"workflow state={workflow_state}",
            "duration_ms": workflow_elapsed_ms,
        })

        rails_traces: dict[str, RailExecutionTrace] = {
            "reader": RailExecutionTrace.model_validate(self.reader_rail.snapshot_trace()),
            "verifier": RailExecutionTrace.model_validate(self.verifier_rail.snapshot_trace()),
            "critic": RailExecutionTrace.model_validate(self.critic_rail.snapshot_trace()),
        }
        tool_calls: list[dict[str, Any]] = []
        for rail_name, rail_obj in (
            ("reader", self.reader_rail),
            ("verifier", self.verifier_rail),
            ("critic", self.critic_rail),
        ):
            seen_names: set[str] = set()
            for name in rail_obj.tool_calls_observed:
                if name in seen_names:
                    continue
                seen_names.add(name)
                tool_calls.append({
                    "agent": rail_name,
                    "tool": name,
                    "observed_by": "openjiuwen.AgentRail.after_model_call/after_tool_call",
                })

        agent_cards = []
        for agent, rail in (
            (self.reader, self.reader_rail),
            (self.verifier, self.verifier_rail),
            (self.critic, self.critic_rail),
        ):
            agent_cards.append({
                "id": agent.card.id if agent else "",
                "name": agent.card.name if agent else "",
                "description": agent.card.description if agent else "",
                "registered_tools": [
                    c.name for c in (agent.ability_manager.list() if agent else [])
                ],
                "rail_class": type(rail).__name__,
                "rail_registered_on": rail.rail_registered_on,
                "before_invoke_count": rail.before_invoke_count,
                "after_invoke_count": rail.after_invoke_count,
            })

        execution_mode = self.execution_mode or "openjiuwen_test_model"
        team_audit = TeamAuditTrace(
            execution_mode=execution_mode,  # type: ignore[arg-type]
            workflow_id=self.workflow_id,
            workflow_name="companion-qa-workflow",
            workflow_state=str(workflow_state),
            agent_cards=agent_cards,
            reader_output=str(final_payload.get("reader_output") or ""),
            candidate_sentences=[
                {
                    **c,
                    "verifier": verifier_verdicts.get(int(c["index"]), {}),
                    "critic": critic_verdicts.get(int(c["index"]), {}),
                    "kept": any(int(s["index"]) == int(c["index"]) for s in kept_sentences),
                }
                for c in candidates
            ],
            verifier=verifier_result,
            critic=critic_result,
            consensus={
                "gate": "strict_binary_verifier_and_critic",
                "kept_count": len(kept_sentences),
                "dropped_count": len(abstentions),
                "rail_violations": rail_violations + self.reader_rail.violations,
            },
            abstentions=abstentions,
            rails=rails_traces,
            tool_calls=tool_calls,
            steps=steps,
            memory_trace=memory_trace,
        )
        return QAResponse(
            user_id=user_id,
            question=question,
            event_id=resolved_event_id,
            answer=answer,
            sentences=kept_sentences,
            citations=citations,
            abstentions=abstentions,
            execution_mode=execution_mode,  # type: ignore[arg-type]
            team_audit=team_audit,
            rail_trace=rails_traces["reader"],
            memory_trace=memory_trace,
            memory_persisted=memory_persisted,
            abstained=abstained,
        )


async def build_briefing(
    corpus: AuraTracerCorpus,
    memory: CompanionMemory,
    user_id: str,
    *,
    thresholds: DiffThresholds | None = None,
    limit: int = 100,
    trace: list[dict[str, Any]] | None = None,
) -> BriefingResponse:
    """Build a personalized delta briefing; unchanged events always stay visible."""
    thresholds = thresholds or DiffThresholds()
    local_trace: list[dict[str, Any]] = trace if trace is not None else []
    entries: list[BriefingEntry] = []
    priority = {
        "corrected_since_read": 0,
        "updated_since_read": 1,
        "new_event": 2,
        "unchanged_since_read": 3,
    }
    for ev in corpus.list_events(limit=limit):
        if getattr(ev, "review_state", None):
            continue
        cursor = await memory.get_read_cursor(user_id, ev.id, trace=local_trace)
        diff = compute_version_diff(ev, cursor, thresholds=thresholds)
        top_summary = ""
        if diff.new_facts:
            top_summary = diff.new_facts[0].text
        elif diff.corrections:
            top_summary = diff.corrections[0].text
        elif diff.unchanged_summary:
            top_summary = diff.unchanged_summary
        else:
            top_summary = ev.summary[:240]
        entries.append(BriefingEntry(
            event_id=ev.id,
            title=ev.title,
            category=ev.category,
            news_time=ev.news_time,
            latest_report_at=ev.latest_report_at,
            content_revision=ev.content_revision,
            status=diff.status,
            new_fact_count=len(diff.new_facts),
            correction_count=len(diff.corrections),
            caveat_count=len(diff.caveats),
            excluded_already_read_count=len(diff.excluded_already_read),
            last_read_at=diff.last_read_at,
            last_read_source=diff.last_read_source,
            read_up_to_report_id=diff.read_up_to_report_id,
            cursor_invalidated=diff.cursor_invalidated,
            summary=top_summary,
            top_new_facts=diff.new_facts[:3],
            top_corrections=diff.corrections[:3],
            top_caveats=diff.caveats[:3],
            primary_sources=diff.primary_sources,
            top_excluded_already_read=[
                f for f in diff.excluded_already_read if f.exclusion_reason != "in_read_report"
            ][:3] or diff.excluded_already_read[:2],
        ))
    entries.sort(
        key=lambda e: (
            priority.get(e.status, 9),
            -(int(e.latest_report_at[:4] + e.latest_report_at[5:7] + e.latest_report_at[8:10])
              if len(e.latest_report_at) >= 10 and e.latest_report_at[:4].isdigit()
              else 0),
            e.event_id,
        )
    )
    return BriefingResponse(
        user_id=user_id,
        generated_at=_now_iso(),
        total_events=len(entries),
        new_fact_count=sum(e.new_fact_count for e in entries),
        correction_count=sum(e.correction_count for e in entries),
        caveat_count=sum(e.caveat_count for e in entries),
        excluded_already_read_count=sum(e.excluded_already_read_count for e in entries),
        entries=entries,
        memory_trace=local_trace,
    )
