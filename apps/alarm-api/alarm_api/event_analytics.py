from collections import defaultdict
from datetime import datetime, timedelta

from typing_extensions import TypedDict

from domain.models import Alarm, Severity

SEVERITY_RANK = {
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
    Severity.CRITICAL: 4,
}


class CorrelationRow(TypedDict):
    asset_id_1: str
    asset_id_2: str
    support: int
    avg_lag_minutes: float
    example_alarm_ids: list[str]


def correlate_alarms(
    alarms: list[Alarm],
    *,
    asset_ids: list[str],
    lag_window_minutes: int = 15,
    severity_threshold: Severity = Severity.MEDIUM,
    min_support: int = 1,
) -> list[CorrelationRow]:

    if lag_window_minutes <= 0 or min_support <= 0:
        raise ValueError("Window and support must be positive")

    selected = set(asset_ids)
    window = timedelta(minutes=lag_window_minutes)

    eligible = sorted(
        (
            alarm
            for alarm in alarms
            if SEVERITY_RANK[alarm.severity] >= SEVERITY_RANK[severity_threshold]
        ),
        key=lambda a: (a.start_time, a.alarm_id),
    )

    pairs: dict[
        tuple[str, str],
        CorrelationRow,
    ] = {}

    for i, first in enumerate(eligible):
        for j in range(i + 1, len(eligible)):
            second = eligible[j]

            lag = second.start_time - first.start_time

            if lag > window:
                break

            if first.asset_id == second.asset_id:
                continue

            if (first.site, first.unit) != (
                second.site,
                second.unit,
            ):
                continue

            if selected and not (first.asset_id in selected or second.asset_id in selected):
                continue

            asset_1, asset_2 = sorted([first.asset_id, second.asset_id])
            key = (asset_1, asset_2)

            if key not in pairs:
                pairs[key] = {
                    "asset_id_1": asset_1,
                    "asset_id_2": asset_2,
                    "support": 0,
                    "avg_lag_minutes": 0.0,
                    "example_alarm_ids": [
                        first.alarm_id,
                        second.alarm_id,
                    ],
                }

            row = pairs[key]

            row["support"] += 1
            row["avg_lag_minutes"] += lag.total_seconds() / 60

    results: list[CorrelationRow] = []

    for row in pairs.values():
        if row["support"] >= min_support:
            row["avg_lag_minutes"] = round(
                row["avg_lag_minutes"] / row["support"],
                2,
            )
            results.append(row)

    return sorted(
        results,
        key=lambda row: (
            -row["support"],
            row["asset_id_1"],
            row["asset_id_2"],
        ),
    )


class FloodWindow(TypedDict):
    start: datetime
    end: datetime
    site: str
    unit: str
    alarm_count: int
    asset_ids: list[str]


def detect_floods(
    alarms: list[Alarm],
    *,
    threshold_count: int = 10,
    rolling_window_minutes: int = 10,
) -> list[FloodWindow]:

    if threshold_count <= 0 or rolling_window_minutes <= 0:
        raise ValueError("Threshold and window must be positive")

    window = timedelta(minutes=rolling_window_minutes)

    groups: dict[
        tuple[str, str],
        list[Alarm],
    ] = defaultdict(list)

    for alarm in alarms:
        groups[(alarm.site, alarm.unit)].append(alarm)

    results: list[FloodWindow] = []

    for (site, unit), rows in groups.items():
        rows.sort(key=lambda a: (a.start_time, a.alarm_id))

        left = 0
        intervals: list[tuple[int, int]] = []

        for right, alarm in enumerate(rows):
            while alarm.start_time - rows[left].start_time > window:
                left += 1

            count = right - left + 1

            if count >= threshold_count:
                if intervals and left <= intervals[-1][1]:
                    previous_start, _ = intervals[-1]

                    intervals[-1] = (
                        previous_start,
                        right,
                    )
                else:
                    intervals.append((left, right))

        for start, end in intervals:
            events = rows[start : end + 1]

            results.append(
                {
                    "start": events[0].start_time,
                    "end": events[-1].start_time,
                    "site": site,
                    "unit": unit,
                    "alarm_count": len(events),
                    "asset_ids": sorted({a.asset_id for a in events}),
                }
            )

    return sorted(
        results,
        key=lambda row: (
            row["start"],
            row["site"],
            row["unit"],
        ),
    )
