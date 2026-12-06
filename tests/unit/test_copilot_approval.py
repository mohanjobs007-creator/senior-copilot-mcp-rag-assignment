from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from copilot import approval
from copilot.approval import TicketPreview, submit_ticket
from copilot.mcp_client import McpClient, ToolResult
from mcp.types import Tool


@pytest.fixture
def mcp_client():

    session = AsyncMock()
    client = McpClient(session)

    client.tools = {
        "search_assets": Tool(
            name="search_assets",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                },
                "required": ["query"],
            },
        ),
        "create_ticket": Tool(
            name="create_ticket",
            inputSchema={
                "type": "object",
                "properties": {
                    "draft": {"type": "object"},
                    "confirmed": {"type": "boolean"},
                    "idempotency_key": {"type": "string"},
                },
                "required": [
                    "draft",
                    "confirmed",
                    "idempotency_key",
                ],
            },
        ),
    }

    return client


@pytest.fixture
def preview():

    return TicketPreview(
        payload_json=(
            '{"short_description": "Test incident",'
            '"description": "Synthetic test incident",'
            '"asset_id": "AST-CMP-301",'
            '"site": "EastRefinery",'
            '"priority": "P2",'
            '"alarm_ids": ["AL-000957"]}'
        ),
        idempotency_key="test-approval-001",
        priority_scores={"AL-000957": 90},
        existing_ticket_ids=(),
        trace=[],
    )


@pytest.fixture
def approval_client(monkeypatch):

    client = AsyncMock()
    client.trace = []

    @asynccontextmanager
    async def mock_open_client():
        yield client

    monkeypatch.setattr(
        approval,
        "open_mcp_client",
        mock_open_client,
    )

    return client


# ----------------------------------
# MCP CLIENT TESTS
# ----------------------------------


def test_only_read_tools_available(mcp_client):

    names = {tool.name for tool in mcp_client.available_tools()}

    assert "search_assets" in names
    assert "create_ticket" not in names


@pytest.mark.asyncio
async def test_invalid_tool_arguments(mcp_client):

    result = await mcp_client.call_tool(
        "search_assets",
        {},
    )

    assert result.ok is False

    assert mcp_client.trace[-1]["status"] == "invalid_arguments"

    mcp_client.session.call_tool.assert_not_awaited()


@pytest.mark.asyncio
async def test_direct_write_is_blocked(mcp_client):

    result = await mcp_client.call_tool(
        "create_ticket",
        {},
    )

    assert result.ok is False
    assert mcp_client.trace[-1]["status"] == "blocked"

    mcp_client.session.call_tool.assert_not_awaited()


@pytest.mark.asyncio
async def test_unapproved_write_is_blocked(mcp_client):

    result = await mcp_client.create_approved_ticket(
        draft={},
        confirmed=False,
        idempotency_key="test-key",
    )

    assert result.ok is False
    assert mcp_client.trace[-1]["status"] == "blocked"

    mcp_client.session.call_tool.assert_not_awaited()


@pytest.mark.asyncio
async def test_approved_write_allowed(mcp_client):

    mcp_client.session.call_tool.return_value = SimpleNamespace(
        isError=False,
        structuredContent={"ticket_id": "INC-TEST-001"},
    )

    result = await mcp_client.create_approved_ticket(
        draft={"short_description": "Test incident"},
        confirmed=True,
        idempotency_key="test-key",
    )

    assert result.ok is True

    assert result.data["ticket_id"] == "INC-TEST-001"

    mcp_client.session.call_tool.assert_awaited_once_with(
        "create_ticket",
        arguments={
            "draft": {"short_description": "Test incident"},
            "confirmed": True,
            "idempotency_key": "test-key",
        },
    )


# ----------------------------------
# HUMAN APPROVAL TESTS
# ----------------------------------


@pytest.mark.asyncio
async def test_rejected_ticket(
    preview,
    approval_client,
):

    result = await submit_ticket(
        preview,
        confirmed=False,
    )

    assert result.status == "cancelled"
    assert result.ticket_id is None

    approval_client.call_tool.assert_not_awaited()

    approval_client.create_approved_ticket.assert_not_awaited()


@pytest.mark.asyncio
async def test_existing_ticket_blocks_creation(
    preview,
    approval_client,
):

    approval_client.call_tool.return_value = ToolResult(
        ok=True,
        data={
            "data": [{"ticket_id": "INC-EXISTING"}],
            "total": 1,
        },
    )

    result = await submit_ticket(
        preview,
        confirmed=True,
    )

    assert result.status == "existing"
    assert result.ticket_id == "INC-EXISTING"

    approval_client.create_approved_ticket.assert_not_awaited()


@pytest.mark.asyncio
async def test_failed_precheck_blocks_creation(
    preview,
    approval_client,
):

    approval_client.call_tool.return_value = ToolResult(
        ok=False,
        error="Ticket API unavailable",
    )

    result = await submit_ticket(
        preview,
        confirmed=True,
    )

    assert result.status == "failed"

    approval_client.create_approved_ticket.assert_not_awaited()


@pytest.mark.asyncio
async def test_successful_ticket_creation(
    preview,
    approval_client,
):

    approval_client.call_tool.return_value = ToolResult(
        ok=True,
        data={
            "data": [],
            "total": 0,
        },
    )

    approval_client.create_approved_ticket.return_value = ToolResult(
        ok=True,
        data={"ticket_id": "INC-NEW-001"},
    )

    result = await submit_ticket(
        preview,
        confirmed=True,
    )

    assert result.status == "created"
    assert result.ticket_id == "INC-NEW-001"

    approval_client.create_approved_ticket.assert_awaited_once_with(
        draft=preview.payload,
        confirmed=True,
        idempotency_key=preview.idempotency_key,
    )


@pytest.mark.asyncio
async def test_ticket_creation_failure(
    preview,
    approval_client,
):

    approval_client.call_tool.return_value = ToolResult(
        ok=True,
        data={
            "data": [],
            "total": 0,
        },
    )

    approval_client.create_approved_ticket.return_value = ToolResult(
        ok=False,
        error="Ticket creation failed",
    )

    result = await submit_ticket(
        preview,
        confirmed=True,
    )

    assert result.status == "failed"
    assert result.ticket_id is None
