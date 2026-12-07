from typing import Annotated

from alarm_api.ticket_store import request_fingerprint
from alarm_api.ticket_write_models import TicketDraft
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field, StrictBool, ValidationError

from connectors.alarm_client import TraceContext, open_alarm_client
from connectors.errors import AlarmAPIError
from domain.models import Ticket


async def create_ticket(
    draft: TicketDraft,
    confirmed: StrictBool,
    idempotency_key: Annotated[str, Field(min_length=1, max_length=128)],
    trace_id: str | None = None,
) -> Ticket:
    """Create an incident ticket after explicit user confirmation."""

    if not confirmed:
        raise ToolError("User confirmation is required")

    draft_payload = draft.model_dump(mode="json")

    payload = {
        "confirmed": True,
        "draft": draft_payload,
        "draft_hash": request_fingerprint(
            "create_ticket",
            draft_payload,
        ),
    }

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "POST",
                "/tickets",
                payload=payload,
                trace=trace,
                idempotency_key=idempotency_key,
            )

        return Ticket.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Invalid ticket API response") from None
