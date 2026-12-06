from datetime import UTC, datetime

from alarm_api.decision_analytics import (
    priority_score,
    rationalization_candidates,
    recommend_actions,
)
from alarm_api.seed import build_seed

from domain.models import AlarmState, Severity

NOW = datetime(2026, 12, 5, tzinfo=UTC)


def test_recurring_alarm_candidates():
    data = build_seed()

    results = rationalization_candidates(
        data.alarms,
        as_of=NOW,
        recurrence_threshold=5,
    )

    assert any(
        row["asset_id"] == "AST-BFP-101"
        and row["alarm_name"] == "Suction Pressure Low"
        and "recurring" in row["reasons"]
        for row in results
    )


def test_stale_alarm_candidates():
    data = build_seed()

    results = rationalization_candidates(
        data.alarms,
        as_of=NOW,
        stale_minutes_threshold=180,
    )

    assert any(row["asset_id"] == "AST-PMP-501" and "stale" in row["reasons"] for row in results)


def test_critical_alarm_priority():
    data = build_seed()

    asset = next(a for a in data.assets if a.asset_id == "AST-CMP-301")

    alarm = next(
        a
        for a in data.alarms
        if a.asset_id == asset.asset_id
        and a.severity == Severity.CRITICAL
        and a.state == AlarmState.ACTIVE
    )

    result = priority_score(alarm, asset, data.alarms)

    assert 90 <= result["score"] <= 100


def test_recommendations_optional_context():
    data = build_seed()

    alarm = data.alarms[0]

    asset = next(a for a in data.assets if a.asset_id == alarm.asset_id)

    result = recommend_actions(
        alarm,
        asset,
        data.alarms,
        include_related=False,
        include_asset_context=False,
        include_historical_pattern=False,
    )

    assert result["recommended_actions"]
    assert result["related_alarm_ids"] == []
    assert result["asset_context"] is None
    assert result["historical_count"] is None
