import asyncio
import json

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main() -> None:
    url = "http://127.0.0.1:9000/mcp"

    async with streamable_http_client(url) as (
        read_stream,
        write_stream,
        _,
    ):
        async with ClientSession(
            read_stream,
            write_stream,
        ) as session:
            await session.initialize()

            tools = await session.list_tools()

            print("Discovered tools:")

            for tool in tools.tools:
                print("Tool name:", tool.name)
                print("Description:", tool.description)

                print(
                    json.dumps(
                        tool.inputSchema,
                        indent=2,
                    )
                )

            result = await session.call_tool(
                "server_status",
                arguments={
                    "client_name": "copilot-test",
                },
            )

            print("Tool response:")
            print(result.structuredContent)

            if result.isError:
                raise RuntimeError("MCP tool execution failed")


if __name__ == "__main__":
    asyncio.run(main())
