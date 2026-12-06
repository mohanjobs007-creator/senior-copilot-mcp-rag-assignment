import pytest
from fastapi.testclient import TestClient

from alarm_api.main import create_app

HEADERS = {"Authorization": "Bearer demo-token"}


@pytest.fixture
def client():
    app = create_app(alarm_api_token="demo-token")

    with TestClient(app) as test_client:
        yield test_client


def test_health_without_authentication(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_missing_token(client):
    response = client.get(
        "/assets/search",
        params={"query": "pump"},
    )

    assert response.status_code == 401


def test_invalid_token(client):
    response = client.get(
        "/assets/search",
        params={"query": "pump"},
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401


def test_asset_search_exact_match(client):
    response = client.get(
        "/assets/search",
        params={
            "query": "Boiler Feed Pump 101",
            "limit": 10,
        },
        headers=HEADERS,
    )

    assert response.status_code == 200

    results = response.json()["results"]

    assert len(results) > 0
    assert results[0]["asset_id"] == "AST-BFP-101"


def test_asset_search_by_alias(client):
    response = client.get(
        "/assets/search",
        params={"query": "BFP-101"},
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["results"][0]["asset_id"] == "AST-BFP-101"


def test_asset_search_case_insensitive(client):
    response = client.get(
        "/assets/search",
        params={"query": "boiler feed pump 101"},
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["results"][0]["asset_id"] == "AST-BFP-101"


def test_asset_search_limit(client):
    response = client.get(
        "/assets/search",
        params={"query": "pump", "limit": 1},
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert len(response.json()["results"]) == 1


def test_asset_search_by_unit(client):
    response = client.get(
        "/assets/search",
        params={
            "query": "motor",
            "unit": "Unit 5",
            "limit": 5,
        },
        headers=HEADERS,
    )

    assert response.status_code == 200

    results = response.json()["results"]

    assert len(results) >= 2
    assert all(asset["unit"] == "Unit 5" for asset in results)


def test_asset_search_no_results(client):
    response = client.get(
        "/assets/search",
        params={"query": "unknown-equipment"},
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["results"] == []


def test_invalid_search_limit(client):
    response = client.get(
        "/assets/search",
        params={"query": "pump", "limit": 0},
        headers=HEADERS,
    )

    assert response.status_code == 422


def test_asset_metadata(client):
    response = client.get(
        "/assets/AST-BFP-101/metadata",
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert response.json()["asset_id"] == "AST-BFP-101"
    assert response.json()["name"] == "Boiler Feed Pump 101"


def test_unknown_asset_metadata(client):
    response = client.get(
        "/assets/unknown-asset/metadata",
        headers=HEADERS,
    )

    assert response.status_code == 404


def test_get_alarms_by_asset(client):
    response = client.get(
        "/alarms",
        params={"asset_id": "AST-BFP-101"},
        headers=HEADERS,
    )

    assert response.status_code == 200

    rows = response.json()["data"]

    assert rows
    assert all(row["asset_id"] == "AST-BFP-101" for row in rows)


def test_alarm_pagination(client):
    first = client.get(
        "/alarms",
        params={"page": 1, "page_size": 5},
        headers=HEADERS,
    )

    second = client.get(
        "/alarms",
        params={"page": 2, "page_size": 5},
        headers=HEADERS,
    )

    assert first.status_code == 200
    assert second.status_code == 200

    first_ids = {row["alarm_id"] for row in first.json()["data"]}

    second_ids = {row["alarm_id"] for row in second.json()["data"]}

    assert len(first_ids) == 5
    assert len(second_ids) == 5
    assert first_ids.isdisjoint(second_ids)


def test_alarm_sorting(client):
    response = client.get(
        "/alarms",
        params={
            "sort_by": "start_time",
            "sort_order": "desc",
        },
        headers=HEADERS,
    )

    assert response.status_code == 200

    timestamps = [row["start_time"] for row in response.json()["data"]]

    assert timestamps == sorted(timestamps, reverse=True)


def test_active_alarms_by_site(client):
    response = client.get(
        "/alarms",
        params={
            "site": "EastRefinery",
            "status": "active",
        },
        headers=HEADERS,
    )

    assert response.status_code == 200

    rows = response.json()["data"]

    assert rows
    assert all(row["site"] == "EastRefinery" and row["state"] == "active" for row in rows)


def test_alarms_by_time_range(client):
    response = client.get(
        "/alarms",
        params={
            "unit": "Unit 2",
            "start_time": "2026-05-01T00:00:00Z",
            "end_time": "2026-07-01T00:00:00Z",
            "page_size": 200,
        },
        headers=HEADERS,
    )

    assert response.status_code == 200

    rows = response.json()["data"]

    assert rows

    for row in rows:
        assert row["unit"] == "Unit 2"
        assert "2026-05-01T00:00:00Z" <= row["start_time"] <= "2026-07-01T00:00:00Z"


def test_get_alarm_by_id(client):
    response = client.get(
        "/alarms",
        params={"page_size": 1},
        headers=HEADERS,
    )

    assert response.status_code == 200

    alarm_id = response.json()["data"][0]["alarm_id"]

    detail = client.get(
        f"/alarms/{alarm_id}",
        headers=HEADERS,
    )

    assert detail.status_code == 200
    assert detail.json()["alarm_id"] == alarm_id


def test_unknown_alarm(client):
    response = client.get(
        "/alarms/unknown-alarm",
        headers=HEADERS,
    )

    assert response.status_code == 404


def test_invalid_page_number(client):
    response = client.get(
        "/alarms",
        params={"page": 0},
        headers=HEADERS,
    )

    assert response.status_code == 422


def test_invalid_alarm_time_range(client):
    response = client.get(
        "/alarms",
        params={
            "start_time": "2026-07-01T00:00:00Z",
            "end_time": "2026-05-01T00:00:00Z",
        },
        headers=HEADERS,
    )

    assert response.status_code == 422
