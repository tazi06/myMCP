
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
                "name": "authorization-test",
                "version": "1.0.0",
            },
        },
    }


@pytest.mark.anyio
async def test_mcp_rejects_requests_without_token():
    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/mcp",
                headers={
                    "Accept": "application/json, text/event-stream",
                    "Content-Type": "application/json",
                },
                json=initialize_payload(),
            )

    assert response.status_code == 401


@pytest.mark.anyio
async def test_mcp_accepts_requests_with_valid_token():
    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/mcp",
                headers={
                    "Authorization": f"Bearer {TEST_TOKEN}",
                    "Accept": "application/json, text/event-stream",
                    "Content-Type": "application/json",
                },
                json=initialize_payload(),
            )

    assert response.status_code == 200


@pytest.mark.anyio
async def test_mcp_rejects_requests_with_invalid_token():
    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/mcp",
                headers={
                    "Authorization": "Bearer invalid-token",
                    "Accept": "application/json, text/event-stream",
                    "Content-Type": "application/json",
                },
                json=initialize_payload(),
            )

    assert response.status_code == 401


@pytest.mark.anyio
async def test_authenticated_client_can_discover_tools():
    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    headers = {
        "Authorization": f"Bearer {TEST_TOKEN}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:

            initialize_response = await client.post(
                "/mcp",
                headers=headers,
                json=initialize_payload(),
            )

            assert initialize_response.status_code == 200

            session_id = initialize_response.headers.get(
                "mcp-session-id"
            )
            assert session_id is not None

            session_headers = {
                **headers,
                "mcp-session-id": session_id,
            }

            await client.post(
                "/mcp",
                headers=session_headers,
                json={
                    "jsonrpc": "2.0",
                    "method": "notifications/initialized",
                },
            )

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

    assert tools_response.status_code == 200

    data_line = next(
        line.removeprefix("data: ").strip()
        for line in tools_response.text.splitlines()
        if line.startswith("data: ")
    )

    result = json.loads(data_line)["result"]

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
