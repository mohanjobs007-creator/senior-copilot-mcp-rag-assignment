import os
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field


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

    return mcp


mcp = create_server()


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
