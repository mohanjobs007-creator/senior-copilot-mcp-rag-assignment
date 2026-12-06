import asyncio
import json
from uuid import uuid4

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def call_tool(
    session: ClientSession,
    name: str,
    arguments: dict,
) -> dict:
    result = await session.call_tool(
        name,
        arguments=arguments,
    )

    if result.isError:
        raise RuntimeError(f"{name} failed: {result.content}")

    if result.structuredContent is None:
        raise RuntimeError(f"{name} returned no structured response")

    print(f"SUCCESS: {name}")

    return result.structuredContent


async def main() -> None:
    trace_id = uuid4().hex

    print("Investigation trace ID:", trace_id)

    async with streamable_http_client("http://127.0.0.1:9000/mcp") as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # Step 1: Search assets
            search = await call_tool(
                session,
                "search_assets",
                {
                    "query": "Boiler Feed Pump 101",
                    "trace_id": trace_id,
                },
            )

            if not search["results"]:
                raise RuntimeError("No matching assets")

            asset_id = search["results"][0]["asset_id"]

            print("Asset ID:", asset_id)

            # Step 2: Retrieve metadata
            metadata = await call_tool(
                session,
                "get_asset_metadata",
                {
                    "asset_id": asset_id,
                    "trace_id": trace_id,
                },
            )

            # Step 3: Retrieve active alarms
            alarms = await call_tool(
                session,
                "get_alarms",
                {
                    "asset_id": asset_id,
                    "status": "active",
                    "page_size": 5,
                    "trace_id": trace_id,
                },
            )

            if not alarms["data"]:
                raise RuntimeError("No active alarms found")

            alarm_id = alarms["data"][0]["alarm_id"]

            print("Alarm ID:", alarm_id)

            # Step 4: Retrieve alarm details
            details = await call_tool(
                session,
                "get_alarm_details",
                {
                    "alarm_id": alarm_id,
                    "trace_id": trace_id,
                },
            )

            # Step 5: Combine investigation context
            investigation = {
                "trace_id": trace_id,
                "asset": metadata,
                "alarm_details": details,
                "total_active_alarms": alarms["total"],
            }

            print("\nInvestigation result:")

            print(
                json.dumps(
                    investigation,
                    indent=2,
                )
            )


if __name__ == "__main__":
    asyncio.run(main())
