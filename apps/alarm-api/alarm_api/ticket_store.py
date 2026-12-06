import sqlite3
from contextlib import closing
from pathlib import Path

from domain.models import Ticket
from domain.models import Ticket, TicketStatus

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import uuid4

from alarm_api.ticket_write_models import (
    TicketChanges,
    TicketDraft,
)


class IdempotencyConflict(ValueError):
    pass


class TicketNotFound(LookupError):
    pass


def request_fingerprint(
    operation: str,
    payload: dict[str, object],
) -> str:
    canonical = json.dumps(
        {
            "operation": operation,
            "payload": payload,
        },
        sort_keys=True,
        separators=(",", ":"),
    )

    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class TicketStore:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path

        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path,
            timeout=5.0,
        )

        connection.row_factory = sqlite3.Row

        return connection

    def initialize(
        self,
        tickets: list[Ticket],
    ) -> None:

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("BEGIN IMMEDIATE")

                connection.execute("""
                    CREATE TABLE IF NOT EXISTS tickets (
                        ticket_id TEXT PRIMARY KEY,
                        asset_id TEXT NOT NULL,
                        site TEXT NOT NULL,
                        status TEXT NOT NULL,
                        payload TEXT NOT NULL
                    )
                """)

                connection.execute("""
                    CREATE TABLE IF NOT EXISTS metadata (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                """)

                connection.execute("""
                    CREATE TABLE IF NOT EXISTS idempotency (
                        idempotency_key TEXT PRIMARY KEY,
                        request_hash TEXT NOT NULL,
                        response TEXT NOT NULL
                    )
                """)

                initialized = connection.execute(
                    "SELECT value FROM metadata WHERE key = ?",
                    ("seed_initialized",),
                ).fetchone()

                if initialized is not None:
                    return

                connection.executemany(
                    """
                    INSERT INTO tickets (
                        ticket_id,
                        asset_id,
                        site,
                        status,
                        payload
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            ticket.ticket_id,
                            ticket.asset_id,
                            ticket.site,
                            ticket.status.value,
                            ticket.model_dump_json(),
                        )
                        for ticket in tickets
                    ],
                )

                connection.execute(
                    """
                    INSERT INTO metadata (key, value)
                    VALUES (?, ?)
                    """,
                    ("seed_initialized", "true"),
                )

    def get_ticket(
        self,
        ticket_id: str,
    ) -> Ticket | None:

        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT payload
                FROM tickets
                WHERE ticket_id = ?
                """,
                (ticket_id,),
            ).fetchone()

        if row is None:
            return None

        return Ticket.model_validate_json(row["payload"])

    def search_tickets(
        self,
        *,
        asset_id: str | None = None,
        site: str | None = None,
        status: TicketStatus | None = None,
        text: str | None = None,
        alarm_id: str | None = None,
        open_only: bool = False,
        historical_only: bool = False,
    ) -> list[Ticket]:

        tickets = self.list_tickets()

        if asset_id:
            tickets = [t for t in tickets if t.asset_id == asset_id]

        if site:
            tickets = [t for t in tickets if t.site.casefold() == site.casefold()]

        if status:
            tickets = [t for t in tickets if t.status == status]

        if alarm_id:
            tickets = [t for t in tickets if alarm_id in t.alarm_ids]

        if open_only:
            tickets = [
                t
                for t in tickets
                if t.status
                in (
                    TicketStatus.OPEN,
                    TicketStatus.IN_PROGRESS,
                )
            ]

        if historical_only:
            tickets = [
                t
                for t in tickets
                if t.status
                in (
                    TicketStatus.RESOLVED,
                    TicketStatus.CLOSED,
                )
            ]

        if text:
            term = text.strip().casefold()

            tickets = [
                t
                for t in tickets
                if term
                in " ".join(
                    [
                        t.short_description,
                        t.description,
                        t.resolution_notes or "",
                    ]
                ).casefold()
            ]

        return sorted(
            tickets,
            key=lambda t: (t.opened_at, t.ticket_id),
            reverse=True,
        )

    def list_tickets(self) -> list[Ticket]:

        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT payload
                FROM tickets
                ORDER BY ticket_id
                """
            ).fetchall()

        return [Ticket.model_validate_json(row["payload"]) for row in rows]

    def _write_once(
        self,
        *,
        idempotency_key: str,
        request_hash: str,
        operation: Callable[[sqlite3.Connection], Ticket],
    ) -> Ticket:

        if not idempotency_key.strip():
            raise ValueError("Idempotency key is required")

        with closing(self._connect()) as connection:
            with connection:
                connection.execute("BEGIN IMMEDIATE")

                existing = connection.execute(
                    """
                    SELECT request_hash, response
                    FROM idempotency
                    WHERE idempotency_key = ?
                    """,
                    (idempotency_key,),
                ).fetchone()

                if existing is not None:
                    if existing["request_hash"] != request_hash:
                        raise IdempotencyConflict("Key already used for a different request")

                    return Ticket.model_validate_json(existing["response"])

                ticket = operation(connection)

                connection.execute(
                    """
                    INSERT INTO idempotency (
                        idempotency_key,
                        request_hash,
                        response
                    )
                    VALUES (?, ?, ?)
                    """,
                    (
                        idempotency_key,
                        request_hash,
                        ticket.model_dump_json(),
                    ),
                )

                return ticket

    def create_ticket(
        self,
        draft: TicketDraft,
        *,
        idempotency_key: str,
    ) -> Ticket:

        fingerprint = request_fingerprint(
            "create_ticket",
            draft.model_dump(mode="json"),
        )

        def insert(
            connection: sqlite3.Connection,
        ) -> Ticket:

            ticket = Ticket(
                ticket_id=f"INC-{uuid4().hex[:16]}",
                short_description=draft.short_description,
                description=draft.description,
                priority=draft.priority,
                status=TicketStatus.OPEN,
                asset_id=draft.asset_id,
                site=draft.site,
                alarm_ids=draft.alarm_ids,
                opened_at=datetime.now(UTC),
            )

            connection.execute(
                """
                INSERT INTO tickets (
                    ticket_id,
                    asset_id,
                    site,
                    status,
                    payload
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    ticket.ticket_id,
                    ticket.asset_id,
                    ticket.site,
                    ticket.status.value,
                    ticket.model_dump_json(),
                ),
            )

            return ticket

        return self._write_once(
            idempotency_key=idempotency_key,
            request_hash=fingerprint,
            operation=insert,
        )

    def update_ticket(
        self,
        ticket_id: str,
        changes: TicketChanges,
        *,
        idempotency_key: str,
    ) -> Ticket:

        updates = changes.model_dump(
            mode="json",
            exclude_none=True,
        )

        if not updates:
            raise ValueError("No update fields provided")

        fingerprint = request_fingerprint(
            f"update_ticket:{ticket_id}",
            updates,
        )

        def update(
            connection: sqlite3.Connection,
        ) -> Ticket:

            row = connection.execute(
                """
                SELECT payload
                FROM tickets
                WHERE ticket_id = ?
                """,
                (ticket_id,),
            ).fetchone()

            if row is None:
                raise TicketNotFound(ticket_id)

            original = Ticket.model_validate_json(row["payload"])

            ticket = Ticket.model_validate(
                {
                    **original.model_dump(),
                    **updates,
                }
            )

            connection.execute(
                """
                UPDATE tickets
                SET asset_id = ?,
                    site = ?,
                    status = ?,
                    payload = ?
                WHERE ticket_id = ?
                """,
                (
                    ticket.asset_id,
                    ticket.site,
                    ticket.status.value,
                    ticket.model_dump_json(),
                    ticket_id,
                ),
            )

            return ticket

        return self._write_once(
            idempotency_key=idempotency_key,
            request_hash=fingerprint,
            operation=update,
        )
