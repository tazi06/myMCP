
import pytest
from fastmcp import Client

from devsecops_mcp.server import mcp


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_mcp_client_initializes():
    async with Client(mcp) as client:
        tools = await client.list_tools()

    assert tools is not None


@pytest.mark.anyio
async def test_mcp_tools_are_discoverable():
    async with Client(mcp) as client:
        tools = await client.list_tools()

    tool_names = {tool.name for tool in tools}

    assert tool_names == {
        "inspect_project",
        "security_scan",
        "analyze_findings",
        "generate_report",
    }


@pytest.mark.anyio
async def test_mcp_tool_call():
    async with Client(mcp) as client:
        result = await client.call_tool(
            "analyze_findings",
            {"findings": []},
        )

    assert result.data["total_findings"] == 0
