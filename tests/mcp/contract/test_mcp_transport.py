"""Contract tests for MCP transport envelopes."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _rpc_payload(method: str, params: dict | None = None, *, request_id: int = 1) -> dict:
    payload = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        payload["params"] = params
    return payload


def test_initialize_returns_server_info(mcp_client: TestClient) -> None:
    response = mcp_client.post("/mcp", json=_rpc_payload("initialize"))
    assert response.status_code == 200
    body = response.json()
    assert body["jsonrpc"] == "2.0"
    assert body["result"]["serverInfo"]["name"] == "local-pulse-mcp"
    assert "protocolVersion" in body["result"]


def test_tools_list_includes_v1_tools(mcp_client: TestClient) -> None:
    response = mcp_client.post("/mcp", json=_rpc_payload("tools/list"))
    assert response.status_code == 200
    tools = response.json()["result"]["tools"]
    names = {tool["name"] for tool in tools}
    assert "lp.search.events" in names
    assert "lp.drafts.save" in names


def test_links_open_returns_structured_content(mcp_client: TestClient) -> None:
    response = mcp_client.post(
        "/mcp",
        json=_rpc_payload(
            "tools/call",
            {
                "name": "lp.links.open",
                "arguments": {"url": "/about"},
            },
        ),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["result"]["isError"] is False
    assert body["result"]["structuredContent"]["url"].endswith("/about")


def test_initialized_notification_is_accepted(mcp_client: TestClient) -> None:
    response = mcp_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
    )
    assert response.status_code == 202
    assert response.text == ""


def test_ping_returns_empty_result(mcp_client: TestClient) -> None:
    response = mcp_client.post("/mcp", json=_rpc_payload("ping", request_id=99))
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == 99
    assert body["result"] == {}
