from pathlib import Path

import pytest

from alarm_api.seed import build_seed
from alarm_api.ticket_seed import build_ticket_seed
from alarm_api.ticket_store import TicketStore
from domain.models import TicketStatus

from concurrent.futures import ThreadPoolExecutor

from alarm_api.ticket_store import (
    IdempotencyConflict,
    TicketNotFound,
)
from alarm_api.ticket_write_models import (
    TicketChanges,
    TicketDraft,
)


@pytest.fixture
def store(tmp_path: Path) -> TicketStore:
    database = tmp_path / "tickets.db"

    ticket_store = TicketStore(database)

    tickets = build_ticket_seed(build_seed())

    ticket_store.initialize(tickets)

    return ticket_store


def test_seed_ticket_count(store: TicketStore) -> None:
    assert len(store.list_tickets()) == 20


def test_get_ticket(store: TicketStore) -> None:
    ticket = store.get_ticket("INC-10001")

    assert ticket is not None
    assert ticket.ticket_id == "INC-10001"


def test_unknown_ticket(store: TicketStore) -> None:
    assert store.get_ticket("unknown-ticket") is None


def test_no_duplicate_seeding(store: TicketStore) -> None:
    tickets = build_ticket_seed(build_seed())

    store.initialize(tickets)

    assert len(store.list_tickets()) == 20


def test_database_persistence(tmp_path: Path) -> None:
    database = tmp_path / "persistent.db"

    first_store = TicketStore(database)

    first_store.initialize(build_ticket_seed(build_seed()))

    second_store = TicketStore(database)

    assert len(second_store.list_tickets()) == 20


def test_seed_does_not_overwrite(store: TicketStore) -> None:
    original = store.get_ticket("INC-10001")

    assert original is not None

    modified = original.model_copy(update={"short_description": "Modified seed"})

    store.initialize([modified])

    assert store.get_ticket("INC-10001") == original


def test_search_historical_compressor_tickets(
    store: TicketStore,
) -> None:
    results = store.search_tickets(
        asset_id="AST-CMP-301",
        text="High Vibration",
        historical_only=True,
    )

    assert len(results) == 4
    assert all(ticket.status == TicketStatus.RESOLVED for ticket in results)


def test_search_open_tickets(
    store: TicketStore,
) -> None:
    results = store.search_tickets(open_only=True)

    assert len(results) == 4

    assert all(ticket.status == TicketStatus.OPEN for ticket in results)


def test_search_case_insensitive(
    store: TicketStore,
) -> None:
    results = store.search_tickets(
        text="HIGH VIBRATION",
        historical_only=True,
    )

    assert len(results) == 4


def test_search_no_matches(
    store: TicketStore,
) -> None:
    results = store.search_tickets(
        text="unknown-equipment",
    )

    assert results == []


@pytest.fixture
def draft(store: TicketStore) -> TicketDraft:
    original = store.get_ticket("INC-10001")
    assert original is not None

    return TicketDraft(
        short_description="Test incident",
        description="Investigate equipment alarm",
        priority="P2",
        asset_id=original.asset_id,
        site=original.site,
        alarm_ids=original.alarm_ids,
    )


def test_create_ticket(store, draft):
    ticket = store.create_ticket(
        draft,
        idempotency_key="create-1",
    )

    assert ticket.status == TicketStatus.OPEN
    assert len(store.list_tickets()) == 21
    assert store.get_ticket(ticket.ticket_id) == ticket


def test_create_idempotency(store, draft):
    first = store.create_ticket(
        draft,
        idempotency_key="create-2",
    )

    second = store.create_ticket(
        draft,
        idempotency_key="create-2",
    )

    assert first == second
    assert len(store.list_tickets()) == 21


def test_idempotency_conflict(store, draft):
    store.create_ticket(
        draft,
        idempotency_key="create-3",
    )

    modified = draft.model_copy(update={"priority": "P1"})

    with pytest.raises(IdempotencyConflict):
        store.create_ticket(
            modified,
            idempotency_key="create-3",
        )

    assert len(store.list_tickets()) == 21


def test_update_ticket(store):
    ticket = store.update_ticket(
        "INC-10001",
        TicketChanges(priority="P1"),
        idempotency_key="update-1",
    )

    assert ticket.priority == "P1"
    assert len(store.list_tickets()) == 20
    assert store.get_ticket("INC-10001") == ticket


def test_update_idempotency(store):
    changes = TicketChanges(priority="P1")

    first = store.update_ticket(
        "INC-10001",
        changes,
        idempotency_key="update-2",
    )

    second = store.update_ticket(
        "INC-10001",
        changes,
        idempotency_key="update-2",
    )

    assert first == second


def test_unknown_ticket_update(store):
    with pytest.raises(TicketNotFound):
        store.update_ticket(
            "unknown-ticket",
            TicketChanges(priority="P1"),
            idempotency_key="update-3",
        )


def test_idempotency_survives_restart(store, draft):
    first = store.create_ticket(
        draft,
        idempotency_key="persistent-key",
    )

    restarted_store = TicketStore(store.database_path)

    second = restarted_store.create_ticket(
        draft,
        idempotency_key="persistent-key",
    )

    assert first == second
    assert len(restarted_store.list_tickets()) == 21


def test_concurrent_ticket_creation(
    store: TicketStore,
    draft: TicketDraft,
) -> None:

    def create() -> str:
        ticket = store.create_ticket(
            draft,
            idempotency_key="concurrent-create-1",
        )
        return ticket.ticket_id

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(create) for _ in range(4)]

        ticket_ids = [future.result() for future in futures]

    assert len(set(ticket_ids)) == 1
    assert len(store.list_tickets()) == 21


def test_replay_returns_original_response(
    store: TicketStore,
) -> None:

    ticket_id = "INC-10001"

    first = store.update_ticket(
        ticket_id,
        TicketChanges(priority="P1"),
        idempotency_key="original-update",
    )

    store.update_ticket(
        ticket_id,
        TicketChanges(priority="P2"),
        idempotency_key="second-update",
    )

    replay = store.update_ticket(
        ticket_id,
        TicketChanges(priority="P1"),
        idempotency_key="original-update",
    )

    assert replay == first
    assert replay.priority == "P1"

    current = store.get_ticket(ticket_id)

    assert current is not None
    assert current.priority == "P2"
