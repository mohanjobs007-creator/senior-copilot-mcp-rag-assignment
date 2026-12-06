from collections import Counter, defaultdict
from typing import TypedDict

from domain.models import Alarm, Severity


from datetime import UTC, date, datetime, timedelta

from alarm_api.calculations import suppression_candidate_rate

from datetime import datetime

MetricValue = int | float | None


class SummaryRow(TypedDict):
    group: dict[str, str]
    metrics: dict[str, MetricValue]


def calculate_kpis(
    alarms: list[Alarm],
    kpis: list[str],
    *,
    as_of: datetime | None = None,
) -> dict[str, MetricValue]:

    counts = Counter((a.asset_id, a.alarm_name) for a in alarms)

    delays = [
        (a.acknowledged_time - a.start_time).total_seconds() / 60
        for a in alarms
        if a.acknowledged_time is not None
    ]

    recurring_count = sum(count for count in counts.values() if count > 1)

    total = len(alarms)

    reference_time = as_of or max(
        (a.end_time or a.start_time for a in alarms),
        default=None,
    )
    available: dict[str, MetricValue] = {
        "alarm_count": total,
        "critical_count": sum(a.severity == Severity.CRITICAL for a in alarms),
        "avg_ack_delay": (round(sum(delays) / len(delays), 2) if delays else None),
        "recurring_rate": (round(100 * recurring_count / total, 2) if total else 0.0),
        "suppression_candidate_rate": (
            suppression_candidate_rate(
                alarms,
                as_of=reference_time,
            )
            if reference_time is not None and "suppression_candidate_rate" in kpis
            else 0.0
        ),
    }

    for kpi in kpis:
        if kpi not in available:
            raise ValueError(f"Unsupported KPI: {kpi}")

    return {kpi: available[kpi] for kpi in kpis}


def summarize_alarms(
    alarms: list[Alarm],
    group_by: list[str],
    kpis: list[str],
    *,
    asset_names: dict[str, str] | None = None,
    as_of: datetime | None = None,
) -> list[SummaryRow]:

    allowed_fields = {
        "asset_id",
        "asset_name",
        "alarm_name",
        "severity",
        "site",
        "unit",
    }

    for field in group_by:
        if field not in allowed_fields:
            raise ValueError(f"Unsupported grouping field: {field}")

    calculate_kpis([], kpis)

    names = asset_names or {}

    groups: dict[tuple[str, ...], list[Alarm]] = defaultdict(list)

    for alarm in alarms:
        key = tuple(
            names[alarm.asset_id] if field == "asset_name" else str(getattr(alarm, field))
            for field in group_by
        )

        groups[key].append(alarm)

    return [
        {
            "group": dict(zip(group_by, key, strict=True)),
            "metrics": calculate_kpis(rows, kpis, as_of=as_of),
        }
        for key, rows in sorted(groups.items())
    ]


class TrendRow(TypedDict):
    date: str
    metrics: dict[str, MetricValue]


def calculate_trends(
    alarms: list[Alarm],
    *,
    start_time: datetime,
    end_time: datetime,
    metrics: list[str],
) -> list[TrendRow]:

    if start_time > end_time:
        raise ValueError("Invalid time range")

    first_day = start_time.astimezone(UTC).date()
    last_day = end_time.astimezone(UTC).date()

    days = (last_day - first_day).days + 1

    if days > 366:
        raise ValueError("Maximum trend range is 366 days")

    groups: dict[date, list[Alarm]] = defaultdict(list)

    for alarm in alarms:
        if start_time <= alarm.start_time <= end_time:
            day = alarm.start_time.astimezone(UTC).date()
            groups[day].append(alarm)

    results: list[TrendRow] = []

    for i in range(days):
        day = first_day + timedelta(days=i)

        results.append(
            {
                "date": day.isoformat(),
                "metrics": calculate_kpis(
                    groups.get(day, []),
                    metrics,
                ),
            }
        )

    return results
