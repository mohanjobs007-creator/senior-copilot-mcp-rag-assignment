from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel

from alarm_api.auth import require_auth
from domain.models import Asset

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import AwareDatetime, BaseModel

from alarm_api.auth import require_auth
from domain.models import Alarm, AlarmState, Asset, Severity

router = APIRouter(dependencies=[Depends(require_auth)])


class AssetSearchResponse(BaseModel):
    results: list[Asset]
    total: int


@router.get("/assets/search", response_model=AssetSearchResponse)
def search_assets(
    request: Request,
    query: Annotated[str, Query(min_length=1)],
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    unit: str | None = None,
) -> AssetSearchResponse:
    term = query.strip().casefold()
    matches: list[tuple[int, Asset]] = []

    for asset in request.app.state.seed_data.assets:
        if unit and asset.unit.casefold() != unit.strip().casefold():
            continue

        fields = [
            asset.name,
            asset.tag,
            asset.asset_type,
            *asset.aliases,
        ]

        normalized = [value.casefold() for value in fields]

        if term in normalized:
            matches.append((0, asset))
        elif term and any(term in value for value in normalized):
            matches.append((1, asset))

    matches.sort(key=lambda item: (item[0], item[1].name, item[1].asset_id))

    return AssetSearchResponse(
        results=[asset for _, asset in matches[:limit]],
        total=len(matches),
    )


@router.get(
    "/assets/{asset_id}/metadata",
    response_model=Asset,
)
def get_asset_metadata(
    asset_id: str,
    request: Request,
) -> Asset:
    for asset in request.app.state.seed_data.assets:
        if asset.asset_id == asset_id:
            return asset

    raise HTTPException(
        status_code=404,
        detail="Asset not found",
    )


class AlarmListResponse(BaseModel):
    data: list[Alarm]
    page: int
    page_size: int
    total: int
    total_pages: int


@router.get("/alarms", response_model=AlarmListResponse)
def get_alarms(
    request: Request,
    asset_id: str | None = None,
    site: str | None = None,
    unit: str | None = None,
    status: AlarmState | None = None,
    severity: Severity | None = None,
    start_time: AwareDatetime | None = None,
    end_time: AwareDatetime | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
    sort_by: Literal["start_time"] = "start_time",
    sort_order: Literal["asc", "desc"] = "desc",
) -> AlarmListResponse:

    if start_time and end_time and start_time > end_time:
        raise HTTPException(
            status_code=422,
            detail="start_time must not exceed end_time",
        )

    alarms: list[Alarm] = list(request.app.state.seed_data.alarms)

    if asset_id:
        alarms = [a for a in alarms if a.asset_id == asset_id]

    if site:
        alarms = [a for a in alarms if a.site.casefold() == site.casefold()]

    if unit:
        alarms = [a for a in alarms if a.unit.casefold() == unit.casefold()]

    if status:
        alarms = [a for a in alarms if a.state == status]

    if severity:
        alarms = [a for a in alarms if a.severity == severity]

    if start_time:
        alarms = [a for a in alarms if a.start_time >= start_time]

    if end_time:
        alarms = [a for a in alarms if a.start_time <= end_time]

    alarms.sort(
        key=lambda a: (a.start_time, a.alarm_id),
        reverse=(sort_order == "desc"),
    )

    total = len(alarms)

    offset = (page - 1) * page_size

    return AlarmListResponse(
        data=alarms[offset : offset + page_size],
        page=page,
        page_size=page_size,
        total=total,
        total_pages=(total + page_size - 1) // page_size,
    )


@router.get("/alarms/{alarm_id}", response_model=Alarm)
def get_alarm_by_id(
    alarm_id: str,
    request: Request,
) -> Alarm:
    for alarm in request.app.state.seed_data.alarms:
        if alarm.alarm_id == alarm_id:
            return alarm

    raise HTTPException(
        status_code=404,
        detail="Alarm not found",
    )
