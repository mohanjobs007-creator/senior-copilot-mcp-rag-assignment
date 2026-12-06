import httpx
import pytest
from alarm_api.main import create_app
from alarm_mcp import tools_alarms
from alarm_mcp.server import create_server
from mcp.server.fastmcp.exceptions import ToolError

from connectors.alarm_client import open_alarm_client

TEST_TOKEN = "demo-token"  # noqa: S105


@pytest.fixture
def alarm_backend(monkeypatch):
    app = create_app(alarm_api_token=TEST_TOKEN)

    def test_client():
        return open_alarm_client(
            base_url="http://alarm-api.test",
            token=TEST_TOKEN,
            transport=httpx.ASGITransport(app=app),
            retry_delay=0,
        )

    monkeypatch.setattr(
        tools_alarms,
        "open_alarm_client",
        test_client,
    )


@pytest.mark.asyncio
async def test_alarm_tool_registration():
    server = create_server()

    names = {tool.name for tool in await server.list_tools()}

    assert {
        "search_assets",
        "get_asset_metadata",
        "get_alarms",
        "get_alarm_details",
    }.issubset(names)


@pytest.mark.asyncio
async def test_search_assets(alarm_backend):
    result = await tools_alarms.search_assets(
        query="Boiler Feed Pump 101",
    )

    assert result.total >= 1

    assert any(asset.asset_id == "AST-BFP-101" for asset in result.results)


@pytest.mark.asyncio
async def test_asset_metadata(alarm_backend):
    result = await tools_alarms.get_asset_metadata(
        asset_id="AST-BFP-101",
    )

    assert result.asset_id == "AST-BFP-101"
    assert result.site == "EastRefinery"


@pytest.mark.asyncio
async def test_active_alarms(alarm_backend):
    result = await tools_alarms.get_alarms(
        asset_id="AST-BFP-101",
        status="active",
        page_size=5,
    )

    assert result.data
    assert len(result.data) <= 5

    for alarm in result.data:
        assert alarm.asset_id == "AST-BFP-101"
        assert alarm.state == "active"


@pytest.mark.asyncio
async def test_alarm_details(alarm_backend):
    alarms = await tools_alarms.get_alarms(
        asset_id="AST-BFP-101",
        status="active",
    )

    assert alarms.data

    alarm_id = alarms.data[0].alarm_id

    result = await tools_alarms.get_alarm_details(
        alarm_id=alarm_id,
    )

    assert result.alarm_id == alarm_id
    assert result.asset_id == "AST-BFP-101"


@pytest.mark.asyncio
async def test_asset_not_found(alarm_backend):
    with pytest.raises(ToolError, match="not_found"):
        await tools_alarms.get_asset_metadata(
            asset_id="NON-EXISTING-ASSET",
        )


@pytest.mark.asyncio
async def test_empty_search_query(alarm_backend):
    with pytest.raises(ToolError, match="cannot be empty"):
        await tools_alarms.search_assets(query="   ")
