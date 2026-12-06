from datetime import UTC, datetime, timedelta

import pytest
from alarm_api.calculations import execute_calculation

from domain.models import Alarm, AlarmState, Severity

NOW = datetime(2026, 6, 1, tzinfo=UTC)


def make_alarm(
    index: int,
    severity: Severity,
    ack_delay: int = 5,
) -> Alarm:
    start = NOW + timedelta(minutes=index)

    return Alarm(
        alarm_id=f"AL-{index}",
        asset_id="AST-BFP-101",
        alarm_name="Process Deviation",
        severity=severity,
        state=AlarmState.CLEARED,
        start_time=start,
        acknowledged_time=start + timedelta(minutes=ack_delay),
        end_time=start + timedelta(minutes=60),
        site="EastRefinery",
        unit="Unit 2",
        message="Synthetic test alarm",
    )


def test_flood_index():
    alarms = [make_alarm(i, Severity.MEDIUM) for i in range(10)]

    result = execute_calculation(
        "alarm_flood_index",
        alarms,
        start_time=NOW,
        end_time=NOW + timedelta(days=1),
    )

    assert result == pytest.approx(100.0)


def test_critical_density():
    alarms = [
        make_alarm(0, Severity.CRITICAL),
        make_alarm(1, Severity.CRITICAL),
        make_alarm(2, Severity.HIGH),
    ]

    result = execute_calculation(
        "critical_alarm_density",
        alarms,
        start_time=NOW,
        end_time=NOW + timedelta(days=2),
    )

    assert result == pytest.approx(1.0)


def test_operator_efficiency():
    alarms = [
        make_alarm(0, Severity.HIGH, 5),
        make_alarm(1, Severity.HIGH, 8),
        make_alarm(2, Severity.HIGH, 20),
        make_alarm(3, Severity.HIGH, 15),
    ]

    result = execute_calculation(
        "operator_response_efficiency",
        alarms,
        start_time=NOW,
        end_time=NOW + timedelta(days=1),
    )

    assert result == pytest.approx(50.0)


def test_nuisance_score():
    alarms = [make_alarm(i, Severity.LOW) for i in range(5)]

    alarms.append(make_alarm(6, Severity.CRITICAL))

    result = execute_calculation(
        "nuisance_alarm_score",
        alarms,
        start_time=NOW,
        end_time=NOW + timedelta(days=1),
    )

    assert result == pytest.approx(83.33)


def test_empty_dataset():
    result = execute_calculation(
        "alarm_flood_index",
        [],
        start_time=NOW,
        end_time=NOW + timedelta(days=1),
    )

    assert result == 0.0
