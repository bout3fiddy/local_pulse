"""Unit tests for MCP tool execution orchestration."""

from unittest.mock import AsyncMock

import pytest
from pydantic import BaseModel

from local_pulse.mcp.protocol.errors import MCPError
from local_pulse.mcp.tools.registry import ToolDefinition


class _DraftArgs(BaseModel):
    draft_id: str


def _build_definition(handler: AsyncMock) -> ToolDefinition:
    return ToolDefinition(
        name="localpulse.test.tool",
        description="test tool",
        args_model=_DraftArgs,
        handler=handler,
    )


@pytest.mark.asyncio
async def test_execute_public_tool_returns_handler_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.mcp.services import tool_executor

    monkeypatch.setattr(tool_executor, "build_tool_registry", lambda: {})
    executor = tool_executor.ToolExecutor()

    handler = AsyncMock(return_value={"ok": True})
    definition = _build_definition(handler)
    monkeypatch.setattr(executor, "get_tool", lambda _name: definition)

    result = await executor.execute(
        tool_name="localpulse.test.tool",
        arguments={"draft_id": "draft-1"},
    )

    assert result == {"ok": True}
    handler.assert_awaited_once()


@pytest.mark.asyncio
async def test_execute_wraps_unhandled_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.mcp.services import tool_executor

    monkeypatch.setattr(tool_executor, "build_tool_registry", lambda: {})
    executor = tool_executor.ToolExecutor()

    handler = AsyncMock(side_effect=RuntimeError("boom"))
    definition = _build_definition(handler)
    monkeypatch.setattr(executor, "get_tool", lambda _name: definition)

    with pytest.raises(MCPError) as error:
        await executor.execute(
            tool_name="localpulse.test.tool",
            arguments={"draft_id": "draft-3"},
        )

    assert error.value.code == -32603
    assert error.value.message == "Internal server error"


@pytest.mark.asyncio
async def test_execute_returns_structured_validation_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from local_pulse.mcp.services import tool_executor

    monkeypatch.setattr(tool_executor, "build_tool_registry", lambda: {})
    executor = tool_executor.ToolExecutor()

    handler = AsyncMock(return_value={"ok": True})
    definition = _build_definition(handler)
    monkeypatch.setattr(executor, "get_tool", lambda _name: definition)

    with pytest.raises(MCPError) as error:
        await executor.execute(
            tool_name="localpulse.test.tool",
            arguments={},
        )

    assert error.value.code == -32602
    assert error.value.data is not None
    assert error.value.data["tool_name"] == "localpulse.test.tool"
    validation_errors = error.value.data["validation_errors"]
    assert isinstance(validation_errors, list)
    assert validation_errors[0]["field"] == "draft_id"
    assert validation_errors[0]["code"] == "missing_required_field"
