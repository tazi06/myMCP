
import json

import httpx
import pytest

from devsecops_mcp.server import mcp


TEST_TOKEN = "test-token-" + "a" * 40


@pytest.fixture
def anyio_backend():
    return "asyncio"


def initialize_payload():
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {
                "name": "protocol-test",
                "version": "1.0.0",
            },
        },
    }


def extract_payload(response):
    data_line = next(
        line.removeprefix("data: ").strip()
        for line in response.text.splitlines()
        if line.startswith("data: ")
    )
    return json.loads(data_line)


async def initialize_client(client):
    headers = {
        "Authorization": f"Bearer {TEST_TOKEN}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    response = await client.post(
        "/mcp",
        headers=headers,
        json=initialize_payload(),
    )

    assert response.status_code == 200

    session_headers = {
        **headers,
        "mcp-session-id": response.headers["mcp-session-id"],
    }

    await client.post(
        "/mcp",
        headers=session_headers,
        json={
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
        },
    )

    return session_headers


@pytest.mark.anyio
async def test_mcp_client_initializes():
    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            headers = await initialize_client(client)

    assert "mcp-session-id" in headers


@pytest.mark.anyio
async def test_mcp_tools_are_discoverable():
    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            headers = await initialize_client(client)

            response = await client.post(
                "/mcp",
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/list",
                    "params": {},
                },
            )

    assert response.status_code == 200

    result = extract_payload(response)["result"]

    tool_names = {
        tool["name"]
        for tool in result["tools"]
    }

    assert tool_names == {
        "inspect_project",
        "security_scan",
        "analyze_findings",
        "generate_report",
    }


@pytest.mark.anyio
async def test_mcp_tool_call():
    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            headers = await initialize_client(client)

            response = await client.post(
                "/mcp",
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "analyze_findings",
                        "arguments": {"findings": []},
                    },
                },
            )

    assert response.status_code == 200

    payload = extract_payload(response)

    assert "error" not in payload

    result = payload["result"]

    assert result.get("isError") is not True

    structured = result.get("structuredContent", {})

    if "total_findings" in structured:
        assert structured["total_findings"] == 0
    else:
        content = result.get("content", [])
        assert content
        assert any(
            "total_findings" in item.get("text", "")
            for item in content
        )
