from datetime import date
from typing import Annotated, Literal

from mcp.server.fastmcp.exceptions import ToolError
from pydantic import (
    AwareDatetime,
    BaseModel,
    Field,
    ValidationError,
)

from connectors.alarm_client import (
    TraceContext,
    open_alarm_client,
)
from connectors.errors import AlarmAPIError
from domain.models import Asset


class TimeRange(BaseModel):
    start_time: AwareDatetime
    end_time: AwareDatetime


class SummaryRow(BaseModel):
    group: dict[str, str]
    metrics: dict[str, int | float | None]


class AlarmSummaryResponse(BaseModel):
    total: int = Field(ge=0)
    data: list[SummaryRow]


async def get_alarm_summary(
    time_range: TimeRange,
    group_by: Annotated[
        list[
            Literal[
                "alarm_name",
                "asset_id",
                "asset_name",
                "severity",
            ]
        ],
        Field(min_length=1),
    ],
    kpis: Annotated[
        list[
            Literal[
                "alarm_count",
                "recurring_rate",
                "avg_ack_delay",
                "critical_count",
                "suppression_candidate_rate",
            ]
        ],
        Field(min_length=1),
    ],
    asset_ids: list[str] | None = None,
    site: str | None = None,
    unit: str | None = None,
    severity: list[Literal["low", "medium", "high", "critical"]] | None = None,
    alarm_types: list[Literal["process", "safety", "device"]] | None = None,
    trace_id: Annotated[
        str | None,
        Field(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ] = None,
) -> AlarmSummaryResponse:
    """Calculate alarm KPIs grouped by selected dimensions.

    Use this tool to identify recurring alarms,
    alarm counts and operator acknowledgement delays.
    """

    if time_range.start_time > time_range.end_time:
        raise ToolError("start_time must not exceed end_time")

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    payload = {
        "asset_ids": asset_ids,
        "site": site,
        "unit": unit,
        "time_range": time_range.model_dump(mode="json"),
        "severity": severity,
        "alarm_types": alarm_types,
        "group_by": group_by,
        "kpis": kpis,
    }

    payload = {key: value for key, value in payload.items() if value is not None}

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "POST",
                "/alarms/summary",
                payload=payload,
                trace=trace,
            )

        return AlarmSummaryResponse.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Alarm API returned an invalid summary response") from None

    except (KeyError, ValueError):
        raise ToolError("Alarm API configuration is invalid") from None


class TrendRow(BaseModel):
    date: date
    metrics: dict[str, int | float | None]


class AlarmTrendsResponse(BaseModel):
    total: int = Field(ge=0)
    bucket: Literal["daily"]
    data: list[TrendRow]


async def get_alarm_trends(
    time_range: TimeRange,
    metrics: Annotated[
        list[Literal["alarm_count", "avg_ack_delay"]],
        Field(min_length=1),
    ],
    asset_ids: list[str] | None = None,
    site: str | None = None,
    unit: str | None = None,
    bucket: Literal["daily"] = "daily",
    trace_id: Annotated[
        str | None,
        Field(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ] = None,
) -> AlarmTrendsResponse:
    """Retrieve daily alarm trends over a selected time range.

    Use this tool to identify alarm spikes, recurring
    patterns and changes in acknowledgement delays.
    """

    if time_range.start_time > time_range.end_time:
        raise ToolError("start_time must not exceed end_time")

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    payload = {
        "asset_ids": asset_ids,
        "site": site,
        "unit": unit,
        "time_range": time_range.model_dump(mode="json"),
        "bucket": bucket,
        "metrics": metrics,
    }

    payload = {key: value for key, value in payload.items() if value is not None}

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "POST",
                "/alarms/trends",
                payload=payload,
                trace=trace,
            )

        return AlarmTrendsResponse.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Alarm API returned an invalid trends response") from None

    except (KeyError, ValueError):
        raise ToolError("Alarm API configuration is invalid") from None


class CorrelationRow(BaseModel):
    asset_id_1: str
    asset_id_2: str
    support: int = Field(ge=1)
    avg_lag_minutes: float = Field(ge=0)
    example_alarm_ids: list[str]


class AlarmCorrelationResponse(BaseModel):
    total: int = Field(ge=0)
    correlations: list[CorrelationRow]


async def get_alarm_correlation(
    time_range: TimeRange,
    asset_ids: Annotated[
        list[str],
        Field(min_length=1),
    ],
    correlation_method: Literal["cooccurrence"] = "cooccurrence",
    lag_window_minutes: Annotated[
        int,
        Field(ge=1, le=60),
    ] = 15,
    severity_threshold: Literal["low", "medium", "high", "critical"] = "medium",
    min_support: Annotated[
        int,
        Field(ge=1),
    ] = 1,
    trace_id: Annotated[
        str | None,
        Field(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ] = None,
) -> AlarmCorrelationResponse:
    """Identify co-occurring alarms across industrial assets.

    Use this tool to investigate related equipment
    and potential root cause hypotheses.

    Correlation does not establish causation.
    """

    if time_range.start_time > time_range.end_time:
        raise ToolError("start_time must not exceed end_time")

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    payload = {
        "asset_ids": asset_ids,
        "time_range": time_range.model_dump(mode="json"),
        "correlation_method": correlation_method,
        "lag_window_minutes": lag_window_minutes,
        "severity_threshold": severity_threshold,
        "min_support": min_support,
    }

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "POST",
                "/alarms/correlation",
                payload=payload,
                trace=trace,
            )

        return AlarmCorrelationResponse.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Alarm API returned an invalid correlation response") from None

    except (KeyError, ValueError):
        raise ToolError("Alarm API configuration is invalid") from None


class FloodWindow(BaseModel):
    start: AwareDatetime
    end: AwareDatetime
    site: str
    unit: str
    alarm_count: int = Field(ge=1)
    asset_ids: list[str]


class FloodAnalysisResponse(BaseModel):
    total: int = Field(ge=0)
    flood_windows: list[FloodWindow]


async def get_alarm_flood_analysis(
    unit: Annotated[
        str,
        Field(min_length=1, max_length=100),
    ],
    time_range: TimeRange,
    threshold_count: Annotated[
        int,
        Field(ge=2),
    ] = 10,
    rolling_window_minutes: Annotated[
        int,
        Field(ge=1, le=60),
    ] = 10,
    trace_id: Annotated[
        str | None,
        Field(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ] = None,
) -> FloodAnalysisResponse:
    """Detect alarm floods within an industrial unit.

    Use this tool to identify periods of excessive
    alarm activity and affected industrial assets.
    Obtain the exact unit name from asset metadata.
    """

    if time_range.start_time > time_range.end_time:
        raise ToolError("start_time must not exceed end_time")

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    payload = {
        "unit": unit,
        "time_range": time_range.model_dump(mode="json"),
        "threshold_count": threshold_count,
        "rolling_window_minutes": rolling_window_minutes,
    }

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "POST",
                "/alarms/flood-analysis",
                payload=payload,
                trace=trace,
            )

        return FloodAnalysisResponse.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Alarm API returned an invalid flood response") from None

    except (KeyError, ValueError):
        raise ToolError("Alarm API configuration is invalid") from None


class PriorityScoreResponse(BaseModel):
    alarm_id: str
    score: int = Field(ge=0, le=100)
    factors: dict[str, int]


async def get_alarm_priority_score(
    alarm_id: Annotated[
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
) -> PriorityScoreResponse:
    """Calculate the priority score of a specific alarm.

    Returns a deterministic score between 0 and 100
    with individual contributing factors.

    Use this tool to support incident prioritization.
    """

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "POST",
                "/alarms/priority-score",
                payload={"alarm_id": alarm_id},
                trace=trace,
            )

        return PriorityScoreResponse.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Alarm API returned an invalid priority response") from None

    except (KeyError, ValueError):
        raise ToolError("Alarm API configuration is invalid") from None


class OperatorRecommendationsResponse(BaseModel):
    alarm_id: str
    recommended_actions: list[str]
    related_alarm_ids: list[str] = Field(default_factory=list)
    asset_context: Asset | None = None
    historical_count: int | None = Field(default=None, ge=0)


async def get_operator_recommendations(
    alarm_id: Annotated[
        str,
        Field(
            min_length=1,
            max_length=100,
            pattern=r"^[A-Za-z0-9_-]+$",
        ),
    ],
    include_related: bool = True,
    include_asset_context: bool = True,
    include_historical_pattern: bool = True,
    trace_id: Annotated[
        str | None,
        Field(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ] = None,
) -> OperatorRecommendationsResponse:
    """Retrieve recommended investigation actions for an alarm.

    Includes related alarm evidence, asset metadata
    and historical recurrence information when requested.

    Recommendations are advisory and must be reviewed
    by an authorized operator.
    """

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    payload = {
        "alarm_id": alarm_id,
        "include_related": include_related,
        "include_asset_context": include_asset_context,
        "include_historical_pattern": include_historical_pattern,
    }

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "POST",
                "/recommendations/operator-actions",
                payload=payload,
                trace=trace,
            )

        return OperatorRecommendationsResponse.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Alarm API returned invalid operator recommendations") from None

    except (KeyError, ValueError):
        raise ToolError("Alarm API configuration is invalid") from None
