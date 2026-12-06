from collections import defaultdict
from datetime import datetime, timedelta

from typing_extensions import TypedDict

from domain.models import Alarm, AlarmState, Asset, Severity


class RationalizationRow(TypedDict):
    asset_id: str
    alarm_name: str
    recurrence_count: int
    stale_count: int
    reasons: list[str]
    alarm_ids: list[str]


def rationalization_candidates(
    alarms: list[Alarm],
    *,
    as_of: datetime,
    recurrence_threshold: int = 5,
    stale_minutes_threshold: int = 180,
) -> list[RationalizationRow]:

    groups: dict[tuple[str, str], list[Alarm]] = defaultdict(list)

    for alarm in alarms:
        if alarm.start_time <= as_of:
            key = (alarm.asset_id, alarm.alarm_name)
            groups[key].append(alarm)

    results: list[RationalizationRow] = []

    for (asset_id, alarm_name), rows in groups.items():
        reasons: list[str] = []
        stale_count = 0

        if len(rows) >= recurrence_threshold:
            reasons.append("recurring")

        for alarm in rows:
            end = min(
                alarm.end_time or as_of,
                as_of,
            )

            duration = (end - alarm.start_time).total_seconds() / 60

            if duration >= stale_minutes_threshold:
                stale_count += 1

        if stale_count:
            reasons.append("stale")

        if reasons:
            results.append(
                {
                    "asset_id": asset_id,
                    "alarm_name": alarm_name,
                    "recurrence_count": len(rows),
                    "stale_count": stale_count,
                    "reasons": reasons,
                    "alarm_ids": sorted(a.alarm_id for a in rows),
                }
            )

    return sorted(
        results,
        key=lambda row: (
            -row["recurrence_count"],
            row["asset_id"],
            row["alarm_name"],
        ),
    )


class PriorityResult(TypedDict):
    alarm_id: str
    score: int
    factors: dict[str, int]


def historical_count(
    alarm: Alarm,
    alarms: list[Alarm],
) -> int:

    cutoff = alarm.start_time - timedelta(days=30)

    return sum(
        other.asset_id == alarm.asset_id
        and other.alarm_name == alarm.alarm_name
        and other.alarm_id != alarm.alarm_id
        and cutoff <= other.start_time < alarm.start_time
        for other in alarms
    )


def priority_score(
    alarm: Alarm,
    asset: Asset,
    alarms: list[Alarm],
) -> PriorityResult:

    severity_weights = {
        Severity.LOW: 10,
        Severity.MEDIUM: 25,
        Severity.HIGH: 50,
        Severity.CRITICAL: 70,
    }

    factors = {
        "severity": severity_weights[alarm.severity],
        "asset_criticality": {
            "high": 10,
            "medium": 5,
        }.get(asset.criticality or "", 0),
        "active": (10 if alarm.state != AlarmState.CLEARED else 0),
        "unacknowledged": (5 if alarm.acknowledged_time is None else 0),
        "recurrence": (5 if historical_count(alarm, alarms) >= 5 else 0),
    }

    return {
        "alarm_id": alarm.alarm_id,
        "score": min(100, sum(factors.values())),
        "factors": factors,
    }


class RecommendationResult(TypedDict):
    alarm_id: str
    recommended_actions: list[str]
    related_alarm_ids: list[str]
    asset_context: Asset | None
    historical_count: int | None


def recommend_actions(
    alarm: Alarm,
    asset: Asset,
    alarms: list[Alarm],
    *,
    include_related: bool = True,
    include_asset_context: bool = True,
    include_historical_pattern: bool = True,
) -> RecommendationResult:

    actions = [
        "Review the alarm details and equipment status.",
        "Consult the approved troubleshooting procedure.",
    ]

    if alarm.severity == Severity.CRITICAL:
        actions.append("Escalate according to the approved critical alarm procedure.")

    count = historical_count(alarm, alarms)

    if include_historical_pattern and count >= 5:
        actions.append("Review previous occurrences and historical incident resolutions.")

    related: list[Alarm] = []

    if include_related:
        related = [
            other
            for other in alarms
            if other.asset_id != alarm.asset_id
            and other.site == alarm.site
            and other.unit == alarm.unit
            and timedelta(0) <= alarm.start_time - other.start_time <= timedelta(minutes=15)
        ]

        related.sort(
            key=lambda a: (a.start_time, a.alarm_id),
            reverse=True,
        )

        if related:
            actions.append("Investigate temporally related equipment alarms.")

    return {
        "alarm_id": alarm.alarm_id,
        "recommended_actions": actions,
        "related_alarm_ids": [a.alarm_id for a in related[:10]],
        "asset_context": (asset if include_asset_context else None),
        "historical_count": (count if include_historical_pattern else None),
    }
