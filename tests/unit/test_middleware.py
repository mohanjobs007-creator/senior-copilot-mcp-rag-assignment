import logging

import pytest
from fastapi.testclient import TestClient

from alarm_api.main import create_app

HEADERS = {
    "Authorization": "Bearer demo-token",
    "trace_id": "trace-test-001",
    "x-client-id": "test-client",
    "x-metadata-tag": "unit-test",
}


@pytest.fixture
def client():
    app = create_app(alarm_api_token="demo-token")

    with TestClient(app) as test_client:
        yield test_client


def test_trace_metadata(client, caplog):

    with caplog.at_level(
        logging.INFO,
        logger="uvicorn.error",
    ):
        response = client.get(
            "/assets/search",
            params={"query": "pump"},
            headers=HEADERS,
        )

    assert response.status_code == 200

    assert response.headers["trace_id"] == "trace-test-001"
    assert response.headers["x-client-id"] == "test-client"
    assert response.headers["x-metadata-tag"] == "unit-test"

    assert "trace-test-001" in caplog.text
    assert "demo-token" not in caplog.text


def test_generated_trace_id(client):

    first = client.get("/health")
    second = client.get("/health")

    assert first.headers["trace_id"]
    assert second.headers["trace_id"]

    assert first.headers["trace_id"] != second.headers["trace_id"]


def test_trace_on_authentication_failure(client):

    response = client.get(
        "/assets/search",
        params={"query": "pump"},
        headers={"trace_id": "trace-auth-error"},
    )

    assert response.status_code == 401

    assert response.headers["trace_id"] == "trace-auth-error"


def test_trace_on_validation_failure(client):

    response = client.get(
        "/alarms",
        params={"page": 0},
        headers=HEADERS,
    )

    assert response.status_code == 422

    assert response.headers["trace_id"] == "trace-test-001"
