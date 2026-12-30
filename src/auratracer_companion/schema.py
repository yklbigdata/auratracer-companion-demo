"""Pydantic v2 data models for the AuraTracer Companion («伴读») agent.

All models describe *public event projections* only. They intentionally have no
``content_text`` field: original full article bodies are never read, cached, or
returned by this package.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SourceRole(str, Enum):
    """Modern source-role taxonomy for a report inside an event cluster."""

    primary = "primary"
    reported_evidence = "reported_evidence"
    commentary = "commentary"
    syndicated = "syndicated"
    unconfirmed = "unconfirmed"
    generated_rewrite = "generated_rewrite"


SOURCE_ROLE_LABELS: dict[str, str] = {
    "primary": "一手材料",
    "reported_evidence": "原始证据报道",
    "commentary": "评论分析",
    "syndicated": "转载",
    "unconfirmed": "未证实/待核",
    "generated_rewrite": "自动改写/传播记录",
}


def _coerce_source_role(value: Any) -> SourceRole:
    if isinstance(value, SourceRole):
        return value
    if hasattr(value, "value"):
        value = value.value
    raw = str(value or "").strip().lower()
    try:
        return SourceRole(raw)
    except ValueError:
        # Legacy / unknown roles are treated conservatively as unconfirmed.
        return SourceRole.unconfirmed


class ReportRecord(BaseModel):
    """Public metadata for one report in an event cluster.

    Deliberately excludes full-text fields. ``cited_excerpts`` are short public
    excerpts present in the seed/projection, never full article bodies.
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    id: str
    title: str = ""
    url: str = ""
    canonical_url: str = ""
    source_name: str = ""
    domain: str = ""
    published: str = ""
    fetched_at: str = ""
    source_role: SourceRole = SourceRole.unconfirmed
    role_label: str = ""
    lang: str = ""
    item_ids: list[str] = Field(default_factory=list)
    cite_num: int | None = None
    links: list[dict[str, Any]] = Field(default_factory=list)
    cited_excerpts: list[dict[str, Any]] = Field(default_factory=list)
    identity_basis: str = ""
    summary: str | None = None

    @field_validator("source_role", mode="before")
    @classmethod
    def _validate_role(cls, value: Any) -> SourceRole:
        return _coerce_source_role(value)


class EventRecord(BaseModel):
    """Public multi-source event projection."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    id: str
    title: str = ""
    summary: str = ""
    category: str = ""
    category_id: str = ""
    news_time: str = ""
    first_report_at: str = ""
    latest_report_at: str = ""
    content_revision: str = ""
    projection_revision: str = ""
    presentation_revision: str = ""
    content_kind: str = ""
    content_kind_label: str = ""
    report_count: int = 0
    publisher_count: int = 0
    entities: list[str] = Field(default_factory=list)
    source_roles: dict[str, SourceRole] = Field(default_factory=dict)
    reports: list[ReportRecord] = Field(default_factory=list)
    reading_points: list[Any] = Field(default_factory=list)
    structured: dict[str, Any] | None = None
    article_sections: list[dict[str, Any]] = Field(default_factory=list)
    article_takeaways: list[dict[str, Any]] = Field(default_factory=list)
    article_tables: list[Any] = Field(default_factory=list)
    corrections: list[Any] = Field(default_factory=list)
    disagreements: list[Any] = Field(default_factory=list)
    substantive_updates: list[Any] = Field(default_factory=list)
    evidence_refs: list[dict[str, Any]] = Field(default_factory=list)
    event_versions: list[dict[str, Any]] = Field(default_factory=list)
    language_counts: dict[str, int] = Field(default_factory=dict)
    daily_reports: dict[str, int] = Field(default_factory=dict)
    ai_relevant: bool = True
    editorial_importance: int = 0
    review_state: str | None = None

    @field_validator("source_roles", mode="before")
    @classmethod
    def _validate_source_roles(cls, value: Any) -> dict[str, SourceRole]:
        if not isinstance(value, dict):
            return {}
        return {str(k): _coerce_source_role(v) for k, v in value.items()}


class ReadCursor(BaseModel):
    """Last-read version cursor persisted per user/event via openJiuwen memory."""

    model_config = ConfigDict(extra="ignore")

    user_id: str
    event_id: str
    seen_revision: str = ""
    seen_report_ids: list[str] = Field(default_factory=list)
    seen_facts: list[str] = Field(default_factory=list)
    read_at: str = ""
    source_item_id: str = ""
    source_name: str = ""
    up_to_report_id: str | None = None


class DiffFact(BaseModel):
    """An evidence-grounded claim used in version diffs, annotations, and QA."""

    model_config = ConfigDict(extra="ignore")

    claim_id: str
    text: str
    evidence_id: str
    source_name: str = ""
    source_url: str = ""
    source_role: SourceRole = SourceRole.unconfirmed
    source_role_label: str = ""
    published_at: str = ""
    is_caveat: bool = False
    is_correction: bool = False
    is_self_reported: bool = False
    evidence_ids: list[str] = Field(default_factory=list)
    matched_claim_id: str | None = None
    matched_report_id: str | None = None
    exclusion_reason: str | None = None
    reason: str | None = None


class VersionDiff(BaseModel):
    """Structured delta between a user's read cursor and latest event state."""

    model_config = ConfigDict(extra="ignore")

    event_id: str
    event_title: str
    event_summary: str = ""
    status: Literal[
        "new_event",
        "updated_since_read",
        "corrected_since_read",
        "unchanged_since_read",
    ] = "new_event"
    current_revision: str = ""
    last_read_revision: str = ""
    last_read_at: str = ""
    last_read_source: str = ""
    read_up_to_report_id: str | None = None
    read_report_ids: list[str] = Field(default_factory=list)
    new_report_ids: list[str] = Field(default_factory=list)
    cursor_invalidated: bool = False
    cursor_invalidation_reason: str | None = None
    new_facts: list[DiffFact] = Field(default_factory=list)
    corrections: list[DiffFact] = Field(default_factory=list)
    caveats: list[DiffFact] = Field(default_factory=list)
    primary_sources: list[dict[str, Any]] = Field(default_factory=list)
    excluded_already_read: list[DiffFact] = Field(default_factory=list)
    unchanged_summary: str = ""


class InlineAnnotation(BaseModel):
    """One semantic inline HTML annotation (``small`` / ``ins`` / ``sup``)."""

    model_config = ConfigDict(extra="ignore")

    kind: Literal["already_read", "new_fact", "caveat"]
    tag: Literal["small", "ins", "sup"]
    text: str
    evidence_id: str
    source_name: str = ""
    source_url: str = ""
    note: str = ""
    html: str = ""


class Citation(BaseModel):
    """Validated evidence citation attached to a verified answer sentence."""

    model_config = ConfigDict(extra="ignore")

    evidence_id: str
    source_name: str = ""
    source_url: str = ""
    source_role: str = "unconfirmed"
    source_role_label: str = ""
    published_at: str = ""
    title: str = ""


class BriefingEntry(BaseModel):
    """One event in a user's personalized delta briefing."""

    model_config = ConfigDict(extra="ignore")

    event_id: str
    title: str
    category: str = ""
    news_time: str = ""
    latest_report_at: str = ""
    content_revision: str = ""
    status: str = "new_event"
    new_fact_count: int = 0
    correction_count: int = 0
    caveat_count: int = 0
    excluded_already_read_count: int = 0
    last_read_at: str = ""
    last_read_source: str = ""
    read_up_to_report_id: str | None = None
    cursor_invalidated: bool = False
    summary: str = ""
    top_new_facts: list[DiffFact] = Field(default_factory=list)
    top_corrections: list[DiffFact] = Field(default_factory=list)
    top_caveats: list[DiffFact] = Field(default_factory=list)
    primary_sources: list[dict[str, Any]] = Field(default_factory=list)
    top_excluded_already_read: list[DiffFact] = Field(default_factory=list)


class BriefingResponse(BaseModel):
    """Personalized delta briefing response."""

    model_config = ConfigDict(extra="ignore")

    user_id: str
    generated_at: str
    total_events: int = 0
    new_fact_count: int = 0
    correction_count: int = 0
    caveat_count: int = 0
    excluded_already_read_count: int = 0
    entries: list[BriefingEntry] = Field(default_factory=list)
    memory_trace: list[dict[str, Any]] = Field(default_factory=list)


class RailExecutionTrace(BaseModel):
    """Real openJiuwen AgentRail lifecycle counters captured from the runtime."""

    model_config = ConfigDict(extra="ignore")

    rail_class: str = "CompanionHarnessRail"
    rail_registered_on: str = ""
    agent_card_id: str = ""
    agent_card_name: str = ""
    before_invoke_count: int = 0
    after_invoke_count: int = 0
    before_model_call_count: int = 0
    after_model_call_count: int = 0
    before_tool_call_count: int = 0
    after_tool_call_count: int = 0
    blocked_sentences: int = 0
    blocked_annotations: int = 0
    truncated_annotations: int = 0
    tool_calls_observed: list[str] = Field(default_factory=list)
    hooks_observed: list[str] = Field(default_factory=list)
    violations: list[str] = Field(default_factory=list)


class TeamAuditTrace(BaseModel):
    """Audit of the openJiuwen Workflow + Verifier/Critic consensus gate."""

    model_config = ConfigDict(extra="ignore")

    execution_mode: Literal["openjiuwen_live_llm", "openjiuwen_test_model"] = (
        "openjiuwen_test_model"
    )
    workflow_id: str = ""
    workflow_name: str = ""
    workflow_state: str = ""
    agent_cards: list[dict[str, Any]] = Field(default_factory=list)
    reader_output: str = ""
    candidate_sentences: list[dict[str, Any]] = Field(default_factory=list)
    verifier: dict[str, Any] = Field(default_factory=dict)
    critic: dict[str, Any] = Field(default_factory=dict)
    consensus: dict[str, Any] = Field(default_factory=dict)
    abstentions: list[dict[str, Any]] = Field(default_factory=list)
    rails: dict[str, RailExecutionTrace] = Field(default_factory=dict)
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    steps: list[dict[str, Any]] = Field(default_factory=list)
    memory_trace: list[dict[str, Any]] = Field(default_factory=list)


class QAResponse(BaseModel):
    """Tool-calling Q&A response with citations, abstentions and audit traces."""

    model_config = ConfigDict(extra="ignore")

    user_id: str
    question: str
    event_id: str | None = None
    answer: str = ""
    sentences: list[dict[str, Any]] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    abstentions: list[dict[str, Any]] = Field(default_factory=list)
    execution_mode: Literal["openjiuwen_live_llm", "openjiuwen_test_model"] = (
        "openjiuwen_test_model"
    )
    team_audit: TeamAuditTrace = Field(default_factory=TeamAuditTrace)
    rail_trace: RailExecutionTrace = Field(default_factory=RailExecutionTrace)
    memory_trace: list[dict[str, Any]] = Field(default_factory=list)
    memory_persisted: bool = False
    abstained: bool = False


class OPMLSourceMetric(BaseModel):
    """Per-feed metric; strictly separates match_count from sample_size."""

    model_config = ConfigDict(extra="ignore")

    feed_title: str
    feed_url: str
    domain: str
    match_count: int = 0
    sample_size: int = 0
    median_lag_minutes: float | None = None
    rating: Literal["rated", "insufficient_sample", "no_match"] = "no_match"
    min_sample: int = 3
    window_days: int = 30
    note: str = ""
    matched_event_ids: list[str] = Field(default_factory=list)
    examples: list[dict[str, Any]] = Field(default_factory=list)


class OPMLAuditResponse(BaseModel):
    """Result of an OPML source-lag audit against the public corpus."""

    model_config = ConfigDict(extra="ignore")

    generated_at: str
    anchor_time: str = ""
    window_days: int = 30
    min_sample: int = 3
    feed_count: int = 0
    duplicates_removed: int = 0
    warnings: list[str] = Field(default_factory=list)
    metrics: list[OPMLSourceMetric] = Field(default_factory=list)
    total_match_count: int = 0
    total_sample_size: int = 0
    contract: dict[str, Any] = Field(default_factory=dict)
