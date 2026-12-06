from typing import Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from alarm_api.analytics import SummaryRow, TrendRow
from domain.models import Severity

from alarm_api.event_analytics import CorrelationRow, FloodWindow

from alarm_api.decision_analytics import (
    RationalizationRow,
)


from alarm_api.calculations import CalculationType


class TimeRange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_time: AwareDatetime
    end_time: AwareDatetime

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.start_time > self.end_time:
            raise ValueError("start_time must not exceed end_time")

        return self


class AnalyticsFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asset_ids: list[str] | None = None
    site: str | None = None
    unit: str | None = None
    time_range: TimeRange
    severity: list[Severity] | None = None


class SummaryRequest(AnalyticsFilters):
    group_by: list[str] = Field(min_length=1)
    kpis: list[str] = Field(min_length=1)
    alarm_types: list[Literal["process", "safety", "device"]] | None = None


class TrendsRequest(AnalyticsFilters):
    bucket: Literal["daily"] = "daily"
    metrics: list[str] = Field(min_length=1)


class SummaryResponse(BaseModel):
    total: int
    data: list[SummaryRow]


class TrendsResponse(BaseModel):
    total: int
    bucket: Literal["daily"]
    data: list[TrendRow]


class CorrelationRequest(AnalyticsFilters):
    asset_ids: list[str] = Field(min_length=1)

    correlation_method: Literal["cooccurrence"] = "cooccurrence"

    lag_window_minutes: int = Field(default=15, ge=1, le=1440)

    severity_threshold: Severity = Severity.MEDIUM

    min_support: int = Field(default=1, ge=1)


class CorrelationResponse(BaseModel):
    total: int
    correlations: list[CorrelationRow]


class FloodRequest(AnalyticsFilters):
    unit: str = Field(min_length=1)

    threshold_count: int = Field(default=10, ge=1)

    rolling_window_minutes: int = Field(default=10, ge=1, le=1440)


class FloodResponse(BaseModel):
    total: int
    flood_windows: list[FloodWindow]


class RationalizationRequest(AnalyticsFilters):
    recurrence_threshold: int = Field(default=5, ge=1)

    stale_minutes_threshold: int = Field(default=180, ge=1)


class RationalizationResponse(BaseModel):
    total: int
    candidates: list[RationalizationRow]


class PriorityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alarm_id: str = Field(min_length=1)


class RecommendationRequest(PriorityRequest):
    include_related: bool = True
    include_asset_context: bool = True
    include_historical_pattern: bool = True


class CalculationFilters(TimeRange):
    asset_ids: list[str] | None = None
    site: str | None = None
    unit: str | None = None

    @model_validator(mode="after")
    def validate_positive_duration(self) -> Self:
        if self.start_time >= self.end_time:
            raise ValueError("Calculation duration must be positive")

        return self


class CalculationGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calculation_type: CalculationType
    filters: CalculationFilters


class CalculationExecuteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    calculation_id: str = Field(min_length=1)
    filters: CalculationFilters


class CalculationGenerateResponse(BaseModel):
    calculation_id: str
    calculation_type: CalculationType
    calculation_code: str


class CalculationExecuteResponse(BaseModel):
    calculation_id: str
    calculation_type: CalculationType
    result: float
    unit: str
    alarm_count: int
