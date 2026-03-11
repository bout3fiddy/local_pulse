"""Contract tests for MCP transport envelopes."""

from fastapi.testclient import TestClient
import pytest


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


def test_tools_list_includes_exactly_the_public_tools(mcp_client: TestClient) -> None:
    response = mcp_client.post("/mcp", json=_rpc_payload("tools/list"))
    assert response.status_code == 200
    tools = response.json()["result"]["tools"]
    names = {tool["name"] for tool in tools}
    assert names == {
        "lp.capabilities.get",
        "lp.search.events",
        "lp.events.get_summary",
        "lp.events.get_detail",
        "lp.ingest.get_directives",
        "lp.links.open",
    }


def test_removed_write_tools_return_unknown_tool(mcp_client: TestClient) -> None:
    response = mcp_client.post(
        "/mcp",
        json=_rpc_payload(
            "tools/call",
            {
                "name": "lp.ingest.get_run_status",
                "arguments": {"run_id": "00000000-0000-0000-0000-000000000000"},
            },
        ),
    )

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == -32601
    assert body["error"]["message"] == "Unknown tool: lp.ingest.get_run_status"


def test_links_open_returns_structured_content(mcp_client: TestClient) -> None:
    response = mcp_client.post(
        "/mcp",
        json=_rpc_payload(
            "tools/call",
            {
                "name": "lp.links.open",
                "arguments": {"url": "https://localpulse.nl/about"},
            },
        ),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["result"]["isError"] is False
    assert body["result"]["structuredContent"]["url"] == "https://localpulse.nl/about"


def test_invalid_tool_arguments_return_structured_validation_errors(
    mcp_client: TestClient,
) -> None:
    response = mcp_client.post(
        "/mcp",
        json=_rpc_payload(
            "tools/call",
            {
                "name": "lp.links.open",
                "arguments": {},
            },
        ),
    )
    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == -32602
    error_data = body["error"]["data"]
    assert error_data["error_code"] == "invalid_tool_arguments"
    assert error_data["tool_name"] == "lp.links.open"
    assert error_data["validation_errors"]
    assert error_data["validation_errors"][0]["code"] == "missing_required_field"
    assert error_data["validation_errors"][0]["field"] == "url"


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


def test_unhandled_transport_errors_are_not_masked(
    mcp_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _raise_unexpected_error(*args: object, **kwargs: object) -> dict:
        raise RuntimeError("transport boom")

    monkeypatch.setattr("local_pulse.mcp.api.routes.executor.execute", _raise_unexpected_error)

    response = mcp_client.post(
        "/mcp",
        json=_rpc_payload(
            "tools/call",
            {
                "name": "lp.links.open",
                "arguments": {"url": "https://localpulse.nl/about"},
            },
        ),
    )

    assert response.status_code == 500
    assert "jsonrpc" not in response.text.lower()
