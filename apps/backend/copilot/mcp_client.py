from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta
from time import perf_counter
from typing import Any
from uuid import uuid4

from jsonschema import Draft202012Validator
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import PaginatedRequestParams, Tool

from config.settings import McpSettings

READ_ONLY_TOOLS = {
    "server_status",
    "search_assets",
    "get_asset_metadata",
    "get_alarms",
    "get_alarm_details",
    "get_alarm_summary",
    "get_alarm_trends",
    "get_alarm_correlation",
    "get_alarm_flood_analysis",
    "get_alarm_priority_score",
    "get_operator_recommendations",
    "search_historical_tickets",
    "search_open_tickets",
    "get_ticket_details",
}


class McpConnectionError(Exception):
    pass


@dataclass
class ToolResult:
    ok: bool
    data: dict[str, Any] | None = None
    error: str | None = None


class McpClient:
    def __init__(self, session: ClientSession):
        self.session = session
        self.tools: dict[str, Tool] = {}
        self.trace_id = uuid4().hex
        self.trace: list[dict[str, Any]] = []

    async def discover_tools(self) -> list[Tool]:

        discovered = {}
        cursor = None

        while True:
            if cursor is None:
                response = await self.session.list_tools()

            else:
                response = await self.session.list_tools(
                    params=PaginatedRequestParams(cursor=cursor)
                )

            for tool in response.tools:
                discovered[tool.name] = tool

            cursor = response.nextCursor

            if not cursor:
                break

        self.tools = discovered

        return list(self.tools.values())

    def available_tools(self) -> list[Tool]:

        return [tool for name, tool in self.tools.items() if name in READ_ONLY_TOOLS]

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> ToolResult:

        return await self._invoke_tool(
            name,
            arguments,
        )

    async def create_approved_ticket(
        self,
        draft: dict[str, Any],
        confirmed: bool,
        idempotency_key: str,
    ) -> ToolResult:

        return await self._invoke_tool(
            "create_ticket",
            {
                "draft": draft,
                "confirmed": confirmed,
                "idempotency_key": idempotency_key,
            },
            approved_write=confirmed is True,
        )

    async def _invoke_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        approved_write: bool = False,
    ) -> ToolResult:

        started = perf_counter()

        def finish(
            status: str,
            data: dict[str, Any] | None = None,
            error: str | None = None,
        ) -> ToolResult:

            self.trace.append(
                {
                    "trace_id": self.trace_id,
                    "tool": name,
                    "status": status,
                    "duration_ms": round(
                        (perf_counter() - started) * 1000,
                        2,
                    ),
                    "error": error,
                }
            )

            return ToolResult(
                ok=status == "success",
                data=data,
                error=error,
            )

        # Check whether the tool is registered.
        if name not in self.tools:
            return finish(
                "unavailable",
                error="Requested MCP tool is unavailable",
            )

        # Allow read-only tools or explicitly approved
        # ticket creation.
        if name not in READ_ONLY_TOOLS and not (name == "create_ticket" and approved_write):
            return finish(
                "blocked",
                error="Tool requires a separate approval workflow",
            )

        tool = self.tools[name]
        payload = dict(arguments)

        properties = tool.inputSchema.get("properties", {})

        # Propagate the investigation trace ID.
        if "trace_id" in properties:
            payload["trace_id"] = self.trace_id

        # Validate arguments against the discovered schema.
        validator = Draft202012Validator(
            tool.inputSchema,
            format_checker=(Draft202012Validator.FORMAT_CHECKER),
        )

        validation_error = next(
            validator.iter_errors(payload),
            None,
        )

        if validation_error is not None:
            field = ".".join(str(part) for part in validation_error.absolute_path) or "arguments"

            return finish(
                "invalid_arguments",
                error=(f"Invalid {field}: {validation_error.validator} constraint"),
            )

        # Execute the MCP tool.
        try:
            result = await self.session.call_tool(
                name,
                arguments=payload,
            )

        except Exception:
            return finish(
                "failed",
                error="MCP tool invocation failed",
            )

        # Handle server-side tool errors.
        if result.isError:
            return finish(
                "failed",
                error="MCP server returned a tool error",
            )

        # Validate structured response.
        if not isinstance(result.structuredContent, dict):
            return finish(
                "invalid_response",
                error="Expected structured tool output",
            )

        return finish(
            "success",
            data=result.structuredContent,
        )


@asynccontextmanager
async def open_mcp_client() -> AsyncIterator[McpClient]:

    settings = McpSettings()

    async with AsyncExitStack() as stack:
        try:
            read, write, _ = await stack.enter_async_context(
                streamable_http_client(str(settings.mcp_server_url))
            )

            session = await stack.enter_async_context(
                ClientSession(
                    read,
                    write,
                    read_timeout_seconds=timedelta(seconds=30),
                )
            )

            await session.initialize()

            client = McpClient(session)

            await client.discover_tools()

        except Exception as exc:
            raise McpConnectionError("Unable to connect to or discover MCP tools") from exc

        yield client
