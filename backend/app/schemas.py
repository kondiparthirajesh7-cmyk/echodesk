"""Pydantic schemas for EchoDesk API requests and responses."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class XRaySpan(BaseModel):
    """Phrase in an agent reply traced back to a Hindsight memory."""

    phrase: str
    memory_id: str
    memory_text: str
    memory_date: str | None = None
    memory_type: str = "world"


class RecalledMemory(BaseModel):
    """Normalized memory returned from Hindsight recall or list_memories."""

    id: str
    text: str
    type: str = "world"
    date: str | None = None
    entities: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    score: float | None = None


class MessageOut(BaseModel):
    """Serialized conversation message."""

    id: str
    ticket_id: str
    customer_id: str
    role: Literal["customer", "agent"]
    content: str
    xray_spans: list[XRaySpan] = Field(default_factory=list)
    recalled_memory_ids: list[str] = Field(default_factory=list)
    time_travel_content: str | None = None
    feedback_outcome: Literal["worked", "failed"] | None = None
    feedback_solution: str | None = None
    created_at: str


class TicketOut(BaseModel):
    """Ticket summary with messages."""

    id: str
    customer_id: str
    subject: str
    status: str
    created_at: str
    updated_at: str
    messages: list[MessageOut] = Field(default_factory=list)


class CustomerSummary(BaseModel):
    """Customer card summary for the switcher."""

    id: str
    name: str
    email: str
    company: str
    plan: str
    location: str
    bank_id: str
    avatar_initials: str
    memory_wiped_at: str | None = None
    latest_frustration_score: int = 0
    latest_sentiment: str = "calm"
    pending_contradictions: int = 0


class CustomerDetail(CustomerSummary):
    """Full customer record with preferences and tickets."""

    preferences: dict[str, Any] = Field(default_factory=dict)
    tickets: list[TicketOut] = Field(default_factory=list)


class ChatRequest(BaseModel):
    """Incoming customer message payload."""

    customer_id: str
    message: str = Field(..., min_length=1, max_length=4000)
    ticket_id: str | None = None


class ContradictionOut(BaseModel):
    """Flagged conflict between stored facts and a new customer claim."""

    id: str
    customer_id: str
    message_id: str | None = None
    field_name: str
    existing_fact: str
    new_claim: str
    status: Literal["pending", "confirmed_new", "kept_old"]
    resolved_at: str | None = None
    created_at: str


class ContradictionResolveRequest(BaseModel):
    """Agent decision on a flagged contradiction."""

    choice: Literal["use_new", "keep_existing"]


class FrustrationSnapshotOut(BaseModel):
    """Single frustration measurement for a customer visit."""

    id: str
    score: int
    sentiment_label: str
    signals: list[str] = Field(default_factory=list)
    created_at: str


class ChatResponse(BaseModel):
    """Agent reply plus memory attribution and telemetry."""

    ticket_id: str
    customer_message: MessageOut
    agent_message: MessageOut
    recalled_memories: list[RecalledMemory] = Field(default_factory=list)
    hindsight_status: str = "connected"
    new_contradiction: ContradictionOut | None = None
    frustration_snapshot: FrustrationSnapshotOut | None = None


class FeedbackRequest(BaseModel):
    """Outcome feedback for 'Did this fix it?'."""

    outcome: Literal["worked", "failed"]
    solution_label: str | None = None


class FeedbackResponse(BaseModel):
    """Updated message and retained feedback confirmation."""

    message_id: str
    outcome: Literal["worked", "failed"]
    solution_label: str
    retained_to_hindsight: bool


class TimeTravelResponse(BaseModel):
    """Side-by-side comparison of memory-ON vs memory-OFF reply."""

    message_id: str
    customer_prompt: str
    memory_on_reply: str
    memory_off_reply: str
    memories_used_count: int


class FixConfidenceItem(BaseModel):
    """Time-decayed confidence score for a past solution."""

    solution_key: str
    solution_label: str
    confidence_pct: float
    worked_count: int
    failed_count: int
    last_outcome: Literal["worked", "failed"]
    last_used_at: str
    recommendation: Literal["proven", "mixed", "avoid"]


class FrustrationRadarOut(BaseModel):
    """Cross-visit frustration trend and churn risk flag."""

    current_score: int
    sentiment_label: str
    at_risk: bool
    trend_delta: int
    history: list[FrustrationSnapshotOut] = Field(default_factory=list)


class PreCallBriefingOut(BaseModel):
    """10-second summary generated via Hindsight reflect."""

    who_they_are: str
    recurring_issues: list[str] = Field(default_factory=list)
    what_works: list[str] = Field(default_factory=list)
    what_to_avoid: list[str] = Field(default_factory=list)
    source: Literal["hindsight_reflect", "sqlite_fallback", "empty"] = "hindsight_reflect"


class BriefingBundleOut(BaseModel):
    """Complete Agent Briefing Panel payload."""

    customer_id: str
    briefing: PreCallBriefingOut
    fix_confidence: list[FixConfidenceItem] = Field(default_factory=list)
    frustration_radar: FrustrationRadarOut
    contradictions: list[ContradictionOut] = Field(default_factory=list)


class ConstellationNode(BaseModel):
    """Node in the customer's Memory Constellation graph."""

    id: str
    label: str
    full_text: str
    category: Literal["anchor", "issue", "preference", "fix_worked", "fix_failed", "profile"]
    date: str | None = None
    confidence_pct: float | None = None
    entities: list[str] = Field(default_factory=list)


class ConstellationEdge(BaseModel):
    """Edge linking memory nodes in the Constellation."""

    source: str
    target: str
    relation: str


class ConstellationOut(BaseModel):
    """Full Memory Constellation graph payload."""

    customer_id: str
    bank_id: str
    source: Literal["hindsight", "sqlite_fallback", "wiped"]
    nodes: list[ConstellationNode] = Field(default_factory=list)
    edges: list[ConstellationEdge] = Field(default_factory=list)


class ForgetMeResponse(BaseModel):
    """Confirmation of deleting a customer's memory bank."""

    customer_id: str
    bank_id: str
    bank_deleted: bool
    wiped_at: str


class HealthResponse(BaseModel):
    """System connectivity status."""

    status: str
    database: str
    groq_configured: bool
    hindsight_connected: bool
    hindsight_url: str
