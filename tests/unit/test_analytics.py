from datetime import UTC, datetime, timedelta

import pytest

from alarm_api.analytics import calculate_kpis, summarize_alarms
from domain.models import Alarm, AlarmState, Severity

from alarm_api.analytics import (
    calculate_kpis,
    calculate_trends,
    summarize_alarms,
)

NOW = datetime(2026, 6, 1, tzinfo=UTC)


def make_alarm(
    alarm_id,
    alarm_name,
    severity,
    ack_delay=None,
):
    return Alarm(
        alarm_id=alarm_id,
        asset_id="AST-BFP-101",
        alarm_name=alarm_name,
        severity=severity,
        state=AlarmState.ACTIVE,
        start_time=NOW,
        acknowledged_time=(NOW + timedelta(minutes=ack_delay) if ack_delay is not None else None),
        site="EastRefinery",
        unit="Unit 2",
        message=alarm_name,
    )


@pytest.fixture
def sample_alarms():
    return [
        make_alarm(
            "AL-1",
            "Suction Pressure Low",
            Severity.HIGH,
            5,
        ),
        make_alarm(
            "AL-2",
            "Suction Pressure Low",
            Severity.CRITICAL,
            15,
        ),
        make_alarm(
            "AL-3",
            "Bearing Temperature High",
            Severity.LOW,
            10,
        ),
        make_alarm(
            "AL-4",
            "Pump Trip",
            Severity.CRITICAL,
        ),
    ]


def test_alarm_count(sample_alarms):
    result = calculate_kpis(
        sample_alarms,
        ["alarm_count"],
    )

    assert result["alarm_count"] == 4


def test_critical_count(sample_alarms):
    result = calculate_kpis(
        sample_alarms,
        ["critical_count"],
    )

    assert result["critical_count"] == 2


def test_average_ack_delay(sample_alarms):
    result = calculate_kpis(
        sample_alarms,
        ["avg_ack_delay"],
    )

    assert result["avg_ack_delay"] == pytest.approx(10.0)


def test_recurring_rate(sample_alarms):
    result = calculate_kpis(
        sample_alarms,
        ["recurring_rate"],
    )

    assert result["recurring_rate"] == pytest.approx(50.0)


def test_empty_alarm_list():
    result = calculate_kpis(
        [],
        ["alarm_count", "avg_ack_delay"],
    )

    assert result["alarm_count"] == 0
    assert result["avg_ack_delay"] is None


def test_requested_kpis_only(sample_alarms):
    result = calculate_kpis(
        sample_alarms,
        ["alarm_count"],
    )

    assert result == {"alarm_count": 4}


def test_summary_group_by_alarm_name(sample_alarms):
    result = summarize_alarms(
        sample_alarms,
        group_by=["alarm_name"],
        kpis=["alarm_count"],
    )

    counts = {row["group"]["alarm_name"]: row["metrics"]["alarm_count"] for row in result}

    assert counts == {
        "Suction Pressure Low": 2,
        "Bearing Temperature High": 1,
        "Pump Trip": 1,
    }


def test_summary_group_by_severity(sample_alarms):
    result = summarize_alarms(
        sample_alarms,
        group_by=["severity"],
        kpis=["alarm_count"],
    )

    counts = {row["group"]["severity"]: row["metrics"]["alarm_count"] for row in result}

    assert counts == {
        "high": 1,
        "critical": 2,
        "low": 1,
    }


def test_daily_trend(sample_alarms):
    alarms = sample_alarms + [
        make_alarm(
            "AL-5",
            "Pump Trip",
            Severity.HIGH,
        ).model_copy(update={"start_time": NOW + timedelta(days=1)})
    ]

    result = calculate_trends(
        alarms,
        start_time=NOW,
        end_time=NOW + timedelta(days=1),
        metrics=["alarm_count"],
    )

    assert len(result) == 2
    assert result[0]["date"] == "2026-06-01"
    assert result[0]["metrics"]["alarm_count"] == 4
    assert result[1]["metrics"]["alarm_count"] == 1


def test_trend_empty_day(sample_alarms):
    result = calculate_trends(
        sample_alarms,
        start_time=NOW,
        end_time=NOW + timedelta(days=2),
        metrics=["alarm_count", "avg_ack_delay"],
    )

    assert len(result) == 3
    assert result[1]["metrics"]["alarm_count"] == 0
    assert result[1]["metrics"]["avg_ack_delay"] is None


def test_trend_invalid_time_range():
    with pytest.raises(ValueError):
        calculate_trends(
            [],
            start_time=NOW,
            end_time=NOW - timedelta(days=1),
            metrics=["alarm_count"],
        )
