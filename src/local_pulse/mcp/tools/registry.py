"""Registry for the public read-only MCP tools."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from importlib import import_module
from typing import Any

from pydantic import BaseModel

from local_pulse.mcp.tools.schemas import (
    CapabilitiesGetArgs,
    EventDetailArgs,
    EventSummaryArgs,
    IngestGetDirectivesArgs,
    LinksOpenArgs,
    SearchEventsArgs,
)

ToolHandler = Callable[[BaseModel, "ToolContext"], Awaitable[dict[str, Any]]]


@dataclass(slots=True, frozen=True)
class ToolContext:
    """Execution context passed to tool handlers."""

    authorization: str | None = None
    principal: Any | None = None


@dataclass(slots=True, frozen=True)
class ToolDefinition:
    """Tool metadata and handler pointer."""

    name: str
    description: str
    args_model: type[BaseModel]
    requires_write: bool
    handler: ToolHandler

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.args_model.model_json_schema(),
        }


@dataclass(slots=True, frozen=True)
class ToolDefinitionSpec:
    """Declarative tool definition entry used to build the runtime registry."""

    name: str
    description: str
    args_model: type[BaseModel]
    requires_write: bool
    handler_module: str
    handler_name: str


TOOL_DEFINITION_SPECS: tuple[ToolDefinitionSpec, ...] = (
    ToolDefinitionSpec(
        name="lp.capabilities.get",
        description="Return Local Pulse MCP capabilities, mode, and submission guidance.",
        args_model=CapabilitiesGetArgs,
        requires_write=False,
        handler_module="local_pulse.mcp.services.tool_handlers_capabilities",
        handler_name="capabilities_get_handler",
    ),
    ToolDefinitionSpec(
        name="lp.search.events",
        description="Search public events and return compact cards with frontend URLs.",
        args_model=SearchEventsArgs,
        requires_write=False,
        handler_module="local_pulse.mcp.services.tool_handlers_events",
        handler_name="search_events_handler",
    ),
    ToolDefinitionSpec(
        name="lp.events.get_summary",
        description="Fetch a compact summary for a single event by poster id.",
        args_model=EventSummaryArgs,
        requires_write=False,
        handler_module="local_pulse.mcp.services.tool_handlers_events",
        handler_name="events_get_summary_handler",
    ),
    ToolDefinitionSpec(
        name="lp.events.get_detail",
        description="Fetch sectioned event detail with bounded payloads.",
        args_model=EventDetailArgs,
        requires_write=False,
        handler_module="local_pulse.mcp.services.tool_handlers_events",
        handler_name="events_get_detail_handler",
    ),
    ToolDefinitionSpec(
        name="lp.ingest.get_directives",
        description="Return ingest directives, quality rubric, and CLI submission guidance.",
        args_model=IngestGetDirectivesArgs,
        requires_write=False,
        handler_module="local_pulse.mcp.services.tool_handlers_ingest",
        handler_name="ingest_get_directives_handler",
    ),
    ToolDefinitionSpec(
        name="lp.links.open",
        description="Return a validated user-navigable URL.",
        args_model=LinksOpenArgs,
        requires_write=False,
        handler_module="local_pulse.mcp.services.tool_handlers_links",
        handler_name="links_open_handler",
    ),
)


def _resolve_handler(spec: ToolDefinitionSpec) -> ToolHandler:
    module = import_module(spec.handler_module)
    handler = getattr(module, spec.handler_name)
    return handler


def build_tool_registry() -> dict[str, ToolDefinition]:
    """Return registry keyed by tool name."""

    return {
        spec.name: ToolDefinition(
            name=spec.name,
            description=spec.description,
            args_model=spec.args_model,
            requires_write=spec.requires_write,
            handler=_resolve_handler(spec),
        )
        for spec in TOOL_DEFINITION_SPECS
    }
