from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from alarm_api.main import create_app

from alarm_api.ticket_store import request_fingerprint
from alarm_api.ticket_write_models import TicketDraft

HEADERS = {
    "Authorization": "Bearer demo-token",
}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    app = create_app(
        alarm_api_token="demo-token",
        ticket_db_path=tmp_path / "tickets.db",
    )

    with TestClient(app) as test_client:
        yield test_client


def test_list_tickets(client: TestClient) -> None:
    response = client.get(
        "/tickets",
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 20


def test_get_ticket(client: TestClient) -> None:
    response = client.get(
        "/tickets/INC-10001",
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["ticket_id"] == "INC-10001"


def test_unknown_ticket(client: TestClient) -> None:
    response = client.get(
        "/tickets/unknown-ticket",
        headers=HEADERS,
    )

    assert response.status_code == 404


def test_ticket_search(client: TestClient) -> None:
    response = client.get(
        "/tickets",
        params={
            "asset_id": "AST-CMP-301",
            "text": "High Vibration",
            "historical_only": True,
        },
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["total"] == 4


def test_ticket_pagination(client: TestClient) -> None:
    response = client.get(
        "/tickets",
        params={"page": 1, "page_size": 5},
        headers=HEADERS,
    )

    assert response.status_code == 200

    result = response.json()

    assert len(result["data"]) == 5
    assert result["total"] == 20
    assert result["total_pages"] == 4


def test_ticket_authentication(client: TestClient) -> None:
    response = client.get("/tickets")

    assert response.status_code == 401


@pytest.fixture
def approved_draft(client: TestClient) -> dict:

    response = client.get(
        "/alarms",
        params={
            "asset_id": "AST-CMP-301",
            "status": "active",
            "page_size": 1,
        },
        headers=HEADERS,
    )

    assert response.status_code == 200

    alarm = response.json()["data"][0]

    draft = TicketDraft(
        short_description="Compressor high vibration",
        description="Investigate compressor alarm",
        priority="P1",
        asset_id=alarm["asset_id"],
        site=alarm["site"],
        alarm_ids=[alarm["alarm_id"]],
    ).model_dump(mode="json")

    return {
        "confirmed": True,
        "draft_hash": request_fingerprint(
            "create_ticket",
            draft,
        ),
        "draft": draft,
    }


def test_create_ticket_api(client, approved_draft):
    response = client.post(
        "/tickets",
        headers={
            **HEADERS,
            "Idempotency-Key": "create-api-1",
        },
        json=approved_draft,
    )

    assert response.status_code == 201
    assert response.json()["status"] == "open"

    tickets = client.get(
        "/tickets",
        headers=HEADERS,
    )

    assert tickets.json()["total"] == 21


def test_create_without_approval(client, approved_draft):

    approved_draft["confirmed"] = False

    response = client.post(
        "/tickets",
        headers={
            **HEADERS,
            "Idempotency-Key": "create-api-2",
        },
        json=approved_draft,
    )

    assert response.status_code == 403

    tickets = client.get(
        "/tickets",
        headers=HEADERS,
    )

    assert tickets.json()["total"] == 20


def test_create_without_approval(client, approved_draft):

    approved_draft["confirmed"] = False

    response = client.post(
        "/tickets",
        headers={
            **HEADERS,
            "Idempotency-Key": "create-api-2",
        },
        json=approved_draft,
    )

    assert response.status_code == 403

    tickets = client.get(
        "/tickets",
        headers=HEADERS,
    )

    assert tickets.json()["total"] == 20


def test_modified_approved_draft(client, approved_draft):

    approved_draft["draft"]["priority"] = "P2"

    response = client.post(
        "/tickets",
        headers={
            **HEADERS,
            "Idempotency-Key": "create-api-3",
        },
        json=approved_draft,
    )

    assert response.status_code == 409

    tickets = client.get(
        "/tickets",
        headers=HEADERS,
    )

    assert tickets.json()["total"] == 20


def test_create_api_idempotency(client, approved_draft):

    headers = {
        **HEADERS,
        "Idempotency-Key": "create-api-4",
    }

    first = client.post(
        "/tickets",
        headers=headers,
        json=approved_draft,
    )

    second = client.post(
        "/tickets",
        headers=headers,
        json=approved_draft,
    )

    assert first.status_code == 201
    assert second.status_code == 201

    assert first.json() == second.json()

    tickets = client.get(
        "/tickets",
        headers=HEADERS,
    )

    assert tickets.json()["total"] == 21


def test_create_api_key_conflict(client, approved_draft):

    headers = {
        **HEADERS,
        "Idempotency-Key": "create-api-5",
    }

    first = client.post(
        "/tickets",
        headers=headers,
        json=approved_draft,
    )

    assert first.status_code == 201

    approved_draft["draft"]["priority"] = "P2"

    approved_draft["draft_hash"] = request_fingerprint(
        "create_ticket",
        approved_draft["draft"],
    )

    second = client.post(
        "/tickets",
        headers=headers,
        json=approved_draft,
    )

    assert second.status_code == 409

    tickets = client.get("/tickets", headers=HEADERS)

    assert tickets.json()["total"] == 21


def test_update_ticket_api(client):

    ticket_id = "INC-10007"

    changes = {
        "priority": "P1",
        "description": "Added investigation findings",
    }

    response = client.patch(
        f"/tickets/{ticket_id}",
        headers={
            **HEADERS,
            "Idempotency-Key": "update-api-1",
        },
        json={
            "confirmed": True,
            "draft_hash": request_fingerprint(
                f"update_ticket:{ticket_id}",
                changes,
            ),
            "changes": changes,
        },
    )

    assert response.status_code == 200
    assert response.json()["priority"] == "P1"

    assert response.json()["description"] == ("Added investigation findings")

    tickets = client.get(
        "/tickets",
        headers=HEADERS,
    )

    assert tickets.json()["total"] == 20


def test_update_without_approval(client):

    response = client.patch(
        "/tickets/INC-10007",
        headers={
            **HEADERS,
            "Idempotency-Key": "update-api-2",
        },
        json={
            "confirmed": False,
            "draft_hash": "",
            "changes": {
                "priority": "P1",
            },
        },
    )

    assert response.status_code == 403


def test_missing_idempotency_key(client, approved_draft):

    response = client.post(
        "/tickets",
        headers=HEADERS,
        json=approved_draft,
    )

    assert response.status_code == 422


def test_invalid_alarm_reference(client, approved_draft):

    approved_draft["draft"]["alarm_ids"] = ["hallucinated-alarm-id"]

    approved_draft["draft_hash"] = request_fingerprint(
        "create_ticket",
        approved_draft["draft"],
    )

    response = client.post(
        "/tickets",
        headers={
            **HEADERS,
            "Idempotency-Key": "invalid-alarm-1",
        },
        json=approved_draft,
    )

    assert response.status_code == 422

    tickets = client.get("/tickets", headers=HEADERS)

    assert tickets.json()["total"] == 20


def test_ticket_persistence_after_restart(
    client,
    approved_draft,
    tmp_path,
):
    headers = {
        **HEADERS,
        "Idempotency-Key": "restart-create-1",
    }

    created = client.post(
        "/tickets",
        headers=headers,
        json=approved_draft,
    )

    assert created.status_code == 201

    ticket_id = created.json()["ticket_id"]

    restarted_app = create_app(
        alarm_api_token="demo-token",
        ticket_db_path=tmp_path / "tickets.db",
    )

    with TestClient(restarted_app) as restarted_client:
        response = restarted_client.get(
            f"/tickets/{ticket_id}",
            headers=HEADERS,
        )

        assert response.status_code == 200
        assert response.json() == created.json()

        replay = restarted_client.post(
            "/tickets",
            headers=headers,
            json=approved_draft,
        )

        assert replay.status_code == 201
        assert replay.json() == created.json()

        tickets = restarted_client.get(
            "/tickets",
            headers=HEADERS,
        )

        assert tickets.json()["total"] == 21


def test_unauthorized_ticket_creation(
    client,
    approved_draft,
):
    response = client.post(
        "/tickets",
        headers={
            "Idempotency-Key": "unauthorized-create",
        },
        json=approved_draft,
    )

    assert response.status_code == 401

    tickets = client.get(
        "/tickets",
        headers=HEADERS,
    )

    assert tickets.json()["total"] == 20


def test_approval_bound_to_ticket_id(client):

    changes = {"priority": "P1"}

    approved_hash = request_fingerprint(
        "update_ticket:INC-10001",
        changes,
    )

    response = client.patch(
        "/tickets/INC-10002",
        headers={
            **HEADERS,
            "Idempotency-Key": "wrong-ticket-update",
        },
        json={
            "confirmed": True,
            "draft_hash": approved_hash,
            "changes": changes,
        },
    )

    assert response.status_code == 409


def test_rejected_update_preserves_ticket(client):

    ticket_id = "INC-10001"

    before = client.get(
        f"/tickets/{ticket_id}",
        headers=HEADERS,
    )

    assert before.status_code == 200

    response = client.patch(
        f"/tickets/{ticket_id}",
        headers={
            **HEADERS,
            "Idempotency-Key": "rejected-update",
        },
        json={
            "confirmed": False,
            "draft_hash": "",
            "changes": {
                "description": "Unauthorized modification",
            },
        },
    )

    assert response.status_code == 403

    after = client.get(
        f"/tickets/{ticket_id}",
        headers=HEADERS,
    )

    assert after.json() == before.json()


def test_rejected_update_preserves_ticket(client):

    ticket_id = "INC-10001"

    before = client.get(
        f"/tickets/{ticket_id}",
        headers=HEADERS,
    )

    assert before.status_code == 200

    response = client.patch(
        f"/tickets/{ticket_id}",
        headers={
            **HEADERS,
            "Idempotency-Key": "rejected-update",
        },
        json={
            "confirmed": False,
            "draft_hash": "",
            "changes": {
                "description": "Unauthorized modification",
            },
        },
    )

    assert response.status_code == 403

    after = client.get(
        f"/tickets/{ticket_id}",
        headers=HEADERS,
    )

    assert after.json() == before.json()
