from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool


Priority = Literal["P1", "P2", "P3", "P4"]


class TicketDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    short_description: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=1)
    priority: Priority
    asset_id: str = Field(min_length=1)
    site: str = Field(min_length=1)
    alarm_ids: list[str] = Field(min_length=1)


class TicketChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    short_description: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = None
    priority: Priority | None = None
    alarm_ids: list[str] | None = Field(default=None, min_length=1)


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmed: StrictBool = False
    draft_hash: str = Field(default="", max_length=64)


class CreateTicketRequest(ApprovalRequest):
    draft: TicketDraft


class UpdateTicketRequest(ApprovalRequest):
    changes: TicketChanges
