
import json

import httpx
import pytest

from devsecops_mcp.server import mcp
import devsecops_mcp.server as server


TEST_TOKEN = "test-token-" + "a" * 40
LIMITED_TOKEN = "limited-token-" + "b" * 40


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


def extract_jsonrpc_payload(response):
    data_line = next(
        line.removeprefix("data: ").strip()
        for line in response.text.splitlines()
        if line.startswith("data: ")
    )
    return json.loads(data_line)


async def initialize_session(client, token):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    response = await client.post(
        "/mcp",
        headers=headers,
        json=initialize_payload(),
    )

    assert response.status_code == 200

    session_id = response.headers["mcp-session-id"]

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

    return session_headers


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

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            session_headers = await initialize_session(
                client,
                TEST_TOKEN,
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

    result = extract_jsonrpc_payload(tools_response)["result"]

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


async def call_tool_with_test_token(
    client,
    tool_name,
    arguments,
    token=TEST_TOKEN,
):
    session_headers = await initialize_session(client, token)

    response = await client.post(
        "/mcp",
        headers=session_headers,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments,
            },
        },
    )

    return extract_jsonrpc_payload(response)


@pytest.mark.anyio
@pytest.mark.parametrize(
    "tool_name,arguments",
    [
        ("inspect_project", {"project_path": "."}),
        ("security_scan", {"project_path": "."}),
        ("analyze_findings", {"findings": []}),
        (
            "generate_report",
            {
                "project_name": "test-project",
                "findings": [],
            },
        ),
    ],
)
async def test_client_without_required_tool_scope_is_denied(
    tmp_path,
    monkeypatch,
    tool_name,
    arguments,
):
    monkeypatch.setattr(server, "WORKSPACE", tmp_path)
    monkeypatch.chdir(tmp_path)

    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            payload = await call_tool_with_test_token(
                client,
                tool_name,
                arguments,
                token=LIMITED_TOKEN,
            )

    assert (
        "error" in payload
        or payload.get("result", {}).get("isError") is True
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "scope,expected_tool",
    [
        ("project:read", "inspect_project"),
        ("security:scan", "security_scan"),
        ("findings:analyze", "analyze_findings"),
        ("reports:write", "generate_report"),
    ],
)
async def test_client_can_discover_only_authorized_tool(
    scope,
    expected_tool,
):
    scoped_token = f"scoped-{scope}-" + "c" * 40

    server.tokens[scoped_token] = {
        "sub": f"client-{scope}",
        "client_id": f"client-{scope}",
        "scopes": ["mcp:access", scope],
    }

    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            session_headers = await initialize_session(
                client,
                scoped_token,
            )

            response = await client.post(
                "/mcp",
                headers=session_headers,
                json={
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/list",
                    "params": {},
                },
            )

    assert response.status_code == 200

    result = extract_jsonrpc_payload(response)["result"]

    tool_names = {
        tool["name"]
        for tool in result["tools"]
    }

    assert tool_names == {expected_tool}


def register_scoped_token(scope):
    token = f"execution-{scope}-" + "d" * 40

    server.tokens[token] = {
        "sub": f"execution-client-{scope}",
        "client_id": f"execution-client-{scope}",
        "scopes": ["mcp:access", scope],
    }

    return token


@pytest.mark.anyio
async def test_project_read_scope_can_execute_inspect_project(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(server, "WORKSPACE", tmp_path)
    monkeypatch.chdir(tmp_path)

    (tmp_path / "Dockerfile").write_text("FROM python:3.12")

    token = register_scoped_token("project:read")

    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            payload = await call_tool_with_test_token(
                client,
                "inspect_project",
                {"project_path": "."},
                token=token,
            )

    assert "error" not in payload
    assert payload["result"].get("isError") is not True


@pytest.mark.anyio
async def test_project_read_scope_cannot_execute_security_scan(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(server, "WORKSPACE", tmp_path)
    monkeypatch.chdir(tmp_path)

    token = register_scoped_token("project:read")

    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            payload = await call_tool_with_test_token(
                client,
                "security_scan",
                {"project_path": "."},
                token=token,
            )

    assert (
        "error" in payload
        or payload.get("result", {}).get("isError") is True
    )


@pytest.mark.anyio
async def test_reports_write_scope_can_execute_generate_report(
    tmp_path,
    monkeypatch,
):
    monkeypatch.chdir(tmp_path)

    token = register_scoped_token("reports:write")

    app = mcp.http_app()
    transport = httpx.ASGITransport(app=app)

    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            payload = await call_tool_with_test_token(
                client,
                "generate_report",
                {
                    "project_name": "authorization-test",
                    "findings": [],
                },
                token=token,
            )

    assert "error" not in payload
    assert payload["result"].get("isError") is not True

    report_path = tmp_path / "reports" / "security-report.json"
    assert report_path.exists()
