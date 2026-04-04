"""Registry for the public read-only MCP tools."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from importlib import import_module
from typing import Any

from pydantic import BaseModel

from local_pulse.mcp.tools.schemas import (
    EventDetailArgs,
    EventSummaryArgs,
    SearchEventsArgs,
)

ToolHandler = Callable[[BaseModel], Awaitable[dict[str, Any]]]


@dataclass(slots=True, frozen=True)
class ToolDefinition:
    """Tool metadata and handler pointer."""

    name: str
    description: str
    args_model: type[BaseModel]
    handler_module: str
    handler_name: str

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.args_model.model_json_schema(),
        }

    def resolve_handler(self) -> ToolHandler:
        module = import_module(self.handler_module)
        return getattr(module, self.handler_name)


TOOL_DEFINITIONS: tuple[ToolDefinition, ...] = (
    ToolDefinition(
        name="localpulse.search.events",
        description="Search public events and return compact cards with frontend URLs.",
        args_model=SearchEventsArgs,
        handler_module="local_pulse.mcp.services.tool_handlers_events",
        handler_name="search_events_handler",
    ),
    ToolDefinition(
        name="localpulse.events.get_summary",
        description="Fetch a compact summary for a single event by poster id.",
        args_model=EventSummaryArgs,
        handler_module="local_pulse.mcp.services.tool_handlers_events",
        handler_name="events_get_summary_handler",
    ),
    ToolDefinition(
        name="localpulse.events.get_detail",
        description="Fetch sectioned event detail with bounded payloads.",
        args_model=EventDetailArgs,
        handler_module="local_pulse.mcp.services.tool_handlers_events",
        handler_name="events_get_detail_handler",
    ),
)


def build_tool_registry() -> dict[str, ToolDefinition]:
    """Return registry keyed by tool name."""
    return {defn.name: defn for defn in TOOL_DEFINITIONS}
