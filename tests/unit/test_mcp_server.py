import pytest
from alarm_mcp.server import create_server


@pytest.mark.asyncio
async def test_mcp_tool_registration() -> None:
    server = create_server()

    tools = await server.list_tools()

    names = [tool.name for tool in tools]

    assert "server_status" in names


@pytest.mark.asyncio
async def test_mcp_tool_input_schema() -> None:
    server = create_server()

    tools = await server.list_tools()

    tool = next(tool for tool in tools if tool.name == "server_status")

    schema = tool.inputSchema

    assert "client_name" in schema["required"]

    field = schema["properties"]["client_name"]

    assert field["type"] == "string"
    assert field["minLength"] == 1
    assert field["maxLength"] == 80


@pytest.mark.asyncio
async def test_mcp_tool_output_schema() -> None:
    server = create_server()

    tools = await server.list_tools()

    tool = next(tool for tool in tools if tool.name == "server_status")

    assert tool.outputSchema is not None

    properties = tool.outputSchema["properties"]

    assert "server" in properties
    assert "status" in properties
    assert "client_name" in properties
