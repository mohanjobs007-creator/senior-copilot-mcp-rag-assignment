import json
import os
from typing import Any

import pytest
from copilot.service import CopilotService

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_E2E") != "1",
    reason="Requires running Alarm API, MCP server and RAG index",
)


class ScriptedLlm:
    def __init__(self):
        self.calls = 0

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:

        self.calls += 1

        payload = json.loads(user_prompt)

        # Step 1: discover the asset.
        if self.calls == 1:
            return {
                "intent": "investigate_asset",
                "action": "call_tool",
                "tool_name": "search_assets",
                "arguments": {
                    "query": "Compressor 301",
                },
            }

        # Step 2: consume the real asset search output.
        if self.calls == 2:
            observation = payload["observations"][0]

            assert observation["success"] is True

            asset = observation["data"]["results"][0]

            assert asset["name"] == "Compressor 301"

            return {
                "intent": "investigate_asset",
                "action": "call_tool",
                "tool_name": "get_alarms",
                "arguments": {
                    "asset_id": asset["asset_id"],
                    "status": "active",
                },
            }

        # Step 3: retrieve relevant knowledge documents.
        if self.calls == 3:
            observations = payload["observations"]

            asset = observations[0]["data"]["results"][0]
            alarm = observations[1]["data"]["data"][0]

            assert alarm["asset_id"] == asset["asset_id"]

            return {
                "intent": "investigate_asset",
                "action": "retrieve_documents",
                "retrieval_query": (f"{alarm['alarm_name']} {asset['name']} troubleshooting"),
                "retrieval_asset_id": asset["asset_id"],
                "retrieval_site": asset["site"],
            }

        # Step 4: complete the investigation.
        if self.calls == 4:
            return {
                "intent": "investigate_asset",
                "action": "finish",
            }

        # Step 5: generate an evidence-based test answer.
        if self.calls == 5:
            evidence = payload["evidence"]

            alarm_source = next(item for item in evidence if item["source"] == "get_alarms")

            document_source = next(item for item in evidence if item["kind"] == "document")

            alarm_data = json.loads(alarm_source["passage"])

            alarm = alarm_data["data"][0]

            return {
                "answer_summary": (
                    f"Active alarm {alarm['alarm_id']}: "
                    f"{alarm['alarm_name']} "
                    f"[{alarm_source['n']}]. "
                    f"Relevant troubleshooting guidance "
                    f"is available [{document_source['n']}]."
                ),
                "findings": [f"Alarm severity: {alarm['severity']} [{alarm_source['n']}]"],
                "recommended_actions": [
                    f"Review applicable troubleshooting guidance [{document_source['n']}]."
                ],
                "citations": [],
            }

        raise AssertionError("Unexpected additional LLM invocation")


@pytest.mark.asyncio
async def test_combined_mcp_rag_workflow():

    llm = ScriptedLlm()

    service = CopilotService(llm)

    turn = await service.ask(
        "Investigate the active alarm on Compressor 301 "
        "and retrieve relevant troubleshooting guidance."
    )

    response = turn.response
    investigation = turn.investigation

    # Verify successful orchestration.
    assert investigation.status == "success"
    assert investigation.warnings == []

    # Verify actual MCP execution.
    successful_tools = {
        entry["tool"] for entry in investigation.trace if entry["status"] == "success"
    }

    assert "search_assets" in successful_tools
    assert "get_alarms" in successful_tools

    # Verify actual RAG retrieval.
    assert len(investigation.rag_chunks) > 0

    assert any(
        chunk.metadata["source"] == "compressor_troubleshooting.md"
        for chunk in investigation.rag_chunks
    )

    # Verify grounded response.
    assert response.warnings == []

    assert len(response.citations) >= 3

    citation_kinds = {citation.kind for citation in response.citations}

    assert "document" in citation_kinds
    assert "alarm_data" in citation_kinds

    assert "AL-000957" in response.answer_summary

    # No ticket write is permitted.
    assert response.draft is None

    assert all(entry["tool"] != "create_ticket" for entry in investigation.trace)

    # Verify investigation and generation calls.
    assert llm.calls == 5

    print("\nE2E ANSWER:")
    print(response.answer_summary)

    print("\nMCP TOOLS:", successful_tools)
    print("RAG CHUNKS:", len(investigation.rag_chunks))
    print("CITATIONS:", len(response.citations))
    print("TRACE ID:", investigation.trace_id)
