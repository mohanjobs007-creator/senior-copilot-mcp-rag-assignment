import pytest
from alarm_api.main import create_app
from fastapi.testclient import TestClient

TEST_TOKEN = "demo-token"  # noqa: S105

HEADERS = {"Authorization": f"Bearer {TEST_TOKEN}"}


@pytest.fixture
def client():
    app = create_app(alarm_api_token=TEST_TOKEN)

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


def test_alarm_summary(client):
    response = client.post(
        "/alarms/summary",
        headers=HEADERS,
        json={
            "asset_ids": ["AST-BFP-101"],
            "time_range": {
                "start_time": "2026-05-01T00:00:00Z",
                "end_time": "2026-07-01T00:00:00Z",
            },
            "group_by": ["asset_id", "asset_name"],
            "kpis": ["alarm_count"],
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] > 0
    assert len(result["data"]) == 1

    row = result["data"][0]

    assert row["group"]["asset_id"] == "AST-BFP-101"
    assert row["group"]["asset_name"] == "Boiler Feed Pump 101"

    assert row["metrics"]["alarm_count"] == result["total"]


def test_alarm_trends(client):
    response = client.post(
        "/alarms/trends",
        headers=HEADERS,
        json={
            "asset_ids": ["AST-BFP-101"],
            "time_range": {
                "start_time": "2026-05-01T00:00:00Z",
                "end_time": "2026-07-01T00:00:00Z",
            },
            "bucket": "daily",
            "metrics": ["alarm_count", "avg_ack_delay"],
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["bucket"] == "daily"
    assert len(result["data"]) == 62
    assert result["total"] > 0

    assert sum(row["metrics"]["alarm_count"] for row in result["data"]) == result["total"]


def test_summary_invalid_time_range(client):
    response = client.post(
        "/alarms/summary",
        headers=HEADERS,
        json={
            "time_range": {
                "start_time": "2026-07-01T00:00:00Z",
                "end_time": "2026-05-01T00:00:00Z",
            },
            "group_by": ["alarm_name"],
            "kpis": ["alarm_count"],
        },
    )

    assert response.status_code == 422


def test_summary_unsupported_kpi(client):
    response = client.post(
        "/alarms/summary",
        headers=HEADERS,
        json={
            "time_range": {
                "start_time": "2026-05-01T00:00:00Z",
                "end_time": "2026-07-01T00:00:00Z",
            },
            "group_by": ["alarm_name"],
            "kpis": ["invalid_metric"],
        },
    )

    assert response.status_code == 422


def test_alarm_correlation(client):
    response = client.post(
        "/alarms/correlation",
        headers=HEADERS,
        json={
            "asset_ids": ["AST-BFP-101"],
            "time_range": {
                "start_time": "2026-05-01T00:00:00Z",
                "end_time": "2026-07-01T00:00:00Z",
            },
            "correlation_method": "cooccurrence",
            "lag_window_minutes": 15,
            "severity_threshold": "medium",
            "min_support": 1,
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] > 0

    for row in result["correlations"]:
        assert row["support"] >= 1

        assert "AST-BFP-101" in [
            row["asset_id_1"],
            row["asset_id_2"],
        ]


def test_alarm_flood_analysis(client):
    response = client.post(
        "/alarms/flood-analysis",
        headers=HEADERS,
        json={
            "unit": "Unit 2",
            "time_range": {
                "start_time": "2026-05-01T00:00:00Z",
                "end_time": "2026-07-01T00:00:00Z",
            },
            "threshold_count": 10,
            "rolling_window_minutes": 10,
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] > 0

    for window in result["flood_windows"]:
        assert window["alarm_count"] >= 10
        assert window["unit"] == "Unit 2"
        assert "start" in window
        assert "end" in window


def test_invalid_flood_threshold(client):
    response = client.post(
        "/alarms/flood-analysis",
        headers=HEADERS,
        json={
            "unit": "Unit 2",
            "time_range": {
                "start_time": "2026-05-01T00:00:00Z",
                "end_time": "2026-07-01T00:00:00Z",
            },
            "threshold_count": 0,
        },
    )

    assert response.status_code == 422


def test_invalid_correlation_method(client):
    response = client.post(
        "/alarms/correlation",
        headers=HEADERS,
        json={
            "asset_ids": ["AST-BFP-101"],
            "time_range": {
                "start_time": "2026-05-01T00:00:00Z",
                "end_time": "2026-07-01T00:00:00Z",
            },
            "correlation_method": "unsupported",
        },
    )

    assert response.status_code == 422


def test_rationalization_candidates(client):
    response = client.post(
        "/alarms/rationalization-candidates",
        headers=HEADERS,
        json={
            "asset_ids": ["AST-BFP-101"],
            "time_range": {
                "start_time": "2026-05-01T00:00:00Z",
                "end_time": "2026-07-01T00:00:00Z",
            },
            "recurrence_threshold": 5,
        },
    )

    assert response.status_code == 200
    assert response.json()["total"] > 0


def test_priority_score(client):
    alarms = client.get(
        "/alarms",
        params={"page_size": 1},
        headers=HEADERS,
    )

    alarm_id = alarms.json()["data"][0]["alarm_id"]

    response = client.post(
        "/alarms/priority-score",
        headers=HEADERS,
        json={"alarm_id": alarm_id},
    )

    assert response.status_code == 200

    result = response.json()

    assert 0 <= result["score"] <= 100
    assert result["alarm_id"] == alarm_id
    assert result["score"] == min(100, sum(result["factors"].values()))


def test_operator_recommendations(client):
    alarms = client.get(
        "/alarms",
        params={"page_size": 1},
        headers=HEADERS,
    )

    alarm_id = alarms.json()["data"][0]["alarm_id"]

    response = client.post(
        "/recommendations/operator-actions",
        headers=HEADERS,
        json={
            "alarm_id": alarm_id,
            "include_related": True,
            "include_asset_context": True,
            "include_historical_pattern": True,
        },
    )

    assert response.status_code == 200
    assert response.json()["recommended_actions"]
    assert response.json()["asset_context"] is not None


def test_priority_unknown_alarm(client):
    response = client.post(
        "/alarms/priority-score",
        headers=HEADERS,
        json={"alarm_id": "unknown-alarm"},
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "calculation_type",
    [
        "alarm_flood_index",
        "critical_alarm_density",
        "operator_response_efficiency",
        "nuisance_alarm_score",
    ],
)
def test_calculation_chaining(client, calculation_type):
    filters = {
        "unit": "Unit 3",
        "start_time": "2026-05-01T00:00:00Z",
        "end_time": "2026-07-01T00:00:00Z",
    }

    generated = client.post(
        "/calculation-code/generate",
        headers=HEADERS,
        json={
            "calculation_type": calculation_type,
            "filters": filters,
        },
    )

    assert generated.status_code == 200

    calculation_id = generated.json()["calculation_id"]

    executed = client.post(
        "/calculation-code/execute",
        headers=HEADERS,
        json={
            "calculation_id": calculation_id,
            "filters": filters,
        },
    )

    assert executed.status_code == 200

    result = executed.json()

    assert result["calculation_id"] == calculation_id
    assert result["calculation_type"] == calculation_type
    assert result["result"] >= 0


def test_unknown_calculation(client):
    response = client.post(
        "/calculation-code/execute",
        headers=HEADERS,
        json={
            "calculation_id": "unknown-calculation",
            "filters": {
                "unit": "Unit 3",
                "start_time": "2026-05-01T00:00:00Z",
                "end_time": "2026-07-01T00:00:00Z",
            },
        },
    )

    assert response.status_code == 404


def test_kpi_definitions(client):
    response = client.get(
        "/analytics/kpi-definitions",
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert len(response.json()["definitions"]) == 4
