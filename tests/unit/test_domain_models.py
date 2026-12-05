from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from domain.models import Alarm, Citation, Severity

NOW = datetime(2026, 12, 5, 8, 30, tzinfo=UTC)


def make_alarm(**overrides):
    data = {
        "alarm_id": "AL-1",
        "asset_id": "BFP-101",
        "alarm_name": "Suction Pressure Low",
        "severity": "high",
        "state": "active",
        "start_time": NOW,
        "site": "EastRefinery",
        "unit": "Unit 2",
        "message": "Suction pressure low",
    }
    data.update(overrides)
    return Alarm(**data)


def test_valid_alarm_round_trips_through_json():
    alarm = make_alarm()
    assert Alarm.model_validate_json(alarm.model_dump_json()) == alarm
    assert alarm.severity is Severity.HIGH


def test_unknown_severity_is_rejected():
    with pytest.raises(ValidationError):
        make_alarm(severity="urgent")


def test_naive_datetime_is_rejected():
    with pytest.raises(ValidationError):
        make_alarm(raised_at=datetime(2026, 12, 5, 8, 30))


def test_unknown_fields_are_rejected():
    with pytest.raises(ValidationError):
        make_alarm(surprise="field")


def test_citation_number_starts_at_one():
    with pytest.raises(ValidationError):
        Citation(n=0, kind="document", source="guide.md", passage="text")
