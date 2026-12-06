import os
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from alarm_mcp.tools_alarms import (
    get_alarm_details,
    get_alarms,
    get_asset_metadata,
    search_assets,
)
from alarm_mcp.tools_analytics import (
    get_alarm_correlation,
    get_alarm_flood_analysis,
    get_alarm_priority_score,
    get_alarm_summary,
    get_alarm_trends,
    get_operator_recommendations,
)
from alarm_mcp.tools_ticket_writes import create_ticket
from alarm_mcp.tools_tickets import (
    get_ticket_details,
    search_historical_tickets,
    search_open_tickets,
)


class ServerStatus(BaseModel):
    server: str
    status: Literal["ok"]
    client_name: str


def create_server() -> FastMCP:
    mcp = FastMCP(
        name="alarm-management",
        instructions=(
            "Provides access to industrial alarm management and incident ticketing capabilities."
        ),
        host=os.getenv("MCP_HOST", "127.0.0.1"),
        port=int(os.getenv("MCP_PORT", "9000")),
        stateless_http=True,
        json_response=True,
    )

    @mcp.tool()
    def server_status(
        client_name: Annotated[
            str,
            Field(min_length=1, max_length=80),
        ],
    ) -> ServerStatus:
        """Verify connectivity to the MCP server."""

        return ServerStatus(
            server="alarm-management",
            status="ok",
            client_name=client_name,
        )

    mcp.add_tool(search_assets)
    mcp.add_tool(get_asset_metadata)
    mcp.add_tool(get_alarms)
    mcp.add_tool(get_alarm_details)
    mcp.add_tool(get_alarm_summary)
    mcp.add_tool(get_alarm_trends)
    mcp.add_tool(get_alarm_correlation)
    mcp.add_tool(get_alarm_flood_analysis)
    mcp.add_tool(get_alarm_priority_score)
    mcp.add_tool(get_operator_recommendations)
    mcp.add_tool(search_historical_tickets)
    mcp.add_tool(search_historical_tickets)
    mcp.add_tool(search_open_tickets)
    mcp.add_tool(get_ticket_details)
    mcp.add_tool(create_ticket)
    return mcp


mcp = create_server()


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
