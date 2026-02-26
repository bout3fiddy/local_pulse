"""Security tests for write-tool auth requirements."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_write_tool_requires_auth(
    mcp_client: TestClient,
    monkeypatch,
) -> None:
    from local_pulse.public_runtime.database import db as frontend_db

    monkeypatch.setattr(frontend_db, "pool", object())
    response = mcp_client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "lp.drafts.list", "arguments": {"limit": 5}},
        },
    )
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == -32001
