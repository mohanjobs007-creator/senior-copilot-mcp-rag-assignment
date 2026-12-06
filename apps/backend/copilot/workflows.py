from typing import Any

from copilot.mcp_client import McpClient


async def investigate_asset(
    client: McpClient,
    query: str,
) -> dict[str, Any]:

    warnings: list[str] = []

    result: dict[str, Any] = {
        "status": "success",
        "asset": None,
        "active_alarms": [],
        "priority_scores": [],
        "historical_tickets": None,
        "open_tickets": None,
        "warnings": warnings,
        "needs_user_input": None,
    }

    async def execute(
        name: str,
        arguments: dict[str, Any],
    ) -> dict[str, Any] | None:

        response = await client.call_tool(name, arguments)

        if not response.ok:
            warnings.append(f"{name}: {response.error}")
            return None

        return response.data

    # Step 1: Discover the asset.
    search = await execute(
        "search_assets",
        {"query": query, "limit": 10},
    )

    if search is None:
        result["status"] = "failed"
        return result

    assets = search["results"]

    if not assets:
        result["status"] = "no_result"
        warnings.append("No matching asset found")
        return result

    if len(assets) > 1 or search["total"] > 1:
        result["status"] = "needs_input"
        result["candidates"] = assets
        result["needs_user_input"] = "Multiple assets found. Please specify the asset."
        return result

    asset = assets[0]

    # Pass the discovered asset ID to subsequent tools.
    asset_id = asset["asset_id"]

    # Step 2: Retrieve asset metadata.
    metadata = await execute(
        "get_asset_metadata",
        {"asset_id": asset_id},
    )

    result["asset"] = metadata if metadata is not None else asset

    # Step 3: Retrieve active alarms.
    alarms = await execute(
        "get_alarms",
        {
            "asset_id": asset_id,
            "status": "active",
            "page": 1,
            "page_size": 50,
        },
    )

    if alarms is not None:
        result["active_alarms"] = alarms["data"]

        if alarms["total"] > len(alarms["data"]):
            warnings.append("Only the first page of active alarms was retrieved")

        # Step 4: Calculate alarm priorities.
        for alarm in alarms["data"]:
            priority = await execute(
                "get_alarm_priority_score",
                {"alarm_id": alarm["alarm_id"]},
            )

            if priority is not None:
                result["priority_scores"].append(priority)

        result["priority_scores"].sort(
            key=lambda item: item["score"],
            reverse=True,
        )

    # Step 5: Retrieve historical incidents.
    result["historical_tickets"] = await execute(
        "search_historical_tickets",
        {
            "asset_id": asset_id,
            "page_size": 5,
        },
    )

    # Step 6: Check existing open incidents.
    result["open_tickets"] = await execute(
        "search_open_tickets",
        {
            "asset_id": asset_id,
            "page_size": 5,
        },
    )

    if warnings:
        result["status"] = "partial"

    return result
