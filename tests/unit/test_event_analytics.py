from datetime import UTC, datetime, timedelta

from alarm_api.event_analytics import (
    correlate_alarms,
    detect_floods,
)

from domain.models import Alarm, AlarmState, Severity

NOW = datetime(2026, 6, 10, tzinfo=UTC)


def make_alarm(
    alarm_id: str,
    asset_id: str,
    minute: int,
    severity: Severity = Severity.HIGH,
    site: str = "EastRefinery",
) -> Alarm:
    return Alarm(
        alarm_id=alarm_id,
        asset_id=asset_id,
        alarm_name="Process Deviation",
        severity=severity,
        state=AlarmState.ACTIVE,
        start_time=NOW + timedelta(minutes=minute),
        site=site,
        unit="Unit 2",
        message="Synthetic test alarm",
    )


def test_alarm_correlation():
    alarms = [
        make_alarm("AL-1", "DEA-201", 0),
        make_alarm("AL-2", "BFP-101", 12),
    ]

    result = correlate_alarms(
        alarms,
        asset_ids=["BFP-101"],
        lag_window_minutes=15,
    )

    assert len(result) == 1
    assert result[0]["support"] == 1


def test_correlation_outside_window():
    alarms = [
        make_alarm("AL-1", "DEA-201", 0),
        make_alarm("AL-2", "BFP-101", 20),
    ]

    result = correlate_alarms(
        alarms,
        asset_ids=["BFP-101"],
        lag_window_minutes=15,
    )

    assert result == []


def test_correlation_severity_threshold():
    alarms = [
        make_alarm("AL-1", "DEA-201", 0, Severity.LOW),
        make_alarm("AL-2", "BFP-101", 5),
    ]

    result = correlate_alarms(
        alarms,
        asset_ids=["BFP-101"],
        severity_threshold=Severity.MEDIUM,
    )

    assert result == []


def test_correlation_different_sites():
    alarms = [
        make_alarm("AL-1", "DEA-201", 0),
        make_alarm(
            "AL-2",
            "BFP-101",
            5,
            site="WestTerminal",
        ),
    ]

    result = correlate_alarms(
        alarms,
        asset_ids=["BFP-101"],
    )

    assert result == []


def test_flood_detected():
    alarms = [make_alarm(f"AL-{i}", "BFP-101", i) for i in range(10)]

    result = detect_floods(
        alarms,
        threshold_count=10,
        rolling_window_minutes=10,
    )

    assert len(result) == 1
    assert result[0]["alarm_count"] == 10


def test_no_flood():
    alarms = [make_alarm(f"AL-{i}", "BFP-101", i * 20) for i in range(10)]

    result = detect_floods(
        alarms,
        threshold_count=10,
        rolling_window_minutes=10,
    )

    assert result == []


def test_overlapping_flood_windows():
    alarms = [make_alarm(f"AL-{i}", "BFP-101", i) for i in range(15)]

    result = detect_floods(
        alarms,
        threshold_count=10,
        rolling_window_minutes=10,
    )

    assert len(result) == 1
    assert result[0]["alarm_count"] == 15


def test_empty_alarm_data():
    assert correlate_alarms([], asset_ids=[]) == []
    assert detect_floods([]) == []
