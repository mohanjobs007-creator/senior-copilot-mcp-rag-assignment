from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
)
from pydantic import BaseModel

from alarm_api.auth import require_auth
from alarm_api.ticket_store import TicketStore
from domain.models import Ticket, TicketStatus


from fastapi import Header

from alarm_api.approval import validate_approval
from alarm_api.ticket_store import (
    IdempotencyConflict,
    TicketNotFound,
    TicketStore,
)
from alarm_api.ticket_write_models import (
    CreateTicketRequest,
    UpdateTicketRequest,
)

router = APIRouter(dependencies=[Depends(require_auth)])


class TicketListResponse(BaseModel):
    data: list[Ticket]
    total: int
    page: int
    page_size: int
    total_pages: int


@router.get("/tickets", response_model=TicketListResponse)
def search_tickets(
    request: Request,
    asset_id: str | None = None,
    site: str | None = None,
    status: TicketStatus | None = None,
    text: str | None = None,
    alarm_id: str | None = None,
    alarm_type: Literal["process", "safety", "device"] | None = None,
    open_only: bool = False,
    historical_only: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> TicketListResponse:

    if open_only and historical_only:
        raise HTTPException(
            status_code=422,
            detail="Conflicting ticket status filters",
        )

    store: TicketStore = request.app.state.ticket_store

    tickets = store.search_tickets(
        asset_id=asset_id,
        site=site,
        status=status,
        text=text,
        alarm_id=alarm_id,
        open_only=open_only,
        historical_only=historical_only,
    )

    if alarm_type:
        matching_ids = {
            alarm.alarm_id
            for alarm in request.app.state.seed_data.alarms
            if alarm.alarm_type == alarm_type
        }

        tickets = [ticket for ticket in tickets if matching_ids.intersection(ticket.alarm_ids)]

    total = len(tickets)
    offset = (page - 1) * page_size

    return TicketListResponse(
        data=tickets[offset : offset + page_size],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size,
    )


@router.get(
    "/tickets/{ticket_id}",
    response_model=Ticket,
)
def get_ticket(
    ticket_id: str,
    request: Request,
) -> Ticket:

    store: TicketStore = request.app.state.ticket_store

    ticket = store.get_ticket(ticket_id)

    if ticket is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found",
        )

    return ticket


def validate_ticket_references(
    request: Request,
    *,
    asset_id: str,
    site: str,
    alarm_ids: list[str],
) -> None:

    seed_data = request.app.state.seed_data

    assets = {asset.asset_id: asset for asset in seed_data.assets}

    alarms = {alarm.alarm_id: alarm for alarm in seed_data.alarms}

    asset = assets.get(asset_id)

    if asset is None:
        raise HTTPException(
            status_code=422,
            detail="Invalid asset ID",
        )

    if asset.site != site:
        raise HTTPException(
            status_code=422,
            detail="Asset and site do not match",
        )

    has_primary_alarm = False

    for alarm_id in alarm_ids:
        alarm = alarms.get(alarm_id)

        if alarm is None:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid alarm ID: {alarm_id}",
            )

        if alarm.site != site:
            raise HTTPException(
                status_code=422,
                detail="Alarm and ticket site do not match",
            )

        if alarm.asset_id == asset_id:
            has_primary_alarm = True

    if not has_primary_alarm:
        raise HTTPException(
            status_code=422,
            detail="At least one alarm must belong to the primary asset",
        )


@router.post(
    "/tickets",
    response_model=Ticket,
    status_code=201,
)
def create_ticket(
    body: CreateTicketRequest,
    request: Request,
    idempotency_key: Annotated[
        str,
        Header(min_length=1, max_length=128),
    ],
) -> Ticket:

    validate_approval(
        confirmed=body.confirmed,
        draft_hash=body.draft_hash,
        operation="create_ticket",
        payload=body.draft.model_dump(mode="json"),
    )

    validate_ticket_references(
        request,
        asset_id=body.draft.asset_id,
        site=body.draft.site,
        alarm_ids=body.draft.alarm_ids,
    )

    store: TicketStore = request.app.state.ticket_store

    try:
        return store.create_ticket(
            body.draft,
            idempotency_key=idempotency_key,
        )

    except IdempotencyConflict as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


@router.patch(
    "/tickets/{ticket_id}",
    response_model=Ticket,
)
def update_ticket(
    ticket_id: str,
    body: UpdateTicketRequest,
    request: Request,
    idempotency_key: Annotated[
        str,
        Header(min_length=1, max_length=128),
    ],
) -> Ticket:

    updates = body.changes.model_dump(
        mode="json",
        exclude_none=True,
    )

    validate_approval(
        confirmed=body.confirmed,
        draft_hash=body.draft_hash,
        operation=f"update_ticket:{ticket_id}",
        payload=updates,
    )

    store: TicketStore = request.app.state.ticket_store

    original = store.get_ticket(ticket_id)

    if original is None:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found",
        )

    if body.changes.alarm_ids is not None:
        validate_ticket_references(
            request,
            asset_id=original.asset_id,
            site=original.site,
            alarm_ids=body.changes.alarm_ids,
        )

    try:
        return store.update_ticket(
            ticket_id,
            body.changes,
            idempotency_key=idempotency_key,
        )

    except TicketNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail="Ticket not found",
        ) from exc

    except IdempotencyConflict as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        ) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
