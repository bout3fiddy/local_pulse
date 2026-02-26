"""Integration tests for MCP draft-save behavior."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_publish_attempt_via_mcp_is_rejected(
    mcp_client: TestClient,
    monkeypatch,
) -> None:
    from local_pulse.public_runtime.database import db as frontend_db
    from local_pulse.mcp.security.tokens import MCPPrincipal
    from local_pulse.mcp.services import tool_executor

    async def fake_authenticate(**_: object) -> MCPPrincipal:
        return MCPPrincipal(
            user_id="00000000-0000-0000-0000-000000000123",
            user_email="owner@example.com",
            token_id="00000000-0000-0000-0000-000000000111",
            scope="write",
        )

    monkeypatch.setattr(frontend_db, "pool", object())
    monkeypatch.setattr(tool_executor, "authenticate_mcp_bearer_token", fake_authenticate)

    response = mcp_client.post(
        "/mcp",
        headers={"Authorization": "Bearer lp_mcp_fake_fake"},
        json={
            "jsonrpc": "2.0",
            "id": 99,
            "method": "tools/call",
            "params": {
                "name": "lp.drafts.save",
                "arguments": {
                    "draft_id": "00000000-0000-0000-0000-000000000555",
                    "publish": True,
                },
            },
        },
    )
    assert response.status_code == 403
    body = response.json()
    assert body["error"]["code"] == -32003
    assert "Publish is not supported via MCP" in body["error"]["message"]
