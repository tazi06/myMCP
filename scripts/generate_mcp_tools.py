
import asyncio
import json
import os
from pathlib import Path

from fastmcp import Client
from devsecops_mcp.server import mcp


async def generate_tools():
    token = os.environ.get("MCP_AUTH_TOKEN")

    if not token:
        raise RuntimeError(
            "MCP_AUTH_TOKEN is required to generate the MCP tools snapshot"
        )

    async with Client(mcp, auth=token) as client:
        tools = await client.list_tools()

    if not tools:
        raise RuntimeError("No MCP tools discovered")

    tools_data = {
        "tools": [
            {
                "name": tool.name,
                "description": tool.description or "",
                "inputSchema": tool.input_schema,
            }
            for tool in tools
        ]
    }

    output_path = Path("reports/tools.json")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_path.write_text(
        json.dumps(tools_data, indent=2),
        encoding="utf-8",
    )

    print(f"Discovered {len(tools)} MCP tools:")

    for tool in tools:
        print(f"  - {tool.name}")

    print(f"Snapshot generated: {output_path}")


if __name__ == "__main__":
    asyncio.run(generate_tools())
#######################################