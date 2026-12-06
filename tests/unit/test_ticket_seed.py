from alarm_api.seed import REFERENCE_TIME, build_seed
from alarm_api.ticket_seed import build_ticket_seed

from domain.models import TicketStatus


def test_ticket_seed_is_deterministic():
    data = build_seed()
    assert build_ticket_seed(data) == build_ticket_seed(data)


def test_ticket_count():
    tickets = build_ticket_seed(build_seed())
    assert len(tickets) == 20


def test_ticket_ids_are_unique():
    tickets = build_ticket_seed(build_seed())
    ids = [ticket.ticket_id for ticket in tickets]

    assert len(ids) == len(set(ids))


def test_tickets_reference_valid_assets():
    data = build_seed()
    tickets = build_ticket_seed(data)

    asset_ids = {asset.asset_id for asset in data.assets}

    assert all(ticket.asset_id in asset_ids for ticket in tickets)


def test_tickets_reference_valid_alarms():
    data = build_seed()
    tickets = build_ticket_seed(data)

    alarm_ids = {alarm.alarm_id for alarm in data.alarms}

    for ticket in tickets:
        assert ticket.alarm_ids
        assert all(alarm_id in alarm_ids for alarm_id in ticket.alarm_ids)


def test_open_tickets_exist():
    tickets = build_ticket_seed(build_seed())

    assert any(ticket.status == TicketStatus.OPEN for ticket in tickets)


def test_resolved_tickets_exist():
    tickets = build_ticket_seed(build_seed())

    assert any(ticket.status == TicketStatus.RESOLVED for ticket in tickets)


def test_resolved_tickets_have_resolution_notes():
    tickets = build_ticket_seed(build_seed())

    for ticket in tickets:
        if ticket.status == TicketStatus.RESOLVED:
            assert ticket.resolution_notes
            assert ticket.resolved_at is not None


def test_ticket_dates_are_valid():
    tickets = build_ticket_seed(build_seed())

    for ticket in tickets:
        assert ticket.opened_at <= REFERENCE_TIME

        if ticket.resolved_at is not None:
            assert ticket.opened_at <= ticket.resolved_at <= REFERENCE_TIME


def test_ticket_and_alarm_context_matches():
    data = build_seed()
    tickets = build_ticket_seed(data)

    alarms = {alarm.alarm_id: alarm for alarm in data.alarms}

    for ticket in tickets:
        for alarm_id in ticket.alarm_ids:
            alarm = alarms[alarm_id]

            assert ticket.asset_id == alarm.asset_id
            assert ticket.site == alarm.site
            assert ticket.opened_at >= alarm.start_time


def test_open_tickets_are_not_resolved():
    tickets = build_ticket_seed(build_seed())

    for ticket in tickets:
        if ticket.status == TicketStatus.OPEN:
            assert ticket.resolved_at is None
