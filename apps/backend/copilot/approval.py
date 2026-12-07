import json
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from copilot.generator import validate_draft_identity
from copilot.mcp_client import (
    McpClient,
    McpConnectionError,
    open_mcp_client,
)
from copilot.service import CopilotTurn


class TicketApprovalError(Exception):
    pass


@dataclass(frozen=True)
class TicketPreview:
    payload_json: str
    idempotency_key: str
    priority_scores: dict[str, int]
    existing_ticket_ids: tuple[str, ...]
    trace: list[dict[str, Any]]

    @property
    def payload(self) -> dict[str, Any]:
        return json.loads(self.payload_json)


@dataclass
class TicketSubmission:
    status: str
    ticket_id: str | None = None
    message: str = ""
    trace: list[dict[str, Any]] = field(default_factory=list)


async def find_existing_tickets(
    client: McpClient,
    alarm_ids: list[str],
) -> list[str]:

    ticket_ids: set[str] = set()

    for alarm_id in alarm_ids:
        response = await client.call_tool(
            "search_open_tickets",
            {
                "alarm_id": alarm_id,
                "page_size": 50,
            },
        )

        if not response.ok or response.data is None:
            raise TicketApprovalError("Unable to verify existing open tickets")

        rows = response.data["data"]

        if response.data["total"] > 0 and not rows:
            raise TicketApprovalError("Existing ticket information is incomplete")

        for ticket in rows:
            ticket_ids.add(ticket["ticket_id"])

    return sorted(ticket_ids)


async def prepare_ticket(
    turn: CopilotTurn,
    *,
    title: str | None = None,
    description: str | None = None,
    priority: str | None = None,
) -> TicketPreview:

    draft = turn.response.draft

    if draft is None:
        raise TicketApprovalError("No incident draft is available")

    if not validate_draft_identity(
        draft,
        turn.investigation,
    ):
        raise TicketApprovalError("Incident draft identifiers are invalid")

    selected_title = (draft.title if title is None else title).strip()

    selected_priority = draft.priority if priority is None else priority

    if not 3 <= len(selected_title) <= 200:
        raise TicketApprovalError("Ticket title must contain 3 to 200 characters")

    if selected_priority not in {"P1", "P2", "P3", "P4"}:
        raise TicketApprovalError("Invalid ticket priority")

    if description is None:
        actions = "\n".join(f"- {action}" for action in draft.recommended_actions)

        procedure = "\n".join(f"- {step}" for step in draft.troubleshooting_procedure)

        similar = ", ".join(draft.similar_tickets) or "None identified"

        sources = "\n".join(
            f"[{citation.n}] {citation.source} - {citation.section or ''}"
            for citation in turn.response.citations
        )

        description = (
            f"Issue:\n{draft.summary}\n\n"
            f"Likely cause:\n{draft.likely_cause}\n\n"
            f"Recommended actions:\n{actions}\n\n"
            f"Troubleshooting procedure:\n{procedure}\n\n"
            f"Similar tickets:\n{similar}\n\n"
            f"Sources:\n{sources}"
        )

    if not description.strip():
        raise TicketApprovalError("Ticket description cannot be empty")

    payload = {
        "short_description": selected_title,
        "description": description.strip(),
        "priority": selected_priority,
        "asset_id": draft.asset_id,
        "site": draft.site,
        "alarm_ids": list(draft.alarm_ids),
    }

    priority_scores: dict[str, int] = {}

    async with open_mcp_client() as client:
        existing = await find_existing_tickets(
            client,
            draft.alarm_ids,
        )

        for alarm_id in draft.alarm_ids:
            response = await client.call_tool(
                "get_alarm_priority_score",
                {"alarm_id": alarm_id},
            )

            if not response.ok or response.data is None:
                raise TicketApprovalError("Unable to verify alarm priority score")

            priority_scores[alarm_id] = response.data["score"]

        return TicketPreview(
            payload_json=json.dumps(
                payload,
                sort_keys=True,
            ),
            idempotency_key=uuid4().hex,
            priority_scores=priority_scores,
            existing_ticket_ids=tuple(existing),
            trace=list(client.trace),
        )


async def submit_ticket(
    preview: TicketPreview,
    confirmed: bool,
) -> TicketSubmission:

    if confirmed is not True:
        return TicketSubmission(
            status="cancelled",
            message="Ticket creation was not approved",
        )

    if preview.existing_ticket_ids:
        return TicketSubmission(
            status="existing",
            ticket_id=preview.existing_ticket_ids[0],
            message="An open ticket already exists",
        )

    payload = preview.payload
    trace: list[dict[str, Any]] = []

    try:
        async with open_mcp_client() as client:
            try:
                existing = await find_existing_tickets(
                    client,
                    payload["alarm_ids"],
                )

                if existing:
                    return TicketSubmission(
                        status="existing",
                        ticket_id=existing[0],
                        message="An open ticket already exists",
                        trace=list(client.trace),
                    )

                response = await client.create_approved_ticket(
                    draft=payload,
                    confirmed=True,
                    idempotency_key=preview.idempotency_key,
                )

                if not response.ok or response.data is None:
                    return TicketSubmission(
                        status="failed",
                        message=(response.error or "Ticket creation failed"),
                        trace=list(client.trace),
                    )

                ticket_id = response.data.get("ticket_id")

                if not ticket_id:
                    return TicketSubmission(
                        status="failed",
                        message=(
                            "Ticket identifier was not returned. "
                            "Verify existing tickets before retrying."
                        ),
                        trace=list(client.trace),
                    )

                return TicketSubmission(
                    status="created",
                    ticket_id=ticket_id,
                    message="Ticket created successfully",
                    trace=list(client.trace),
                )

            finally:
                trace = list(client.trace)

    except (McpConnectionError, TicketApprovalError):
        return TicketSubmission(
            status="failed",
            message="Unable to complete ticket submission safely",
            trace=trace,
        )
