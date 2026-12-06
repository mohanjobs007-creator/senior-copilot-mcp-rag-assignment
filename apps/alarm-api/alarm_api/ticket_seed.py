"""Build synthetic support tickets from the existing alarm dataset."""

from datetime import timedelta

from alarm_api.seed import REFERENCE_TIME, SeedData
from domain.models import Alarm, AlarmState, Severity, Ticket, TicketStatus

# These are simulated historical findings, not verified operating guidance.
RESOLUTION_NOTES = {
    "Suction Pressure Low": "Investigation found low upstream deaerator level.",
    "High Vibration": "Inspection identified possible bearing wear; maintenance reviewed it.",
    "Motor Overcurrent": "Investigation identified an abnormal motor load.",
    "Motor Temperature High": "Maintenance identified restricted cooling airflow.",
    "Feedwater Valve Position Deviation": (
        "Inspection identified valve position feedback deviation."
    ),
    "Cooling Pressure Low": "Investigation identified a cooling pressure deviation.",
    "Flow Deviation": "Investigation identified an inconsistent flow measurement.",
}

PRIORITY = {
    Severity.CRITICAL: "P1",
    Severity.HIGH: "P2",
    Severity.MEDIUM: "P3",
    Severity.LOW: "P4",
}


def build_ticket_seed(data: SeedData) -> list[Ticket]:
    """Create 20 representative tickets from actual seeded alarm IDs."""
    assets = {asset.asset_id: asset for asset in data.assets}
    tickets: list[Ticket] = []

    def select(tag: str, name: str, state: AlarmState, count: int) -> list[Alarm]:
        matches = sorted(
            (
                alarm
                for alarm in data.alarms
                if alarm.asset_id == f"AST-{tag}"
                and alarm.alarm_name == name
                and alarm.state == state
                and (
                    state != AlarmState.CLEARED
                    or alarm.start_time + timedelta(hours=4) <= REFERENCE_TIME
                )
            ),
            key=lambda alarm: (alarm.start_time, alarm.alarm_id),
        )
        if state == AlarmState.CLEARED:
            # Prefer different dates instead of several events in a single burst.
            distinct: dict[str, Alarm] = {}
            for alarm in matches:
                distinct.setdefault(alarm.start_time.date().isoformat(), alarm)
            matches = list(distinct.values())
        if len(matches) < count:
            raise ValueError(f"Insufficient seeded alarms for {tag}: {name}")
        return matches[:count]

    def add_ticket(alarm: Alarm, *, is_open: bool = False, note: str | None = None) -> None:
        asset = assets[alarm.asset_id]
        opened = alarm.start_time + timedelta(minutes=10)
        resolved = max(
            opened + timedelta(hours=2),
            alarm.end_time or opened,
        )
        tickets.append(
            Ticket(
                ticket_id=f"INC-{10001 + len(tickets)}",
                short_description=f"{alarm.alarm_name} on {asset.name}",
                description=f"Investigation of alarm {alarm.alarm_id}: {alarm.message}",
                priority=PRIORITY[alarm.severity],
                status=TicketStatus.OPEN if is_open else TicketStatus.RESOLVED,
                asset_id=asset.asset_id,
                site=asset.site,
                alarm_ids=[alarm.alarm_id],
                opened_at=opened,
                resolved_at=None if is_open else resolved,
                resolution_notes=None if is_open else note or RESOLUTION_NOTES[alarm.alarm_name],
            )
        )

    # Eight boiler feed pump tickets, including one deliberately different finding.
    pump_alarms = select("BFP-101", "Suction Pressure Low", AlarmState.CLEARED, 6)
    for i, alarm in enumerate(pump_alarms):
        note = (
            "Deaerator level was normal; investigation identified a pressure sensor fault."
            if i == 0
            else None
        )
        add_ticket(alarm, note=note)
    add_ticket(select("BFP-101", "Suction Pressure Low", AlarmState.ACTIVE, 1)[0], is_open=True)
    add_ticket(select("BFP-102", "Bearing Temperature High", AlarmState.ACTIVE, 1)[0], is_open=True)

    # Five compressor tickets. Leave CMP-301's current alarm available for a new ticket.
    for alarm in select("CMP-301", "High Vibration", AlarmState.CLEARED, 4):
        add_ticket(alarm)
    add_ticket(select("CMP-401", "High Vibration", AlarmState.ACTIVE, 1)[0], is_open=True)

    # Three motor tickets.
    for alarm in select("MTR-501", "Motor Overcurrent", AlarmState.CLEARED, 2):
        add_ticket(alarm)
    add_ticket(select("MTR-502", "Motor Temperature High", AlarmState.CLEARED, 1)[0])

    # Four other tickets. An investigation may remain open even after its alarm clears.
    add_ticket(select("DEA-201", "Deaerator Level Low", AlarmState.CLEARED, 1)[0], is_open=True)
    add_ticket(select("FWV-101", "Feedwater Valve Position Deviation", AlarmState.CLEARED, 1)[0])
    add_ticket(select("PMP-501", "Cooling Pressure Low", AlarmState.CLEARED, 1)[0])
    add_ticket(select("PMP-601", "Flow Deviation", AlarmState.CLEARED, 1)[0])
    return tickets
