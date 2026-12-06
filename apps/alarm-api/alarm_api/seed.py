"""Deterministic synthetic industrial assets and alarms for the simulator."""

import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from domain.models import Alarm, AlarmState, Asset, Severity

from typing import Literal

DATA_START = datetime(2026, 5, 1, tzinfo=UTC)
REFERENCE_TIME = datetime(2026, 12, 5, tzinfo=UTC)

# Asset definitions: ID suffix, name, type, site, unit, criticality.
ASSET_SPECS = [
    ("BFP-101", "Boiler Feed Pump 101", "boiler_feed_pump", "EastRefinery", "Unit 2", "high"),
    ("BFP-102", "Boiler Feed Pump 102", "boiler_feed_pump", "EastRefinery", "Unit 2", "medium"),
    ("DEA-201", "Deaerator 201", "deaerator", "EastRefinery", "Unit 2", "high"),
    ("FWV-101", "Feedwater Control Valve 101", "control_valve", "EastRefinery", "Unit 2", "medium"),
    ("CMP-301", "Compressor 301", "compressor", "EastRefinery", "Unit 3", "high"),
    ("CMP-401", "Compressor 401", "compressor", "WestTerminal", "Unit 1", "high"),
    ("PMP-501", "Cooling Pump 501", "pump", "NorthPlant", "Unit 1", "medium"),
    ("PMP-601", "Process Pump 601", "pump", "SouthPlant", "Unit 4", "medium"),
    ("MTR-501", "Motor 501", "motor", "SouthPlant", "Unit 5", "high"),
    ("MTR-502", "Motor 502", "motor", "SouthPlant", "Unit 5", "high"),
]


@dataclass(frozen=True)
class SeedData:
    assets: list[Asset]
    alarms: list[Alarm]


def build_seed(seed: int = 42) -> SeedData:
    rng = random.Random(seed)  # noqa: S311 - synthetic data, not cryptography
    assets = [
        Asset(
            asset_id=f"AST-{tag}",
            name=name,
            tag=tag,
            asset_type=asset_type,
            site=site,
            unit=unit,
            criticality=criticality,
            aliases=[tag, tag.replace("-", " ")],
        )
        for tag, name, asset_type, site, unit, criticality in ASSET_SPECS
    ]
    by_tag = {asset.tag: asset for asset in assets}
    alarms: list[Alarm] = []

    def add_alarm(
        tag: str,
        name: str,
        severity: Severity,
        start: datetime,
        *,
        active: bool = False,
        duration: int = 60,
    ) -> None:
        if not DATA_START <= start <= REFERENCE_TIME:
            return
        asset = by_tag[tag]
        end = start + timedelta(minutes=duration)
        is_active = active or end > REFERENCE_TIME
        ack = start + timedelta(minutes=rng.randint(1, min(25, duration)))
        alarm_type: Literal["process", "safety", "device"]

        if name in {"Pump Trip", "Motor Overcurrent"}:
            alarm_type = "safety"

        elif name in {
            "High Vibration",
            "Motor Temperature High",
            "Bearing Temperature High",
        }:
            alarm_type = "device"

        else:
            alarm_type = "process"
        alarms.append(
            Alarm(
                alarm_id=f"AL-{len(alarms) + 1:06d}",
                asset_id=asset.asset_id,
                alarm_name=name,
                severity=severity,
                state=AlarmState.ACTIVE if is_active else AlarmState.CLEARED,
                start_time=start,
                acknowledged_time=None if is_active else ack,
                end_time=None if is_active else end,
                site=asset.site,
                unit=asset.unit,
                message=f"{name} on {asset.name}",
                alarm_type=alarm_type,
            )
        )

    # 1. Weekly pump recurrence and preceding correlated alarms (Wednesday).
    base = DATA_START + timedelta(days=5, hours=6)
    while base <= REFERENCE_TIME - timedelta(hours=12):
        t = base + timedelta(minutes=rng.randint(-20, 20))
        add_alarm("DEA-201", "Deaerator Level Low", Severity.MEDIUM, t - timedelta(minutes=12))
        add_alarm(
            "FWV-101",
            "Feedwater Valve Position Deviation",
            Severity.MEDIUM,
            t - timedelta(minutes=7),
        )
        for i in range(rng.randint(4, 6)):
            add_alarm("BFP-101", "Suction Pressure Low", Severity.HIGH, t + timedelta(minutes=i))
        if rng.random() < 0.25:
            add_alarm("BFP-101", "Pump Trip", Severity.CRITICAL, t + timedelta(minutes=25))
        base += timedelta(weeks=1)

    # 2. Low-severity background alarms on every asset.
    for asset in assets:
        for day in range((REFERENCE_TIME - DATA_START).days):
            if rng.random() < 0.25:
                t = DATA_START + timedelta(days=day, minutes=rng.randint(0, 1439))
                add_alarm(asset.tag, "Operating Parameter Deviation", Severity.LOW, t)

    # 3. Compressor history, motor correlation and stale/nuisance events.
    for week in range(30):
        t = DATA_START + timedelta(weeks=week, hours=9)
        add_alarm("CMP-301", "High Vibration", Severity.HIGH, t)
        add_alarm("MTR-501", "Motor Overcurrent", Severity.HIGH, t)
        add_alarm("MTR-502", "Motor Temperature High", Severity.HIGH, t + timedelta(minutes=5))
        add_alarm("PMP-501", "Cooling Pressure Low", Severity.MEDIUM, t, duration=240)
        add_alarm("PMP-601", "Flow Deviation", Severity.MEDIUM, t)

    # 4. Two Unit 2 floods, including one inside the Postman date window.
    for t in (datetime(2026, 6, 10, 3, tzinfo=UTC), datetime(2026, 10, 14, 14, tzinfo=UTC)):
        for i in range(24):
            tag = rng.choice(["BFP-101", "BFP-102", "DEA-201", "FWV-101"])
            add_alarm(tag, "Process Deviation", Severity.MEDIUM, t + timedelta(seconds=20 * i))

    # 5. Current active alarms, including decoys for site/severity filtering.
    for tag, name, severity, hours in [
        ("CMP-301", "High Vibration", Severity.CRITICAL, 3),
        ("BFP-101", "Suction Pressure Low", Severity.HIGH, 2),
        ("BFP-102", "Bearing Temperature High", Severity.MEDIUM, 4),
        ("CMP-401", "High Vibration", Severity.CRITICAL, 1),
    ]:
        add_alarm(tag, name, severity, REFERENCE_TIME - timedelta(hours=hours), active=True)

    alarms.sort(key=lambda alarm: (alarm.start_time, alarm.alarm_id))
    return SeedData(assets=assets, alarms=alarms)
