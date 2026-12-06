from datetime import datetime
from typing import Literal

from alarm_api.decision_analytics import rationalization_candidates
from alarm_api.event_analytics import detect_floods
from domain.models import Alarm, Severity

CalculationType = Literal[
    "alarm_flood_index",
    "critical_alarm_density",
    "operator_response_efficiency",
    "nuisance_alarm_score",
]

KPI_DEFINITIONS: dict[CalculationType, dict[str, str]] = {
    "alarm_flood_index": {
        "formula": "100 * flood_alarm_count / total_alarms",
        "unit": "percent",
    },
    "critical_alarm_density": {
        "formula": "critical_alarm_count / elapsed_days",
        "unit": "alarms/day",
    },
    "operator_response_efficiency": {
        "formula": "100 * acknowledged_within_10min / total_alarms",
        "unit": "percent",
    },
    "nuisance_alarm_score": {
        "formula": "100 * review_candidate_alarm_count / total_alarms",
        "unit": "percent",
    },
}


def percentage(numerator: int, denominator: int) -> float:
    return round(100 * numerator / denominator, 2) if denominator else 0.0


def suppression_candidate_rate(
    alarms: list[Alarm],
    *,
    as_of: datetime,
) -> float:
    eligible = [a for a in alarms if a.severity in (Severity.LOW, Severity.MEDIUM)]

    candidates = rationalization_candidates(
        eligible,
        as_of=as_of,
        recurrence_threshold=5,
        stale_minutes_threshold=180,
    )

    candidate_ids = {alarm_id for row in candidates for alarm_id in row["alarm_ids"]}

    return percentage(len(candidate_ids), len(alarms))


def execute_calculation(
    calculation_type: CalculationType,
    alarms: list[Alarm],
    *,
    start_time: datetime,
    end_time: datetime,
) -> float:

    if end_time <= start_time:
        raise ValueError("Calculation requires a positive time range")

    alarms = [a for a in alarms if start_time <= a.start_time <= end_time]

    total = len(alarms)

    if calculation_type == "alarm_flood_index":
        floods = detect_floods(alarms)

        flood_count = sum(row["alarm_count"] for row in floods)

        return percentage(flood_count, total)

    if calculation_type == "critical_alarm_density":
        critical_count = sum(a.severity == Severity.CRITICAL for a in alarms)

        days = (end_time - start_time).total_seconds() / 86400

        return round(critical_count / days, 2)

    if calculation_type == "operator_response_efficiency":
        timely = sum(
            a.acknowledged_time is not None
            and 0 <= (a.acknowledged_time - a.start_time).total_seconds() <= 600
            and a.acknowledged_time <= end_time
            for a in alarms
        )

        return percentage(timely, total)

    if calculation_type == "nuisance_alarm_score":
        return suppression_candidate_rate(
            alarms,
            as_of=end_time,
        )

    raise ValueError(f"Unsupported calculation: {calculation_type}")
