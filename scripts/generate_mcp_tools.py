
import asyncio
import json
import os
from pathlib import Path

import httpx

from devsecops_mcp.server import mcp


MCP_ENDPOINT = "http://test/mcp"
TOKEN_ENV = "MCP_CI_AUTH_TOKEN"


def extract_jsonrpc_payload(response: httpx.Response) -> dict:
    """Extract a JSON-RPC payload from JSON or SSE response."""

    content_type = response.headers.get("content-type", "")

    if "application/json" in content_type:
        return response.json()

    for line in response.text.splitlines():
        if line.startswith("data: "):
            return json.loads(line[6:])

    raise RuntimeError(
        f"No JSON-RPC payload found. Response: {response.text[:500]}"
    )


async def generate_tools():
    token = os.environ.get(TOKEN_ENV)

    if not token or len(token) < 32:
        raise RuntimeError(
            f"{TOKEN_ENV} must be configured with at least 32 characters"
        )

    app = mcp.http_app()

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
            headers=headers,
            timeout=30,
        ) as client:

            # 1. Initialize MCP session
            initialize_response = await client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-03-26",
                        "capabilities": {},
                        "clientInfo": {
                            "name": "cisco-mcp-scanner",
                            "version": "1.0.0",
                        },
                    },
                },
            )

            initialize_response.raise_for_status()

            initialize_payload = extract_jsonrpc_payload(
                initialize_response
            )

            if "error" in initialize_payload:
                raise RuntimeError(
                    f"MCP initialization failed: {initialize_payload['error']}"
                )

            session_id = initialize_response.headers.get(
                "mcp-session-id"
            )

            if not session_id:
                raise RuntimeError(
                    "MCP server did not return mcp-session-id"
                )

            session_headers = {
                **headers,
                "mcp-session-id": session_id,
            }

            # 2. Notify server that initialization is complete
            initialized_response = await client.post(
                "/mcp",
                headers=session_headers,
                json={
                    "jsonrpc": "2.0",
                    "method": "notifications/initialized",
                },
            )

            initialized_response.raise_for_status()

            # 3. Discover authorized tools
            tools_response = await client.post(
                "/mcp",
                headers=session_headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/list",
                    "params": {},
                },
            )

            tools_response.raise_for_status()

            tools_payload = extract_jsonrpc_payload(tools_response)

            if "error" in tools_payload:
                raise RuntimeError(
                    f"Tool discovery failed: {tools_payload['error']}"
                )

            tools = tools_payload.get("result", {}).get("tools", [])

    if not tools:
        raise RuntimeError(
            "No MCP tools discovered. Check CI token scopes and server configuration."
        )

    tools_data = {
        "tools": [
            {
                "name": tool["name"],
                "description": tool.get("description") or "",
                "inputSchema": tool.get("inputSchema", {}),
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
        print(f"  - {tool['name']}")

    print(f"Snapshot generated: {output_path}")


if __name__ == "__main__":
    asyncio.run(generate_tools())
