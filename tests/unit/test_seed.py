from datetime import timedelta

from alarm_api.seed import (
    DATA_START,
    REFERENCE_TIME,
    build_seed,
)

from domain.models import AlarmState, Severity


def test_seed_is_deterministic():
    assert build_seed() == build_seed()


def test_seed_contains_assets_and_alarms():
    data = build_seed()

    assert len(data.assets) > 0
    assert len(data.alarms) > 0


def test_asset_ids_are_unique():
    data = build_seed()
    ids = [asset.asset_id for asset in data.assets]

    assert len(ids) == len(set(ids))


def test_alarm_ids_are_unique():
    data = build_seed()
    ids = [alarm.alarm_id for alarm in data.alarms]

    assert len(ids) == len(set(ids))


def test_alarms_reference_valid_assets():
    data = build_seed()
    asset_ids = {asset.asset_id for asset in data.assets}

    assert all(alarm.asset_id in asset_ids for alarm in data.alarms)


def test_alarm_dates_are_valid():
    data = build_seed()

    assert all(DATA_START <= alarm.start_time <= REFERENCE_TIME for alarm in data.alarms)


def test_recurring_high_severity_alarms():
    data = build_seed()
    start = REFERENCE_TIME - timedelta(days=90)

    alarms = [
        alarm
        for alarm in data.alarms
        if alarm.asset_id == "AST-BFP-101"
        and alarm.severity == Severity.HIGH
        and start <= alarm.start_time <= REFERENCE_TIME
    ]

    assert len(alarms) >= 20


def test_east_refinery_has_active_alarms():
    data = build_seed()

    assert any(
        alarm.site == "EastRefinery" and alarm.state == AlarmState.ACTIVE for alarm in data.alarms
    )


def test_pump_102_has_active_alarm():
    data = build_seed()

    assert any(
        alarm.asset_id == "AST-BFP-102" and alarm.state == AlarmState.ACTIVE
        for alarm in data.alarms
    )


def test_required_sites_exist():
    data = build_seed()
    sites = {asset.site for asset in data.assets}

    assert {
        "EastRefinery",
        "NorthPlant",
        "SouthPlant",
    }.issubset(sites)


def test_motor_assets_exist_in_unit_5():
    data = build_seed()

    assert any(
        "motor" in asset.asset_type.lower() and asset.unit == "Unit 5" for asset in data.assets
    )
