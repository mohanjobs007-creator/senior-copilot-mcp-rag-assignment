from typing import Annotated

from mcp.server.fastmcp.exceptions import ToolError
from pydantic import BaseModel, Field, ValidationError

from connectors.alarm_client import TraceContext, open_alarm_client
from connectors.errors import AlarmAPIError
from domain.models import Ticket


class TicketSearchResponse(BaseModel):
    data: list[Ticket]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total_pages: int = Field(ge=0)


async def search_historical_tickets(
    asset_id: Annotated[
        str | None,
        Field(min_length=1, max_length=100),
    ] = None,
    site: Annotated[
        str | None,
        Field(min_length=1, max_length=100),
    ] = None,
    text: Annotated[
        str | None,
        Field(min_length=1, max_length=200),
    ] = None,
    page: Annotated[int, Field(ge=1)] = 1,
    page_size: Annotated[int, Field(ge=1, le=50)] = 10,
    trace_id: Annotated[
        str | None,
        Field(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ] = None,
) -> TicketSearchResponse:
    """Search resolved and closed historical incident tickets.

    Use this tool to identify previous incidents,
    recurring problems and historical resolutions.

    Historical findings are supporting evidence,
    not confirmation of the current root cause.
    """

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    params = {
        "asset_id": asset_id,
        "site": site,
        "text": text,
        "historical_only": True,
        "page": page,
        "page_size": page_size,
    }

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "GET",
                "/tickets",
                params={key: value for key, value in params.items() if value is not None},
                trace=trace,
            )

        return TicketSearchResponse.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Ticket API returned an invalid historical ticket response") from None

    except (KeyError, ValueError):
        raise ToolError("Ticket API configuration is invalid") from None


async def search_open_tickets(
    asset_id: Annotated[
        str | None,
        Field(min_length=1, max_length=100),
    ] = None,
    site: Annotated[
        str | None,
        Field(min_length=1, max_length=100),
    ] = None,
    alarm_id: Annotated[
        str | None,
        Field(min_length=1, max_length=100),
    ] = None,
    text: Annotated[
        str | None,
        Field(min_length=1, max_length=200),
    ] = None,
    page: Annotated[int, Field(ge=1)] = 1,
    page_size: Annotated[int, Field(ge=1, le=50)] = 10,
    trace_id: Annotated[
        str | None,
        Field(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ] = None,
) -> TicketSearchResponse:
    """Search existing open and in-progress incident tickets.

    Use this tool before recommending incident creation
    to identify potentially duplicate incidents.

    Verify alarm identifiers and incident context before
    recommending an update to an existing ticket.
    """

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    params = {
        "asset_id": asset_id,
        "site": site,
        "alarm_id": alarm_id,
        "text": text,
        "open_only": True,
        "page": page,
        "page_size": page_size,
    }

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "GET",
                "/tickets",
                params={key: value for key, value in params.items() if value is not None},
                trace=trace,
            )

        return TicketSearchResponse.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Ticket API returned an invalid open ticket response") from None

    except (KeyError, ValueError):
        raise ToolError("Ticket API configuration is invalid") from None


async def get_ticket_details(
    ticket_id: Annotated[
        str,
        Field(
            min_length=1,
            max_length=100,
            pattern=r"^[A-Za-z0-9_-]+$",
        ),
    ],
    trace_id: Annotated[
        str | None,
        Field(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ] = None,
) -> Ticket:
    """Retrieve detailed information about an incident ticket.

    Use this tool to inspect historical resolutions,
    linked alarms and existing incident status.

    This is a read-only operation.
    """

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "GET",
                f"/tickets/{ticket_id}",
                trace=trace,
            )

        return Ticket.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Ticket API returned invalid ticket details") from None

    except (KeyError, ValueError):
        raise ToolError("Ticket API configuration is invalid") from None
