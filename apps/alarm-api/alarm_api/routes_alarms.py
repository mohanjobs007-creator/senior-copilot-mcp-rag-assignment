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

from alarm_api.event_analytics import (
    correlate_alarms,
    detect_floods,
)

from alarm_api.analytics import (
    calculate_trends,
    summarize_alarms,
)

from alarm_api.schemas import (
    AnalyticsFilters,
    SummaryRequest,
    SummaryResponse,
    TrendsRequest,
    TrendsResponse,
    CorrelationRequest,
    CorrelationResponse,
    FloodRequest,
    FloodResponse,
    PriorityRequest,
    RationalizationRequest,
    RationalizationResponse,
    RecommendationRequest,
    CalculationGenerateRequest,
    CalculationGenerateResponse,
    CalculationExecuteRequest,
    CalculationExecuteResponse,
    TimeRange,
)


from alarm_api.decision_analytics import (
    PriorityResult,
    RecommendationResult,
    priority_score,
    rationalization_candidates,
    recommend_actions,
)

from uuid import uuid4

from alarm_api.calculations import (
    KPI_DEFINITIONS,
    CalculationType,
    execute_calculation,
)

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


def filter_analytics_alarms(
    alarms: list[Alarm],
    filters: AnalyticsFilters,
) -> list[Alarm]:

    asset_ids = set(filters.asset_ids or [])
    severities = set(filters.severity or [])

    return [
        alarm
        for alarm in alarms
        if (not asset_ids or alarm.asset_id in asset_ids)
        and (not filters.site or alarm.site.casefold() == filters.site.casefold())
        and (not filters.unit or alarm.unit.casefold() == filters.unit.casefold())
        and (not severities or alarm.severity in severities)
        and (filters.time_range.start_time <= alarm.start_time <= filters.time_range.end_time)
    ]


@router.post(
    "/alarms/summary",
    response_model=SummaryResponse,
)
def alarm_summary(
    body: SummaryRequest,
    request: Request,
) -> SummaryResponse:

    if body.alarm_types:
        raise HTTPException(
            status_code=422,
            detail="Alarm type filtering is not implemented yet",
        )

    seed_data = request.app.state.seed_data

    alarms = filter_analytics_alarms(
        seed_data.alarms,
        body,
    )

    asset_names = {asset.asset_id: asset.name for asset in seed_data.assets}

    try:
        results = summarize_alarms(
            alarms,
            group_by=body.group_by,
            kpis=body.kpis,
            asset_names=asset_names,
            as_of=body.time_range.end_time,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return SummaryResponse(
        total=len(alarms),
        data=results,
    )


@router.post(
    "/alarms/trends",
    response_model=TrendsResponse,
)
def alarm_trends(
    body: TrendsRequest,
    request: Request,
) -> TrendsResponse:

    alarms = filter_analytics_alarms(
        request.app.state.seed_data.alarms,
        body,
    )

    try:
        results = calculate_trends(
            alarms,
            start_time=body.time_range.start_time,
            end_time=body.time_range.end_time,
            metrics=body.metrics,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return TrendsResponse(
        total=len(alarms),
        bucket=body.bucket,
        data=results,
    )


@router.post(
    "/alarms/correlation",
    response_model=CorrelationResponse,
)
def alarm_correlation(
    body: CorrelationRequest,
    request: Request,
) -> CorrelationResponse:

    filters = body.model_copy(update={"asset_ids": None})

    alarms = filter_analytics_alarms(
        request.app.state.seed_data.alarms,
        filters,
    )

    results = correlate_alarms(
        alarms,
        asset_ids=body.asset_ids,
        lag_window_minutes=body.lag_window_minutes,
        severity_threshold=body.severity_threshold,
        min_support=body.min_support,
    )

    return CorrelationResponse(
        total=len(results),
        correlations=results,
    )


@router.post(
    "/alarms/flood-analysis",
    response_model=FloodResponse,
)
def alarm_flood_analysis(
    body: FloodRequest,
    request: Request,
) -> FloodResponse:

    alarms = filter_analytics_alarms(
        request.app.state.seed_data.alarms,
        body,
    )

    results = detect_floods(
        alarms,
        threshold_count=body.threshold_count,
        rolling_window_minutes=body.rolling_window_minutes,
    )

    return FloodResponse(
        total=len(results),
        flood_windows=results,
    )


@router.post(
    "/alarms/rationalization-candidates",
    response_model=RationalizationResponse,
)
def alarm_rationalization(
    body: RationalizationRequest,
    request: Request,
) -> RationalizationResponse:

    alarms = filter_analytics_alarms(
        request.app.state.seed_data.alarms,
        body,
    )

    results = rationalization_candidates(
        alarms,
        as_of=body.time_range.end_time,
        recurrence_threshold=body.recurrence_threshold,
        stale_minutes_threshold=body.stale_minutes_threshold,
    )

    return RationalizationResponse(
        total=len(results),
        candidates=results,
    )


@router.post(
    "/alarms/priority-score",
    response_model=PriorityResult,
)
def alarm_priority(
    body: PriorityRequest,
    request: Request,
) -> PriorityResult:

    alarm = get_alarm_by_id(
        alarm_id=body.alarm_id,
        request=request,
    )

    asset = get_asset_metadata(
        asset_id=alarm.asset_id,
        request=request,
    )

    return priority_score(
        alarm,
        asset,
        request.app.state.seed_data.alarms,
    )


@router.post(
    "/recommendations/operator-actions",
    response_model=RecommendationResult,
)
def operator_recommendations(
    body: RecommendationRequest,
    request: Request,
) -> RecommendationResult:

    alarm = get_alarm_by_id(
        alarm_id=body.alarm_id,
        request=request,
    )

    asset = get_asset_metadata(
        asset_id=alarm.asset_id,
        request=request,
    )

    return recommend_actions(
        alarm,
        asset,
        request.app.state.seed_data.alarms,
        include_related=body.include_related,
        include_asset_context=body.include_asset_context,
        include_historical_pattern=body.include_historical_pattern,
    )


@router.post(
    "/calculation-code/generate",
    response_model=CalculationGenerateResponse,
)
def generate_calculation(
    body: CalculationGenerateRequest,
    request: Request,
) -> CalculationGenerateResponse:

    calculation_id = f"CALC-{uuid4().hex}"

    registry: dict[str, CalculationType] = request.app.state.calculations

    registry[calculation_id] = body.calculation_type

    definition = KPI_DEFINITIONS[body.calculation_type]

    return CalculationGenerateResponse(
        calculation_id=calculation_id,
        calculation_type=body.calculation_type,
        calculation_code=definition["formula"],
    )


@router.post(
    "/calculation-code/execute",
    response_model=CalculationExecuteResponse,
)
def run_calculation(
    body: CalculationExecuteRequest,
    request: Request,
) -> CalculationExecuteResponse:

    registry: dict[str, CalculationType] = request.app.state.calculations

    calculation_type = registry.get(body.calculation_id)

    if calculation_type is None:
        raise HTTPException(
            status_code=404,
            detail="Calculation not found",
        )

    filters = AnalyticsFilters(
        asset_ids=body.filters.asset_ids,
        site=body.filters.site,
        unit=body.filters.unit,
        time_range=TimeRange(
            start_time=body.filters.start_time,
            end_time=body.filters.end_time,
        ),
    )

    alarms = filter_analytics_alarms(
        request.app.state.seed_data.alarms,
        filters,
    )

    result = execute_calculation(
        calculation_type,
        alarms,
        start_time=body.filters.start_time,
        end_time=body.filters.end_time,
    )

    return CalculationExecuteResponse(
        calculation_id=body.calculation_id,
        calculation_type=calculation_type,
        result=result,
        unit=KPI_DEFINITIONS[calculation_type]["unit"],
        alarm_count=len(alarms),
    )


@router.get("/analytics/kpi-definitions")
def get_kpi_definitions() -> dict[str, dict[CalculationType, dict[str, str]]]:
    return {"definitions": KPI_DEFINITIONS}


@router.post(
    "/alarms/summary",
    response_model=SummaryResponse,
)
def alarm_summary(
    body: SummaryRequest,
    request: Request,
) -> SummaryResponse:

    seed_data = request.app.state.seed_data

    alarms = filter_analytics_alarms(
        seed_data.alarms,
        body,
    )

    if body.alarm_types:
        alarms = [alarm for alarm in alarms if alarm.alarm_type in body.alarm_types]

    asset_names = {asset.asset_id: asset.name for asset in seed_data.assets}

    try:
        results = summarize_alarms(
            alarms,
            group_by=body.group_by,
            kpis=body.kpis,
            asset_names=asset_names,
            as_of=body.time_range.end_time,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return SummaryResponse(
        total=len(alarms),
        data=results,
    )
