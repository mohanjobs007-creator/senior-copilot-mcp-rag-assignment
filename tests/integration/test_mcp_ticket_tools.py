import httpx
import pytest
from alarm_api.main import create_app
from alarm_mcp import tools_tickets
from alarm_mcp.server import create_server
from mcp.server.fastmcp.exceptions import ToolError

from connectors.alarm_client import open_alarm_client

TEST_TOKEN = "demo-token"  # noqa: S105


@pytest.fixture
def mock_ticket_api(monkeypatch, tmp_path):
    app = create_app(
        TEST_TOKEN,
        ticket_db_path=tmp_path / "tickets.db",
    )

    def client_factory():
        return open_alarm_client(
            base_url="http://alarm-api.test",
            token=TEST_TOKEN,
            transport=httpx.ASGITransport(app=app),
            retry_delay=0,
        )

    monkeypatch.setattr(
        tools_tickets,
        "open_alarm_client",
        client_factory,
    )


async def test_ticket_tools_registered():
    server = create_server()

    tools = await server.list_tools()
    names = {tool.name for tool in tools}

    expected = {
        "search_historical_tickets",
        "search_open_tickets",
        "get_ticket_details",
    }

    assert expected.issubset(names)


async def test_historical_ticket_search(mock_ticket_api):
    result = await tools_tickets.search_historical_tickets(
        asset_id="AST-BFP-101",
    )

    assert result.total == 6

    assert all(ticket.status in {"resolved", "closed"} for ticket in result.data)


async def test_historical_ticket_pagination(mock_ticket_api):
    first_page = await tools_tickets.search_historical_tickets(
        asset_id="AST-BFP-101",
        page=1,
        page_size=3,
    )

    second_page = await tools_tickets.search_historical_tickets(
        asset_id="AST-BFP-101",
        page=2,
        page_size=3,
    )

    assert first_page.total == 6
    assert first_page.total_pages == 2
    assert len(first_page.data) == 3
    assert len(second_page.data) == 3

    first_ids = {ticket.ticket_id for ticket in first_page.data}

    second_ids = {ticket.ticket_id for ticket in second_page.data}

    assert first_ids.isdisjoint(second_ids)


async def test_historical_ticket_text_search(mock_ticket_api):
    result = await tools_tickets.search_historical_tickets(
        asset_id="AST-BFP-101",
        text="Suction Pressure Low",
    )

    assert result.total > 0

    assert all("suction pressure low" in ticket.short_description.lower() for ticket in result.data)


async def test_open_ticket_search(mock_ticket_api):
    result = await tools_tickets.search_open_tickets(
        asset_id="AST-BFP-101",
    )

    assert result.total > 0

    assert all(ticket.status in {"open", "in_progress"} for ticket in result.data)


async def test_open_ticket_alarm_filter(mock_ticket_api):
    result = await tools_tickets.search_open_tickets(
        asset_id="AST-BFP-101",
    )

    assert result.data

    alarm_id = result.data[0].alarm_ids[0]

    filtered = await tools_tickets.search_open_tickets(
        asset_id="AST-BFP-101",
        alarm_id=alarm_id,
    )

    assert filtered.total > 0

    assert all(alarm_id in ticket.alarm_ids for ticket in filtered.data)


async def test_open_ticket_empty_result(mock_ticket_api):
    result = await tools_tickets.search_open_tickets(
        asset_id="UNKNOWN-ASSET",
    )

    assert result.total == 0
    assert result.data == []


async def test_get_ticket_details(mock_ticket_api):
    result = await tools_tickets.get_ticket_details(
        ticket_id="INC-10006",
    )

    assert result.ticket_id == "INC-10006"
    assert result.asset_id == "AST-BFP-101"
    assert result.status == "resolved"
    assert result.resolution_notes is not None


async def test_unknown_ticket(mock_ticket_api):
    with pytest.raises(ToolError, match="not_found"):
        await tools_tickets.get_ticket_details(
            ticket_id="UNKNOWN-TICKET",
        )


async def test_ticket_tool_chaining(mock_ticket_api):
    history = await tools_tickets.search_historical_tickets(
        asset_id="AST-BFP-101",
        page_size=3,
    )

    assert history.data

    ticket_id = history.data[0].ticket_id

    details = await tools_tickets.get_ticket_details(
        ticket_id=ticket_id,
    )

    assert details.ticket_id == ticket_id
    assert details.asset_id == "AST-BFP-101"
