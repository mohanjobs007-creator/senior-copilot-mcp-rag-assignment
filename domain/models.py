from enum import StrEnum
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Strict(BaseModel):
    """Base for every domain model: unknown fields are errors, not silently ignored."""

    model_config = ConfigDict(extra="forbid")


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlarmState(StrEnum):
    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    CLEARED = "cleared"


class TicketStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class Asset(Strict):
    asset_id: str
    name: str
    tag: str
    asset_type: str
    site: str
    unit: str
    area: str | None = None
    criticality: str | None = None
    aliases: list[str] = Field(default_factory=list)


class Alarm(Strict):
    alarm_id: str
    asset_id: str
    alarm_name: str
    severity: Severity
    state: AlarmState
    start_time: AwareDatetime
    acknowledged_time: AwareDatetime | None = None
    end_time: AwareDatetime | None = None
    site: str
    unit: str
    message: str
    alarm_type: Literal["process", "safety", "device"] = "process"


class Ticket(Strict):
    ticket_id: str
    short_description: str
    description: str = ""
    priority: Literal["P1", "P2", "P3", "P4"]
    status: TicketStatus
    asset_id: str
    site: str
    alarm_ids: list[str] = Field(default_factory=list)
    opened_at: AwareDatetime
    resolved_at: AwareDatetime | None = None
    resolution_notes: str | None = None


class Citation(Strict):
    n: int = Field(ge=1)
    kind: Literal["document", "ticket", "alarm_data"]
    source: str  # file name, ticket id, or MCP tool name
    section: str | None = None
    score: float | None = None
    passage: str


class Evidence(Strict):
    kind: Literal["alarm", "asset", "ticket", "document", "mcp_tool"]
    ref: str
    note: str | None = None


class IncidentDraft(Strict):
    title: str = Field(min_length=3)
    site: str
    asset_id: str
    asset_name: str
    alarm_ids: list[str]
    priority: str
    summary: str
    likely_cause: str  # always worded as a hypothesis
    likely_cause_evidence: list[Evidence] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    troubleshooting_procedure: list[str] = Field(default_factory=list)
    procedure_sources: list[Evidence] = Field(default_factory=list)
    similar_tickets: list[str] = Field(default_factory=list)
    correlated_assets: list[str] = Field(default_factory=list)
    open_linked_tickets: list[str] = Field(default_factory=list)
    existing_ticket_id: str | None = None
    warnings: list[str] = Field(default_factory=list)


class CopilotResponse(Strict):
    answer_summary: str
    findings: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    draft: IncidentDraft | None = None
    warnings: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    needs_user_input: str | None = None
