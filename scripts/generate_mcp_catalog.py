"""Generate docs/mcp-tool-catalog.md from a running local MCP server.

Run from the repository root with its virtual environment active.
No LLM requests or ticket writes are performed.
"""

# ruff: noqa: E501
import asyncio
import json
from pathlib import Path

from copilot.mcp_client import open_mcp_client

WINDOW = {"start_time": "2026-05-01T00:00:00Z", "end_time": "2026-07-01T00:00:00Z"}
ASSET = "AST-CMP-301"
ALARM = "AL-000957"

# Operation mappings are from the supplied Postman contracts and implemented
# mock ticket API. Examples use the synthetic seed data.
TOOLS = {
    "server_status": (
        "Inspect MCP server status",
        "MCP server status operation",
        {"client_name": "copilot-documentation"},
    ),
    "search_assets": (
        "Resolve an asset name or tag to its identifier",
        "GET /assets/search",
        {"query": "Compressor 301", "limit": 5},
    ),
    "get_asset_metadata": (
        "Get equipment and site metadata",
        "GET /assets/{asset_id}/metadata",
        {"asset_id": ASSET},
    ),
    "get_alarms": (
        "Retrieve a filtered, paginated alarm list",
        "GET /alarms",
        {"asset_id": ASSET, "status": "active", "page": 1, "page_size": 5},
    ),
    "get_alarm_details": ("Get a single alarm", "GET /alarms/{alarm_id}", {"alarm_id": ALARM}),
    "get_alarm_summary": (
        "Aggregate alarms and KPI metrics",
        "POST /alarms/summary",
        {
            "time_range": WINDOW,
            "asset_ids": [ASSET],
            "group_by": ["severity"],
            "kpis": ["alarm_count"],
        },
    ),
    "get_alarm_trends": (
        "Retrieve alarm metrics over time",
        "POST /alarms/trends",
        {"time_range": WINDOW, "asset_ids": [ASSET], "bucket": "daily", "metrics": ["alarm_count"]},
    ),
    "get_alarm_correlation": (
        "Identify related equipment alarms",
        "POST /alarms/correlation",
        {
            "time_range": WINDOW,
            "asset_ids": ["AST-BFP-101", "AST-DEA-201", "AST-FWV-101"],
            "method": "cooccurrence",
            "lag_minutes": 15,
            "min_support": 1,
        },
    ),
    "get_alarm_flood_analysis": (
        "Detect alarm flood windows",
        "POST /alarms/flood-analysis",
        {
            "time_range": WINDOW,
            "unit": "Unit 2",
            "threshold_count": 10,
            "rolling_window_minutes": 10,
        },
    ),
    "get_alarm_priority_score": (
        "Retrieve the source-system alarm priority score and factors",
        "POST /alarms/priority-score",
        {"alarm_id": ALARM},
    ),
    "get_operator_recommendations": (
        "Get suggested operator actions and related alarm context",
        "POST /recommendations/operator-actions",
        {"alarm_id": ALARM},
    ),
    "search_historical_tickets": (
        "Search resolved historical incidents",
        "GET /tickets (historical filter)",
        {"asset_id": ASSET, "page": 1, "page_size": 2},
    ),
    "search_open_tickets": (
        "Search existing open tickets for an alarm or asset",
        "GET /tickets (open filter)",
        {"alarm_id": ALARM, "page": 1, "page_size": 2},
    ),
    "get_ticket_details": (
        "Get a ticket and its resolution information",
        "GET /tickets/{ticket_id}",
        {"ticket_id": "INC-10012"},
    ),
    "create_ticket": (
        "Create a reviewed synthetic incident after explicit approval",
        "POST /tickets",
        {
            "draft": {
                "short_description": "High vibration on Compressor 301",
                "description": (
                    "Synthetic incident; investigate possible bearing wear using "
                    "approved procedures."
                ),
                "priority": "P2",
                "asset_id": ASSET,
                "site": "EastRefinery",
                "alarm_ids": [ALARM],
            },
            "confirmed": True,
            "idempotency_key": "example-only-do-not-submit",
        },
    ),
}


def block(data):
    return "```json\n" + json.dumps(data, indent=2, ensure_ascii=False) + "\n```\n"


def adapt_example(schema, example):
    "Only send supported top-level parameters; accommodate known name variants."
    properties = schema.get("properties", {})
    aliases = {
        "lag_minutes": ("lag_window_minutes", "max_lag_minutes"),
        "rolling_window_minutes": ("window_minutes", "rolling_minutes"),
        "bucket": ("granularity", "interval"),
    }
    result = {}
    for name, value in example.items():
        if name in properties:
            result[name] = value
        else:
            for alias in aliases.get(name, ()):
                if alias in properties:
                    result[alias] = value
                    break
    # If a specific example value conflicts with an enum, prefer the documented
    # default, when available. Do not invent values for unknown required fields.
    for name, value in list(result.items()):
        field = properties[name]
        if "enum" in field and value not in field["enum"] and "default" in field:
            result[name] = field["default"]
    return result


async def main():
    lines = [
        "# MCP Tool Catalog",
        "",
        (
            "The Alarm Management MCP server exposes the alarm simulator "
            "and mock ticketing system through Streamable HTTP. Input and "
            "output schemas below are obtained from live tool discovery. "
            "Read-only example responses are captured from the synthetic "
            "simulator. No ticket is created by this generator."
        ),
        "",
        "## Start independently",
        "",
        (
            "With the Alarm API running and the repository virtual "
            "environment active, set `ALARM_API_BASE_URL` and "
            "`ALARM_API_TOKEN`, then run the following from the repository "
            "root:"
        ),
        "",
        "```bash",
        ('PYTHONPATH="mcp-servers/alarm-management;apps/alarm-api" python -m alarm_mcp.server'),
        "```",
        "",
        (
            "The command above is for Windows Git Bash. On Linux/macOS use "
            "`:` instead of `;`. With Docker, use `docker compose up -d "
            "alarm-api alarm-mcp`. The local MCP endpoint is "
            "`http://localhost:9000/mcp`."
        ),
        "",
        "## Shared tool behaviour",
        "",
        (
            "- Authentication: the MCP-to-source connector uses the "
            "configured bearer token (`ALARM_API_TOKEN`). The local MCP "
            "endpoint itself has no independent caller authentication; "
            "restrict it to the trusted local demonstration environment. "
            "The source token is not part of a tool argument or LLM prompt."
        ),
        (
            "- Validation: FastMCP typed contracts and the copilot's "
            "discovered JSON Schema validation are used; tool and transport"
            " errors are mapped to safe failure results. The client expects"
            " structured object responses. Invalid identifiers or "
            "unavailable sources may return tool errors."
        ),
        (
            "- Timeouts: the copilot MCP client uses a 30-second read "
            "timeout. The source connector uses bounded HTTP timeouts (10 "
            "seconds, 3 seconds for connection establishment in the "
            "implemented design); confirm against "
            "`connectors/alarm_client.py` if changed."
        ),
        (
            "- Retry: the source connector retries eligible read-only "
            "operations on transient connection/timeout and selected 5xx "
            "errors, with up to three attempts in the implemented design. "
            "Ticket writes are not automatically retried."
        ),
        (
            "- Tracing: the client supplies a generated trace ID when "
            "supported and records tool status, duration and error. The "
            "connector forwards trace/client/metadata headers to source "
            "requests."
        ),
        (
            "- Pagination: list tools return page metadata where "
            "applicable. Callers must follow pages for exhaustive results; "
            "the agent's bounded loop may limit completeness."
        ),
        (
            "- Writes: `create_ticket` is excluded from the planner's "
            "available tools. A separate local human approval workflow "
            "submits the reviewed payload and idempotency key. This is not "
            "production-grade caller authorization."
        ),
        "",
    ]
    failures = []
    async with open_mcp_client() as client:
        discovered = set(client.tools)
        missing = set(TOOLS) - discovered
        if missing:
            lines += ["**Expected but not discovered:** " + ", ".join(sorted(missing)), ""]
            failures.extend(sorted(missing))
        read_names = {tool.name for tool in client.available_tools()}
        lines += [f"## Registered tools ({len(discovered)})", ""]
        for name, tool in sorted(client.tools.items()):
            if name not in TOOLS:
                failures.append(name)
            purpose, operation, example = TOOLS.get(
                name,
                (
                    tool.description or "Undocumented operation",
                    "Verify source mapping in server code",
                    {},
                ),
            )
            schema = tool.inputSchema
            output = getattr(tool, "outputSchema", None)
            arguments = adapt_example(schema, example)
            lines += [
                f"### `{name}`",
                "",
                f"**Purpose:** {purpose}",
                "",
                f"**Registered description:** {tool.description or 'Not supplied'}",
                "",
                f"**Source operation:** `{operation}`.",
                "",
                (
                    "**Access:** "
                    + (
                        "Read-only"
                        if name in read_names
                        else "Restricted; not available to the LLM planner"
                    )
                    + (
                        ". See shared authentication, validation, error and timeout "
                        "behaviour above."
                    )
                ),
                "",
            ]
            if name == "server_status":
                lines += [
                    (
                        "This is a server-level status tool; source "
                        "authentication/retry rules apply only if it performs an "
                        "upstream request."
                    ),
                    "",
                ]
            if name == "create_ticket":
                lines += [
                    (
                        "An unconfirmed request is blocked. Invalid payloads, unknown "
                        "asset/alarm IDs, source failure and conflicting idempotency "
                        "keys may prevent creation. Existing open-ticket checks are "
                        "performed by the application before submission. A new preview "
                        "must be reviewed after edits."
                    ),
                    "",
                ]
            lines += ["**Input schema (discovered):**", "", block(schema)]
            lines += [
                "**Output schema:**",
                "",
                block(output)
                if output is not None
                else (
                    "No outputSchema advertised by the server; see structured "
                    "response example below and the server's typed return contract."
                    "\n"
                ),
            ]
            lines += [
                "**Example invocation (MCP tool arguments):**",
                "",
                block({"name": name, "arguments": arguments}),
            ]
            if name == "create_ticket":
                lines += [
                    "**Example response (illustrative, not executed):**",
                    "",
                    block(
                        {
                            "ticket_id": "INC-EXAMPLE",
                            "short_description": example["draft"]["short_description"],
                            "description": example["draft"]["description"],
                            "priority": "P2",
                            "status": "open",
                            "asset_id": ASSET,
                            "site": "EastRefinery",
                            "alarm_ids": [ALARM],
                            "opened_at": "2026-12-07T00:00:00Z",
                            "resolved_at": None,
                            "resolution_notes": None,
                        }
                    ),
                    (
                        "The actual ID, timestamp and status come from the simulator "
                        "after approved creation; this is not a recorded write result."
                    ),
                    "",
                ]
            elif name in read_names and name in TOOLS:
                result = await client.call_tool(name, arguments)
                if result.ok:
                    lines += ["**Example response (captured):**", "", block(result.data)]
                else:
                    failures.append(name)
                    lines += [
                        "**Example invocation failed:** " + str(result.error),
                        (
                            "Review the discovered input schema and rerun with valid "
                            "arguments before submission."
                        ),
                        "",
                    ]
            else:
                failures.append(name)
                lines += [
                    ("**Example response:** Not executed; document and verify this tool manually."),
                    "",
                ]
        lines += [
            "## Generation audit",
            "",
            f"Discovery trace ID: `{client.trace_id}`.",
            "",
            (
                "All read examples were invoked using the normal schema-aware "
                "MCP client. No LLM was called and no write tool was invoked."
            ),
            "",
        ]
    path = Path("docs/mcp-tool-catalog.md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Generated {path} ({len(discovered)} registered tools)")
    if failures:
        print("Review required for: " + ", ".join(sorted(set(failures))))
        print("Do not treat this catalog as fully verified until these examples are resolved.")
        return 1
    print("Read-only examples captured. Ticket write example is explicitly illustrative.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
