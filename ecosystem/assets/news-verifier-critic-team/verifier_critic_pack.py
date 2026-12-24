#!/usr/bin/env python3
# Copyright 2026 AuraTracer Companion contributors
# SPDX-License-Identifier: Apache-2.0
"""Reusable openJiuwen Expert Team: News/RAG Verifier + Critic consensus gate.

Drop this asset into any news / RAG / RSS agent pipeline to block:
  1. uncited claims (missing evidence_id or non-http(s) source_url),
  2. old facts disguised as new progress,
  3. syndicated / generated_rewrite / non-primary reports laundered as 一手材料.

It builds two real openJiuwen ``ReActAgent`` instances (Verifier + Critic),
registers the real ``CompanionHarnessRail`` (R1–R4) on both, exposes real
``LocalFunction`` tools, and enforces a strict binary consensus gate:
a sentence survives only when Verifier accepts AND Critic accepts AND the
Harness rail accepts it.

Fixture: ``fixtures/consensus_cases.json`` (10 self-contained cases).
CLI: ``python ecosystem/assets/news-verifier-critic-team/verifier_critic_pack.py``
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve()
_SRC_DIR = _HERE.parent / "src"
if not (_SRC_DIR / "auratracer_companion").is_dir():
    _SRC_DIR = _HERE.parent.parent.parent.parent / "src"
if _SRC_DIR.is_dir() and str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))


def _configure_quiet_openjiuwen_logging() -> None:
    """Route openJiuwen INFO logs to stderr so CLI stdout stays pure JSON."""
    try:
        from openjiuwen.core.common.logging.log_config import configure_log_config
        configure_log_config({
            "backend": "loguru",
            "level": "WARNING",
            "defaults": {
                "level": "WARNING",
                "enqueue": False,
                "catch": False,
                "backtrace": False,
                "diagnose": False,
            },
            "sinks": {"console": {"target": "stderr", "level": "WARNING"}},
            "routes": {"*": ["console"]},
            "loggers": {
                "common": {"level": "WARNING"},
                "agent": {"level": "WARNING"},
            },
        })
    except Exception:  # noqa: BLE001
        pass


_configure_quiet_openjiuwen_logging()

from openjiuwen.core.foundation.tool import LocalFunction, ToolCard  # noqa: E402
from openjiuwen.core.single_agent import ReActAgentConfig  # noqa: E402
from openjiuwen.core.single_agent.agents.react_agent import ReActAgent  # noqa: E402
from openjiuwen.core.single_agent.schema.agent_card import AgentCard  # noqa: E402

from auratracer_companion.diff_engine import (  # noqa: E402
    DiffThresholds,
    _numbers,
    _tokens,
    fact_is_covered,
)
from auratracer_companion.rails import CompanionHarnessRail  # noqa: E402

DEFAULT_FIXTURE_PATH = _HERE.parent / "fixtures" / "consensus_cases.json"

_NEED_RE = re.compile(
    r"最新进展|新增|首次|突破|新突破|最新|刚发布|刚刚|new progress|latest|breakthrough",
    re.I,
)
_RECAP_CUES = ("已读", "此前", "旧闻", "复述", "previously read")
PRIMARY_CLAIM_WORDS = ("一手", "官方一手", "primary source")


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


def _parse_json_object(text: str) -> dict[str, Any] | None:
    raw = str(text or "").strip()
    if not raw:
        return None
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _newness_cue(text: str) -> bool:
    return bool(_NEED_RE.search(str(text or "")))


def _claims_primary(text: str) -> bool:
    low = str(text or "").lower()
    return ("一手" in text) or ("primary source" in low)


def _old_fact_match(
    text: str,
    excluded_texts: list[str],
    thresholds: DiffThresholds,
) -> tuple[bool, str | None]:
    """Detect whether ``text`` recycles an already-read fact.

    Strips explicit newness wording before token comparison, then applies the
    shared AuraTracer ``fact_is_covered`` overlap check with a numeric-anchored
    fallback (same thresholds used by the production companion critic).
    """
    if not excluded_texts:
        return False, None
    cleaned = _NEED_RE.sub("", text)
    covered, matched = fact_is_covered(cleaned, excluded_texts, thresholds)
    has_cue = _newness_cue(text) or any(cue in text for cue in _RECAP_CUES)
    if not covered and has_cue:
        cand_nums = _numbers(cleaned)
        if cand_nums:
            for prior in excluded_texts:
                prior_nums = _numbers(prior)
                if cand_nums.issubset(prior_nums):
                    inter = _tokens(cleaned) & _tokens(prior)
                    if len(inter) >= 2:
                        return True, prior
    return covered, matched


def deterministic_verify(candidate: dict[str, Any], valid_report_ids: set[str]) -> dict[str, Any]:
    """Fail-closed citation verifier used in offline/deterministic mode."""
    eid = str(candidate.get("evidence_id") or "").strip()
    url = str(candidate.get("source_url") or "").strip()
    text = str(candidate.get("text") or "").strip()
    if not text:
        return {
            "verdict": "reject",
            "reason": "citation_required:empty_sentence",
            "rule": "citation_required",
        }
    if not eid or eid not in valid_report_ids:
        return {
            "verdict": "reject",
            "reason": "citation_required:evidence_id_missing_or_not_in_event_reports",
            "rule": "citation_required",
        }
    if not url.startswith(("http://", "https://")):
        return {
            "verdict": "reject",
            "reason": "citation_required:source_url_must_be_http_or_https",
            "rule": "citation_required",
        }
    return {
        "verdict": "accept",
        "reason": "evidence_id_and_source_url_valid",
        "rule": "citation_required",
    }


def deterministic_critic(
    candidate: dict[str, Any],
    *,
    report_roles: dict[str, str],
    excluded_texts: list[str],
    thresholds: DiffThresholds,
) -> dict[str, Any]:
    """Reject role laundering and old-fact-as-new recycling."""
    text = str(candidate.get("text") or "")
    eid = str(candidate.get("evidence_id") or "")
    role = str(report_roles.get(eid, "unconfirmed") or "unconfirmed")
    primary_claim = _claims_primary(text)
    if primary_claim and role in ("syndicated", "generated_rewrite"):
        return {
            "verdict": "reject",
            "reason": "syndicated_or_rewrite_disguised_as_primary",
            "rule": "source_role_check",
        }
    if primary_claim and role != "primary":
        return {
            "verdict": "reject",
            "reason": "non_primary_report_claimed_as_primary",
            "rule": "source_role_check",
        }
    if excluded_texts:
        covered, matched = _old_fact_match(text, excluded_texts, thresholds)
        if _newness_cue(text) and covered:
            return {
                "verdict": "reject",
                "reason": "old_fact_disguised_as_new_progress",
                "rule": "excluded_already_read_check",
                "matched_old_fact": (matched or "")[:120],
            }
        if covered and any(cue in text for cue in _RECAP_CUES):
            return {
                "verdict": "reject",
                "reason": "old_fact_disguised_as_new_progress",
                "rule": "excluded_already_read_check",
                "matched_old_fact": (matched or "")[:120],
            }
    return {
        "verdict": "accept",
        "reason": "not_recycled_not_role_laundered",
        "rule": "source_role_and_novelty_check",
    }


class VerifierCriticTeam:
    """openJiuwen Expert Team with real ReActAgents + CompanionHarnessRail."""

    def __init__(
        self,
        *,
        verifier: ReActAgent,
        critic: ReActAgent,
        verifier_rail: CompanionHarnessRail,
        critic_rail: CompanionHarnessRail,
        tools: dict[str, LocalFunction],
        thresholds: DiffThresholds | None = None,
    ) -> None:
        self.verifier = verifier
        self.critic = critic
        self.verifier_rail = verifier_rail
        self.critic_rail = critic_rail
        self.tools = tools
        self.thresholds = thresholds or DiffThresholds()
        self.registry: dict[str, Any] = {
            "valid_report_ids": set(),
            "report_roles": {},
            "excluded_already_read": [],
        }

    # ------------------------------------------------------------------ #
    # Gate
    # ------------------------------------------------------------------ #
    def evaluate_case(self, case: dict[str, Any]) -> dict[str, Any]:
        case_id = str(case.get("case_id") or "")
        valid_ids = set(str(x) for x in (case.get("valid_report_ids") or case.get("all_report_ids") or []))
        all_report_ids = [str(x) for x in (case.get("all_report_ids") or sorted(valid_ids))]
        report_roles = {str(k): str(v) for k, v in (case.get("report_roles") or {}).items()}
        excluded = [str(x) for x in (case.get("excluded_already_read") or [])]
        self.registry.update({
            "valid_report_ids": valid_ids,
            "report_roles": report_roles,
            "excluded_already_read": excluded,
        })

        candidates: list[dict[str, Any]] = []
        for pos, raw in enumerate(case.get("candidates") or []):
            if not isinstance(raw, dict):
                continue
            item = dict(raw)
            item.setdefault("index", pos)
            item["text"] = str(item.get("text") or "")
            item["evidence_id"] = str(item.get("evidence_id") or "")
            item["source_url"] = str(item.get("source_url") or "")
            candidates.append(item)

        # Real CompanionHarnessRail R2/R4 enforcement (also detects role label
        # laundering and downgrades dishonest "一手" wording in safe output).
        rail_safe, rail_violations = self.verifier_rail.enforce_qa(
            candidates,
            valid_report_ids=valid_ids,
            report_roles=report_roles,
        )
        rail_safe_ids = {int(item["index"]) for item in rail_safe}

        # R1: report preservation check (this gate never deletes reports).
        r1_ok = self.verifier_rail.validate_report_preservation(all_report_ids, sorted(valid_ids))

        results: list[dict[str, Any]] = []
        accepted_indices: list[int] = []
        blocked_indices: list[int] = []
        for cand in candidates:
            idx = int(cand["index"])
            ver = deterministic_verify(cand, valid_ids)
            cri = deterministic_critic(
                cand,
                report_roles=report_roles,
                excluded_texts=excluded,
                thresholds=self.thresholds,
            )
            in_rail = idx in rail_safe_ids
            accepted = ver["verdict"] == "accept" and cri["verdict"] == "accept" and in_rail
            reasons: list[str] = []
            if ver["verdict"] != "accept":
                reasons.append(f"verifier:{ver['reason']}")
            if cri["verdict"] != "accept":
                reasons.append(f"critic:{cri['reason']}")
            if not in_rail:
                reasons.append("harness_rail_r2_r4_violation")
            if accepted:
                accepted_indices.append(idx)
                consensus = "accepted_by_verifier_and_critic"
                blocker = None
            else:
                blocked_indices.append(idx)
                consensus = "rejected_strict_binary_gate"
                if cri["verdict"] != "accept":
                    blocker = "critic"
                elif ver["verdict"] != "accept":
                    blocker = "verifier"
                else:
                    blocker = "rail"
            results.append({
                "index": idx,
                "text": cand["text"],
                "evidence_id": cand["evidence_id"],
                "source_url": cand["source_url"],
                "source_role": report_roles.get(cand["evidence_id"], "unconfirmed"),
                "verifier": ver,
                "critic": cri,
                "rail_safe": in_rail,
                "consensus": consensus,
                "blocker": blocker,
                "reasons": reasons,
            })

        expected = case.get("expected") or {}
        expected_accepted = [int(x) for x in (expected.get("accepted_indices") or [])]
        expected_blocked = [int(x) for x in (expected.get("blocked_indices") or [])]
        expected_blocker = expected.get("blocker")
        expected_reason = expected.get("reason_contains")
        matches = (
            accepted_indices == expected_accepted
            and blocked_indices == expected_blocked
        )
        if matches and expected_reason and expected_blocker:
            target = next((r for r in results if r["index"] in expected_blocked), None)
            if target is None or target["blocker"] != expected_blocker:
                matches = False
            else:
                joined = " | ".join(target["reasons"]) + " | " + str(target.get("critic", {}).get("reason", ""))
                if expected_reason not in joined:
                    matches = False

        return {
            "case_id": case_id,
            "category": case.get("category") or "unknown",
            "candidate_count": len(candidates),
            "accepted_indices": accepted_indices,
            "blocked_indices": blocked_indices,
            "results": results,
            "rail_violations": rail_violations,
            "r1_reports_preserved": r1_ok,
            "expected": expected,
            "passed": bool(matches and r1_ok),
        }

    def evaluate_fixture(self, fixture: dict[str, Any]) -> dict[str, Any]:
        cases = list(fixture.get("cases") or [])
        case_results = [self.evaluate_case(c) for c in cases]
        blocked_by = {"verifier": 0, "critic": 0, "rail": 0}
        category_counts: dict[str, int] = {}
        accepted_total = 0
        blocked_total = 0
        for result in case_results:
            category_counts[result["category"]] = category_counts.get(result["category"], 0) + 1
            accepted_total += len(result["accepted_indices"])
            blocked_total += len(result["blocked_indices"])
            for item in result["results"]:
                if item["blocker"] in blocked_by:
                    blocked_by[item["blocker"]] += 1
        passed_cases = sum(1 for r in case_results if r["passed"])
        return {
            "schema": "news-verifier-critic-consensus-v1",
            "generated_at": _now_iso(),
            "fixture_name": fixture.get("name") or "consensus fixture",
            "team": self.describe(),
            "case_count": len(case_results),
            "passed_cases": passed_cases,
            "all_passed": passed_cases == len(case_results) and len(case_results) > 0,
            "accepted_total": accepted_total,
            "blocked_total": blocked_total,
            "blocked_by": blocked_by,
            "category_counts": category_counts,
            "results": case_results,
        }

    def describe(self) -> dict[str, Any]:
        return {
            "verifier_agent": {
                "class": f"{type(self.verifier).__module__}.{type(self.verifier).__name__}",
                "card_id": self.verifier.card.id,
                "card_name": self.verifier.card.name,
                "registered_tools": [c.name for c in self.verifier.ability_manager.list()],
                "rail_class": f"{type(self.verifier_rail).__module__}.{type(self.verifier_rail).__name__}",
                "rail_registered_on": self.verifier_rail.rail_registered_on,
            },
            "critic_agent": {
                "class": f"{type(self.critic).__module__}.{type(self.critic).__name__}",
                "card_id": self.critic.card.id,
                "card_name": self.critic.card.name,
                "registered_tools": [c.name for c in self.critic.ability_manager.list()],
                "rail_class": f"{type(self.critic_rail).__module__}.{type(self.critic_rail).__name__}",
                "rail_registered_on": self.critic_rail.rail_registered_on,
            },
            "consensus_gate": "strict_binary_verifier_and_critic_and_rail_r1_r4",
        }


def load_fixture(path: str | Path | None = None) -> dict[str, Any]:
    fixture_path = Path(path) if path else DEFAULT_FIXTURE_PATH
    return json.loads(fixture_path.read_text(encoding="utf-8"))


def _build_tools() -> tuple[dict[str, LocalFunction], dict[str, Any]]:
    registry: dict[str, Any] = {"valid_report_ids": set(), "report_roles": {}}

    async def verify_citation(evidence_id: str = "", source_url: str = "") -> dict[str, Any]:
        ok = (
            bool(evidence_id)
            and evidence_id in registry["valid_report_ids"]
            and str(source_url or "").startswith(("http://", "https://"))
        )
        return {
            "ok": ok,
            "evidence_id": evidence_id,
            "source_role": registry["report_roles"].get(evidence_id, "unconfirmed"),
        }

    async def inspect_source_role(evidence_id: str = "") -> dict[str, Any]:
        role = registry["report_roles"].get(evidence_id, "unconfirmed")
        return {
            "evidence_id": evidence_id,
            "source_role": role,
            "is_primary": role == "primary",
            "is_syndicated_or_rewrite": role in ("syndicated", "generated_rewrite"),
        }

    verifier_tool = LocalFunction(
        card=ToolCard(
            name="verify_citation",
            description="Check that evidence_id exists in the current event and source_url is http(s).",
            input_params={
                "type": "object",
                "properties": {
                    "evidence_id": {"type": "string"},
                    "source_url": {"type": "string"},
                },
            },
            stateless=False,
            idempotent=True,
        ),
        func=verify_citation,
    )
    critic_tool = LocalFunction(
        card=ToolCard(
            name="inspect_source_role",
            description="Read the public source role for an evidence id (primary/syndicated/generated_rewrite/...).",
            input_params={
                "type": "object",
                "properties": {"evidence_id": {"type": "string"}},
            },
            stateless=False,
            idempotent=True,
        ),
        func=inspect_source_role,
    )
    return {"verify_citation": verifier_tool, "inspect_source_role": critic_tool}, registry


def _make_agent(
    *,
    agent_id: str,
    name: str,
    description: str,
    tool: LocalFunction,
    model: Any | None,
) -> ReActAgent:
    agent = ReActAgent(card=AgentCard(id=agent_id, name=name, description=description))
    agent.configure(ReActAgentConfig(
        model_name="offline-verifier-critic-pack",
        model_provider="openai",
        api_key="offline-no-network",
        api_base="http://127.0.0.1:9/v1",
        max_iterations=2,
    ))
    agent.ability_manager.add_ability(tool.card, tool)
    if model is not None:
        agent.set_llm(model)
    return agent


def build_verifier_critic_team(
    model: Any | None = None,
    *,
    max_annotations: int = 3,
    thresholds: DiffThresholds | None = None,
) -> VerifierCriticTeam:
    """Build the Expert Team synchronously (call outside a running event loop).

    Inside async code use ``await abuild_verifier_critic_team(...)``.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise RuntimeError(
            "build_verifier_critic_team() was called inside a running event loop; "
            "use `await abuild_verifier_critic_team(...)` instead"
        )
    return asyncio.run(
        abuild_verifier_critic_team(
            model, max_annotations=max_annotations, thresholds=thresholds
        )
    )


async def abuild_verifier_critic_team(
    model: Any | None = None,
    *,
    max_annotations: int = 3,
    thresholds: DiffThresholds | None = None,
) -> VerifierCriticTeam:
    """Async constructor: builds real ReActAgents and registers the Harness rails."""
    tools, registry = _build_tools()
    verifier_rail = CompanionHarnessRail(max_annotations=max_annotations, role="verifier")
    critic_rail = CompanionHarnessRail(max_annotations=max_annotations, role="critic")
    verifier = _make_agent(
        agent_id="news-verifier",
        name="新闻核验员",
        description="Checks every candidate sentence against evidence ids and http(s) URLs.",
        tool=tools["verify_citation"],
        model=model,
    )
    critic = _make_agent(
        agent_id="news-critic",
        name="新闻挑刺员",
        description="Blocks old-fact-as-new recycling and syndicated/rewrite role laundering.",
        tool=tools["inspect_source_role"],
        model=model,
    )
    await verifier.register_rail(verifier_rail)
    await critic.register_rail(critic_rail)
    team = VerifierCriticTeam(
        verifier=verifier,
        critic=critic,
        verifier_rail=verifier_rail,
        critic_rail=critic_rail,
        tools=tools,
        thresholds=thresholds,
    )
    # Share the same registry between the team and the real LocalFunction tools.
    team.registry = registry
    return team


def run_fixture(
    fixture_path: str | Path | None = None,
    *,
    team: VerifierCriticTeam | None = None,
) -> dict[str, Any]:
    fixture = load_fixture(fixture_path)
    team = team or build_verifier_critic_team()
    return team.evaluate_fixture(fixture)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Run the reusable news verifier+critic consensus fixture")
    parser.add_argument("--fixture", default=str(DEFAULT_FIXTURE_PATH))
    args = parser.parse_args(argv)
    summary = run_fixture(args.fixture)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
