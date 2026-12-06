from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock

import pytest
from copilot import orchestrator
from copilot.mcp_client import McpConnectionError, ToolResult
from copilot.orchestrator import run_investigation
from copilot.planner import PlannerDecision

from rag.retrieval.retriever import RetrievedChunk


@pytest.fixture
def dependencies(monkeypatch):

    llm = AsyncMock()

    client = AsyncMock()
    client.trace_id = "test-trace-001"
    client.trace = []

    planner = AsyncMock()
    retriever = Mock()

    @asynccontextmanager
    async def mock_open_client():
        yield client

    monkeypatch.setattr(
        orchestrator,
        "open_mcp_client",
        mock_open_client,
    )

    monkeypatch.setattr(
        orchestrator,
        "plan_next_action",
        planner,
    )

    monkeypatch.setattr(
        orchestrator,
        "retrieve",
        retriever,
    )

    return llm, client, planner, retriever


# ---------------------------------------
# TEST 1: MCP CHAINING + RAG INTEGRATION
# ---------------------------------------


@pytest.mark.asyncio
async def test_mcp_and_rag_workflow(dependencies):

    llm, client, planner, retriever = dependencies

    asset_data = {
        "results": [
            {
                "asset_id": "AST-CMP-301",
                "name": "Compressor 301",
                "site": "EastRefinery",
            }
        ],
        "total": 1,
    }

    alarm_data = {
        "data": [
            {
                "alarm_id": "AL-000957",
                "asset_id": "AST-CMP-301",
                "severity": "critical",
            }
        ],
        "total": 1,
    }

    client.call_tool.side_effect = [
        ToolResult(ok=True, data=asset_data),
        ToolResult(ok=True, data=alarm_data),
    ]

    async def mock_planning(**kwargs):

        observations = kwargs["observations"]

        if len(observations) == 0:
            return PlannerDecision(
                intent="investigate_asset",
                action="call_tool",
                tool_name="search_assets",
                arguments={"query": "Compressor 301"},
            )

        if len(observations) == 1:
            # Consume the actual previous tool output.
            asset = observations[0]["data"]["results"][0]

            return PlannerDecision(
                intent="investigate_asset",
                action="call_tool",
                tool_name="get_alarms",
                arguments={
                    "asset_id": asset["asset_id"],
                    "status": "active",
                },
            )

        if len(observations) == 2:
            assert observations[1]["data"] == alarm_data

            return PlannerDecision(
                intent="investigate_asset",
                action="retrieve_documents",
                retrieval_query="High vibration troubleshooting",
                retrieval_asset_id="AST-CMP-301",
                retrieval_site="EastRefinery",
            )

        return PlannerDecision(
            intent="investigate_asset",
            action="finish",
        )

    planner.side_effect = mock_planning

    retriever.return_value = [
        RetrievedChunk(
            chunk_id="compressor-001",
            text="Inspect vibration readings and bearing condition.",
            metadata={
                "source": "compressor_troubleshooting.md",
                "section": "Recommended Action",
                "asset_id": "AST-CMP-301",
            },
            score=0.85,
        )
    ]

    result = await run_investigation(
        question="Investigate Compressor 301",
        llm=llm,
    )

    assert result.status == "success"
    assert result.trace_id == "test-trace-001"

    assert len(result.observations) == 3
    assert len(result.rag_chunks) == 1
    assert result.warnings == []

    assert client.call_tool.await_count == 2

    client.call_tool.assert_any_await(
        "get_alarms",
        {
            "asset_id": "AST-CMP-301",
            "status": "active",
        },
    )

    retriever.assert_called_once_with(
        query="High vibration troubleshooting",
        asset_id="AST-CMP-301",
        site="EastRefinery",
        top_k=5,
    )


# ---------------------------------------
# TEST 2: PARTIAL MCP FAILURE
# ---------------------------------------


@pytest.mark.asyncio
async def test_partial_tool_failure(dependencies):

    llm, client, planner, retriever = dependencies

    planner.side_effect = [
        PlannerDecision(
            intent="investigate_asset",
            action="call_tool",
            tool_name="search_assets",
            arguments={"query": "Compressor 301"},
        ),
        PlannerDecision(
            intent="investigate_asset",
            action="call_tool",
            tool_name="get_alarms",
            arguments={"asset_id": "AST-CMP-301"},
        ),
        PlannerDecision(
            intent="investigate_asset",
            action="finish",
        ),
    ]

    client.call_tool.side_effect = [
        ToolResult(
            ok=True,
            data={"results": [{"asset_id": "AST-CMP-301"}]},
        ),
        ToolResult(
            ok=False,
            error="Alarm API unavailable",
        ),
    ]

    result = await run_investigation(
        question="Investigate Compressor 301",
        llm=llm,
    )

    assert result.status == "partial"

    assert len(result.observations) == 2

    # Previously collected evidence must be preserved.
    assert result.observations[0]["success"] is True

    assert result.observations[1]["success"] is False

    assert any("Alarm API unavailable" in warning for warning in result.warnings)

    retriever.assert_not_called()


# ---------------------------------------
# TEST 3: REPEATED ACTION PREVENTION
# ---------------------------------------


@pytest.mark.asyncio
async def test_repeated_tool_call_stops(dependencies):

    llm, client, planner, _ = dependencies

    decision = PlannerDecision(
        intent="investigate_asset",
        action="call_tool",
        tool_name="search_assets",
        arguments={"query": "Compressor 301"},
    )

    planner.return_value = decision

    client.call_tool.return_value = ToolResult(
        ok=True,
        data={"results": [{"asset_id": "AST-CMP-301"}]},
    )

    result = await run_investigation(
        question="Investigate Compressor 301",
        llm=llm,
    )

    assert result.status == "partial"

    assert client.call_tool.await_count == 1
    assert planner.await_count == 2

    assert "Repeated tool call stopped" in result.warnings


# ---------------------------------------
# TEST 4: MAXIMUM ITERATION LIMIT
# ---------------------------------------


@pytest.mark.asyncio
async def test_maximum_steps(dependencies):

    llm, client, planner, _ = dependencies

    planner.return_value = PlannerDecision(
        intent="investigate_asset",
        action="call_tool",
        tool_name="search_assets",
        arguments={"query": "Compressor 301"},
    )

    client.call_tool.return_value = ToolResult(
        ok=True,
        data={"results": [{"asset_id": "AST-CMP-301"}]},
    )

    result = await run_investigation(
        question="Investigate Compressor 301",
        llm=llm,
        max_steps=1,
    )

    assert result.status == "partial"

    assert planner.await_count == 1
    assert client.call_tool.await_count == 1

    assert "Maximum investigation steps reached" in result.warnings


# ---------------------------------------
# TEST 5: MCP SERVER UNAVAILABLE
# ---------------------------------------


@pytest.mark.asyncio
async def test_mcp_unavailable(monkeypatch, dependencies):

    llm, _, planner, retriever = dependencies

    monkeypatch.setattr(
        orchestrator,
        "open_mcp_client",
        Mock(side_effect=McpConnectionError("Connection refused")),
    )

    result = await run_investigation(
        question="Investigate Compressor 301",
        llm=llm,
    )

    assert result.status == "failed"

    assert "MCP server unavailable" in result.warnings

    assert result.observations == []
    assert result.rag_chunks == []

    planner.assert_not_awaited()
    retriever.assert_not_called()
