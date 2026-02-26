"""Unit tests for MCP tool execution orchestration."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from pydantic import BaseModel

from local_pulse.mcp.protocol.errors import MCPError
from local_pulse.mcp.security.tokens import MCPPrincipal
from local_pulse.mcp.tools.registry import ToolContext, ToolDefinition


class _DraftArgs(BaseModel):
    draft_id: str


def _build_principal() -> MCPPrincipal:
    return MCPPrincipal(
        user_id="00000000-0000-0000-0000-000000000123",
        user_email="owner@example.com",
        token_id="00000000-0000-0000-0000-000000000111",
        scope="write",
    )


def _build_definition(
    *,
    requires_write: bool,
    handler: AsyncMock,
) -> ToolDefinition:
    return ToolDefinition(
        name="lp.test.tool",
        description="test tool",
        args_model=_DraftArgs,
        requires_write=requires_write,
        handler=handler,
    )


@pytest.mark.asyncio
async def test_execute_write_tool_logs_attempt_and_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.public_runtime.database import db as frontend_db
    from local_pulse.mcp.services import tool_executor

    monkeypatch.setattr(tool_executor, "build_tool_registry", lambda: {})
    executor = tool_executor.ToolExecutor()

    handler = AsyncMock(return_value={"ok": True})
    definition = _build_definition(requires_write=True, handler=handler)
    monkeypatch.setattr(executor, "get_tool", lambda _name: definition)
    monkeypatch.setattr(frontend_db, "pool", object())

    principal = _build_principal()
    monkeypatch.setattr(
        tool_executor,
        "authenticate_mcp_bearer_token",
        AsyncMock(return_value=principal),
    )

    audit_events: list[dict[str, object]] = []
    monkeypatch.setattr(
        tool_executor,
        "log_write_audit",
        lambda **kwargs: audit_events.append(kwargs),
    )

    result = await executor.execute(
        tool_name="lp.test.tool",
        arguments={"draft_id": "draft-1"},
        authorization="Bearer lp_mcp_fake_fake",
    )

    assert result == {"ok": True}
    assert [event["outcome"] for event in audit_events] == ["attempt", "success"]
    assert audit_events[0]["principal"] == principal
    assert audit_events[0]["object_ref"] == "draft-1"


@pytest.mark.asyncio
async def test_execute_write_tool_logs_error_for_mcp_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.public_runtime.database import db as frontend_db
    from local_pulse.mcp.services import tool_executor

    monkeypatch.setattr(tool_executor, "build_tool_registry", lambda: {})
    executor = tool_executor.ToolExecutor()

    handler = AsyncMock(
        side_effect=MCPError(code=-32003, message="forbidden", http_status=403),
    )
    definition = _build_definition(requires_write=True, handler=handler)
    monkeypatch.setattr(executor, "get_tool", lambda _name: definition)
    monkeypatch.setattr(frontend_db, "pool", object())

    monkeypatch.setattr(
        tool_executor,
        "authenticate_mcp_bearer_token",
        AsyncMock(return_value=_build_principal()),
    )

    audit_events: list[dict[str, object]] = []
    monkeypatch.setattr(
        tool_executor,
        "log_write_audit",
        lambda **kwargs: audit_events.append(kwargs),
    )

    with pytest.raises(MCPError) as error:
        await executor.execute(
            tool_name="lp.test.tool",
            arguments={"draft_id": "draft-2"},
            authorization="Bearer lp_mcp_fake_fake",
        )

    assert error.value.code == -32003
    assert [event["outcome"] for event in audit_events] == ["attempt", "error"]


@pytest.mark.asyncio
async def test_execute_write_tool_wraps_unhandled_error_and_logs_detail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.public_runtime.database import db as frontend_db
    from local_pulse.mcp.services import tool_executor

    monkeypatch.setattr(tool_executor, "build_tool_registry", lambda: {})
    executor = tool_executor.ToolExecutor()

    handler = AsyncMock(side_effect=RuntimeError("boom"))
    definition = _build_definition(requires_write=True, handler=handler)
    monkeypatch.setattr(executor, "get_tool", lambda _name: definition)
    monkeypatch.setattr(frontend_db, "pool", object())

    monkeypatch.setattr(
        tool_executor,
        "authenticate_mcp_bearer_token",
        AsyncMock(return_value=_build_principal()),
    )

    audit_events: list[dict[str, object]] = []
    monkeypatch.setattr(
        tool_executor,
        "log_write_audit",
        lambda **kwargs: audit_events.append(kwargs),
    )

    with pytest.raises(MCPError) as error:
        await executor.execute(
            tool_name="lp.test.tool",
            arguments={"draft_id": "draft-3"},
            authorization="Bearer lp_mcp_fake_fake",
        )

    assert error.value.code == -32603
    assert [event["outcome"] for event in audit_events] == ["attempt", "error"]
    assert audit_events[-1]["detail"] == "unhandled_exception"


@pytest.mark.asyncio
async def test_execute_returns_structured_validation_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.mcp.services import tool_executor

    monkeypatch.setattr(tool_executor, "build_tool_registry", lambda: {})
    executor = tool_executor.ToolExecutor()

    handler = AsyncMock(return_value={"ok": True})
    definition = _build_definition(requires_write=False, handler=handler)
    monkeypatch.setattr(executor, "get_tool", lambda _name: definition)

    with pytest.raises(MCPError) as error:
        await executor.execute(
            tool_name="lp.test.tool",
            arguments={},
            authorization=None,
        )

    assert error.value.code == -32602
    assert error.value.data is not None
    assert error.value.data["tool_name"] == "lp.test.tool"
    validation_errors = error.value.data["validation_errors"]
    assert isinstance(validation_errors, list)
    assert validation_errors[0]["field"] == "draft_id"
    assert validation_errors[0]["code"] == "missing_required_field"
