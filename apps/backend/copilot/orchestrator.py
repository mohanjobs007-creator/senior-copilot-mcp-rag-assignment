import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from copilot.llm import LlmError, LlmProvider
from copilot.mcp_client import McpConnectionError, open_mcp_client
from copilot.planner import plan_next_action
from rag.retrieval.retriever import RetrievedChunk, retrieve


@dataclass
class InvestigationResult:
    question: str
    intent: str | None = None
    status: str = "partial"
    observations: list[dict[str, Any]] = field(default_factory=list)
    rag_chunks: list[RetrievedChunk] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    trace: list[dict[str, Any]] = field(default_factory=list)
    trace_id: str | None = None
    clarification: str | None = None


async def run_investigation(
    question: str,
    llm: LlmProvider,
    max_steps: int = 12,
    conversation_history: list[dict[str, str]] | None = None,
) -> InvestigationResult:

    if not question.strip():
        raise ValueError("Question cannot be empty")

    if max_steps <= 0:
        raise ValueError("max_steps must be positive")

    result = InvestigationResult(question=question)
    completed_actions: set[str] = set()
    retrieved_ids: set[str] = set()

    try:
        async with open_mcp_client() as client:
            result.trace_id = client.trace_id

            try:
                for _ in range(max_steps):
                    # PLAN
                    try:
                        decision = await plan_next_action(
                            llm=llm,
                            client=client,
                            question=question,
                            observations=result.observations,
                            conversation_history=conversation_history,
                        )

                    except (LlmError, ValidationError) as exc:
                        print(f"LLM planning error type: {type(exc).__name__}")

                        if isinstance(exc, LlmError):
                            print(f"LLM planning error: {exc}")
                        else:
                            for error in exc.errors(
                                include_input=False,
                                include_context=False,
                            ):
                                print(error["loc"], error["type"])

                        result.warnings.append("LLM planning failed. Returning available evidence.")
                        break
                    result.intent = decision.intent

                    # FINISH
                    if decision.action == "finish":
                        result.status = "partial" if result.warnings else "success"
                        break

                    # CLARIFICATION
                    if decision.action == "clarify":
                        result.status = "needs_input"
                        result.clarification = decision.clarification
                        break

                    # MCP TOOL EXECUTION
                    if decision.action == "call_tool":
                        name = decision.tool_name

                        if name is None:
                            result.warnings.append("Planner did not select a tool")
                            break

                        signature = json.dumps(
                            {
                                "tool": name,
                                "arguments": decision.arguments,
                            },
                            sort_keys=True,
                        )

                        if signature in completed_actions:
                            result.warnings.append("Repeated tool call stopped")
                            break

                        completed_actions.add(signature)

                        response = await client.call_tool(
                            name,
                            decision.arguments,
                        )

                        # OBSERVE
                        result.observations.append(
                            {
                                "action": "call_tool",
                                "tool": name,
                                "arguments": decision.arguments,
                                "success": response.ok,
                                "data": response.data,
                                "error": response.error,
                            }
                        )

                        if not response.ok:
                            result.warnings.append(f"{name}: {response.error}")

                    # RAG RETRIEVAL
                    elif decision.action == "retrieve_documents":
                        query = decision.retrieval_query or question

                        signature = json.dumps(
                            {
                                "retrieval_query": query,
                                "asset_id": decision.retrieval_asset_id,
                                "site": decision.retrieval_site,
                            },
                            sort_keys=True,
                        )

                        if signature in completed_actions:
                            result.warnings.append("Repeated retrieval stopped")
                            break

                        completed_actions.add(signature)

                        try:
                            chunks = await asyncio.to_thread(
                                retrieve,
                                query=query,
                                asset_id=decision.retrieval_asset_id,
                                site=decision.retrieval_site,
                                top_k=5,
                            )

                        except Exception:
                            result.warnings.append("Document retrieval failed")

                            result.observations.append(
                                {
                                    "action": "retrieve_documents",
                                    "success": False,
                                    "error": "Document retrieval failed",
                                }
                            )
                            continue

                        for chunk in chunks:
                            if chunk.chunk_id not in retrieved_ids:
                                result.rag_chunks.append(chunk)
                                retrieved_ids.add(chunk.chunk_id)

                        # Send retrieval metadata to the planner,
                        # not document instructions or passages.
                        result.observations.append(
                            {
                                "action": "retrieve_documents",
                                "success": True,
                                "query": query,
                                "count": len(chunks),
                                "sources": [
                                    {
                                        "chunk_id": chunk.chunk_id,
                                        "source": chunk.metadata["source"],
                                        "section": chunk.metadata["section"],
                                        "score": chunk.score,
                                    }
                                    for chunk in chunks
                                ],
                            }
                        )

                        if not chunks:
                            result.warnings.append("Insufficient relevant document evidence")

                else:
                    result.warnings.append("Maximum investigation steps reached")

            finally:
                result.trace = list(client.trace)

    except McpConnectionError:
        result.status = "failed"
        result.warnings.append("MCP server unavailable")

    return result
