from typing import Annotated, Literal

from mcp.server.fastmcp.exceptions import ToolError
from pydantic import AwareDatetime, BaseModel, Field, ValidationError

from connectors.alarm_client import (
    TraceContext,
    open_alarm_client,
)
from connectors.errors import AlarmAPIError
from domain.models import Alarm, Asset


class AssetSearchResponse(BaseModel):
    results: list[Asset]
    total: int = Field(ge=0)


async def search_assets(
    query: Annotated[
        str,
        Field(min_length=1, max_length=200),
    ],
    limit: Annotated[
        int,
        Field(ge=1, le=50),
    ] = 10,
    trace_id: Annotated[
        str | None,
        Field(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ] = None,
) -> AssetSearchResponse:
    """Search industrial assets by name, tag or alias.

    Use this tool to resolve an asset ID before
    retrieving alarms or investigating incidents.
    """

    query = query.strip()

    if not query:
        raise ToolError("Asset search query cannot be empty")

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "GET",
                "/assets/search",
                params={
                    "query": query,
                    "limit": limit,
                },
                trace=trace,
            )

        return AssetSearchResponse.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Alarm API returned an invalid asset response") from None

    except (KeyError, ValueError):
        raise ToolError("Alarm API configuration is invalid") from None


async def get_asset_metadata(
    asset_id: Annotated[
        str,
        Field(min_length=1, max_length=100),
    ],
    trace_id: Annotated[
        str | None,
        Field(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ] = None,
) -> Asset:
    """Retrieve detailed metadata for an industrial asset.

    Use an asset ID obtained from search_assets.
    Returns site, unit, asset type and criticality.
    """

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "GET",
                f"/assets/{asset_id}/metadata",
                trace=trace,
            )

        return Asset.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Alarm API returned invalid asset metadata") from None

    except (KeyError, ValueError):
        raise ToolError("Alarm API configuration is invalid") from None


class AlarmListResponse(BaseModel):
    data: list[Alarm]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total: int = Field(ge=0)
    total_pages: int = Field(ge=0)


async def get_alarms(
    asset_id: str | None = None,
    site: str | None = None,
    unit: str | None = None,
    severity: Literal["low", "medium", "high", "critical"] | None = None,
    status: Literal["active", "acknowledged", "cleared"] | None = None,
    start_time: AwareDatetime | None = None,
    end_time: AwareDatetime | None = None,
    page: Annotated[int, Field(ge=1)] = 1,
    page_size: Annotated[int, Field(ge=1, le=200)] = 50,
    sort_order: Literal["asc", "desc"] = "desc",
    trace_id: Annotated[
        str | None,
        Field(
            min_length=1,
            max_length=128,
            pattern=r"^[A-Za-z0-9_.:-]+$",
        ),
    ] = None,
) -> AlarmListResponse:
    """Retrieve industrial alarms with filters and pagination.

    Use this tool to investigate active, historical,
    high-severity or recurring alarms.

    Use total_pages to determine whether more pages
    need to be retrieved.
    """

    if start_time is not None and end_time is not None and start_time > end_time:
        raise ToolError("start_time must not exceed end_time")

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    params = {
        "asset_id": asset_id,
        "site": site,
        "unit": unit,
        "severity": severity,
        "status": status,
        "start_time": (start_time.isoformat() if start_time is not None else None),
        "end_time": (end_time.isoformat() if end_time is not None else None),
        "page": page,
        "page_size": page_size,
        "sort_by": "start_time",
        "sort_order": sort_order,
    }

    params = {key: value for key, value in params.items() if value is not None}

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "GET",
                "/alarms",
                params=params,
                trace=trace,
            )

        return AlarmListResponse.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Alarm API returned an invalid alarm response") from None

    except (KeyError, ValueError):
        raise ToolError("Alarm API configuration is invalid") from None


async def get_alarm_details(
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
) -> Alarm:
    """Retrieve detailed information about a specific alarm.

    Use an alarm ID obtained from get_alarms.
    Returns severity, state, timestamps and alarm message.
    """

    trace = TraceContext(trace_id=trace_id) if trace_id is not None else TraceContext()

    try:
        async with open_alarm_client() as client:
            response = await client.request(
                "GET",
                f"/alarms/{alarm_id}",
                trace=trace,
            )

        return Alarm.model_validate(response)

    except AlarmAPIError as exc:
        raise ToolError(f"{exc.code}: {exc}") from None

    except ValidationError:
        raise ToolError("Alarm API returned invalid alarm details") from None

    except (KeyError, ValueError):
        raise ToolError("Alarm API configuration is invalid") from None
