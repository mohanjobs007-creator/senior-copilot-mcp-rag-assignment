import httpx
import pytest
from alarm_api.main import create_app
from alarm_mcp import tools_analytics
from alarm_mcp.server import create_server
from mcp.server.fastmcp.exceptions import ToolError

from connectors.alarm_client import open_alarm_client

TEST_TOKEN = "demo-token"  # noqa: S105


@pytest.fixture
def mock_alarm_api(monkeypatch):
    app = create_app(TEST_TOKEN)

    def client_factory():
        return open_alarm_client(
            base_url="http://alarm-api.test",
            token=TEST_TOKEN,
            transport=httpx.ASGITransport(app=app),
            retry_delay=0,
        )

    monkeypatch.setattr(
        tools_analytics,
        "open_alarm_client",
        client_factory,
    )


@pytest.fixture
def time_range():
    return tools_analytics.TimeRange.model_validate(
        {
            "start_time": "2026-05-01T00:00:00Z",
            "end_time": "2026-07-01T00:00:00Z",
        }
    )


async def test_analytics_tools_registered():
    server = create_server()

    tools = await server.list_tools()
    names = {tool.name for tool in tools}

    expected = {
        "get_alarm_summary",
        "get_alarm_trends",
        "get_alarm_correlation",
        "get_alarm_flood_analysis",
        "get_alarm_priority_score",
        "get_operator_recommendations",
    }

    assert expected.issubset(names)


async def test_alarm_summary(mock_alarm_api, time_range):
    result = await tools_analytics.get_alarm_summary(
        time_range=time_range,
        asset_ids=["AST-BFP-101"],
        group_by=["alarm_name"],
        kpis=["alarm_count"],
    )

    assert result.total > 0
    assert result.data


async def test_alarm_trends(mock_alarm_api, time_range):
    result = await tools_analytics.get_alarm_trends(
        time_range=time_range,
        asset_ids=["AST-BFP-101"],
        metrics=["alarm_count"],
    )

    assert result.bucket == "daily"
    assert result.data
    assert any(row.metrics["alarm_count"] > 0 for row in result.data)


async def test_alarm_correlation(mock_alarm_api, time_range):
    result = await tools_analytics.get_alarm_correlation(
        time_range=time_range,
        asset_ids=["AST-BFP-101"],
        lag_window_minutes=15,
        min_support=1,
    )

    assert result.total > 0
    assert result.correlations

    for correlation in result.correlations:
        assert correlation.support >= 1
        assert correlation.avg_lag_minutes >= 0


async def test_alarm_flood_analysis(mock_alarm_api, time_range):
    result = await tools_analytics.get_alarm_flood_analysis(
        unit="Unit 2",
        time_range=time_range,
        threshold_count=10,
        rolling_window_minutes=10,
    )

    assert result.total == 1
    assert result.flood_windows[0].alarm_count == 24
    assert result.flood_windows[0].unit == "Unit 2"


async def test_flood_analysis_empty_result(
    mock_alarm_api,
    time_range,
):
    result = await tools_analytics.get_alarm_flood_analysis(
        unit="Unknown Unit",
        time_range=time_range,
    )

    assert result.total == 0
    assert result.flood_windows == []


async def test_priority_score(mock_alarm_api):
    result = await tools_analytics.get_alarm_priority_score(
        alarm_id="AL-000958",
    )

    assert result.alarm_id == "AL-000958"
    assert result.score == 80
    assert result.factors["severity"] == 50
    assert 0 <= result.score <= 100


async def test_priority_score_unknown_alarm(mock_alarm_api):
    with pytest.raises(ToolError, match="not_found"):
        await tools_analytics.get_alarm_priority_score(
            alarm_id="UNKNOWN-ALARM",
        )


async def test_operator_recommendations(mock_alarm_api):
    result = await tools_analytics.get_operator_recommendations(
        alarm_id="AL-000958",
    )

    assert result.alarm_id == "AL-000958"
    assert result.recommended_actions
    assert result.asset_context is not None
    assert result.asset_context.asset_id == "AST-BFP-101"
    assert result.historical_count == 21


async def test_recommendations_without_context(mock_alarm_api):
    result = await tools_analytics.get_operator_recommendations(
        alarm_id="AL-000958",
        include_related=False,
        include_asset_context=False,
        include_historical_pattern=False,
    )

    assert result.recommended_actions
    assert result.related_alarm_ids == []
    assert result.asset_context is None
    assert result.historical_count is None


async def test_invalid_time_range(mock_alarm_api):
    invalid_range = tools_analytics.TimeRange.model_validate(
        {
            "start_time": "2026-07-01T00:00:00Z",
            "end_time": "2026-05-01T00:00:00Z",
        }
    )

    with pytest.raises(ToolError, match="start_time"):
        await tools_analytics.get_alarm_flood_analysis(
            unit="Unit 2",
            time_range=invalid_range,
        )
