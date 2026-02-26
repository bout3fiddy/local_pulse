"""Registry for MCP tools and metadata."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from importlib import import_module
from typing import Any

from pydantic import BaseModel

from local_pulse.mcp.tools.schemas import (
    CapabilitiesGetArgs,
    DraftAttachMediaArgs,
    DraftCreateArgs,
    DraftGetArgs,
    DraftListArgs,
    DraftSaveArgs,
    DraftUpdateArgs,
    EventDetailArgs,
    EventSummaryArgs,
    IngestApplyDraftArgs,
    IngestGetDirectivesArgs,
    IngestGetRunStatusArgs,
    IngestValidateApplyRequestArgs,
    IngestValidateVisionResultArgs,
    LinksOpenArgs,
    MediaCommitUploadArgs,
    MediaCreateUploadSessionArgs,
    SearchEventsArgs,
)

ToolHandler = Callable[[BaseModel, "ToolContext"], Awaitable[dict[str, Any]]]


@dataclass(slots=True, frozen=True)
class ToolContext:
    """Execution context passed to tool handlers."""

    authorization: str | None
    principal: Any | None


@dataclass(slots=True, frozen=True)
class ToolDefinition:
    """Tool metadata and handler pointer."""

    name: str
    description: str
    args_model: type[BaseModel]
    requires_write: bool
    handler: ToolHandler

    def schema(self) -> dict[str, Any]:
        """Return MCP tool descriptor."""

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
        description="Return Local Pulse MCP capabilities, tool groups, and auth model.",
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
        description="Start here for ingest directives, quality rubric, and required version.",
        args_model=IngestGetDirectivesArgs,
        requires_write=False,
        handler_module="local_pulse.mcp.services.tool_handlers",
        handler_name="ingest_get_directives_handler",
    ),
    ToolDefinitionSpec(
        name="lp.ingest.validate_vision_result",
        description="Validate caller-supplied vision_result + media provenance against ingest directives.",
        args_model=IngestValidateVisionResultArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers",
        handler_name="ingest_validate_vision_result_handler",
    ),
    ToolDefinitionSpec(
        name="lp.ingest.validate_apply_request",
        description=(
            "Validate lp.ingest.apply_draft Stage 0 payload; directives/prompt receipts are advisory "
            "without creating runs or applying writes."
        ),
        args_model=IngestValidateApplyRequestArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers",
        handler_name="ingest_validate_apply_request_handler",
    ),
    ToolDefinitionSpec(
        name="lp.drafts.list",
        description="List caller-owned drafts with editor URLs.",
        args_model=DraftListArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers_drafts",
        handler_name="drafts_list_handler",
    ),
    ToolDefinitionSpec(
        name="lp.drafts.get",
        description="Read a caller-owned draft with computed review-readiness blockers.",
        args_model=DraftGetArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers_drafts",
        handler_name="drafts_get_handler",
    ),
    ToolDefinitionSpec(
        name="lp.drafts.create_from_input",
        description="Create a caller-owned draft from text input fields.",
        args_model=DraftCreateArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers_drafts",
        handler_name="drafts_create_from_input_handler",
    ),
    ToolDefinitionSpec(
        name="lp.drafts.update",
        description="Update caller-owned draft metadata.",
        args_model=DraftUpdateArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers_drafts",
        handler_name="drafts_update_handler",
    ),
    ToolDefinitionSpec(
        name="lp.media.create_upload_session",
        description="Create a short-lived signed upload session for draft media.",
        args_model=MediaCreateUploadSessionArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers_media",
        handler_name="media_create_upload_session_handler",
    ),
    ToolDefinitionSpec(
        name="lp.media.commit_upload",
        description="Commit an uploaded media session after upload completion.",
        args_model=MediaCommitUploadArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers_media",
        handler_name="media_commit_upload_handler",
    ),
    ToolDefinitionSpec(
        name="lp.drafts.attach_media",
        description="Attach committed media to a caller-owned draft.",
        args_model=DraftAttachMediaArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers_media",
        handler_name="drafts_attach_media_handler",
    ),
    ToolDefinitionSpec(
        name="lp.drafts.save",
        description="Persist caller-owned draft state. Publish is explicitly rejected.",
        args_model=DraftSaveArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers_drafts",
        handler_name="drafts_save_handler",
    ),
    ToolDefinitionSpec(
        name="lp.ingest.apply_draft",
        description=(
            "Run caller Stage 0 handoff through the server ingestion upload pipeline for a draft. "
            "lp.ingest.get_directives is recommended but not required."
        ),
        args_model=IngestApplyDraftArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers",
        handler_name="ingest_apply_draft_handler",
    ),
    ToolDefinitionSpec(
        name="lp.ingest.get_run_status",
        description="Get durable status for a previously created ingest run.",
        args_model=IngestGetRunStatusArgs,
        requires_write=True,
        handler_module="local_pulse.mcp.services.tool_handlers",
        handler_name="ingest_get_run_status_handler",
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


def _load_handler(module_name: str, handler_name: str) -> ToolHandler:
    module = import_module(module_name)
    handler = getattr(module, handler_name)
    return handler


def build_tool_registry() -> dict[str, ToolDefinition]:
    """Build canonical v1 tool registry."""

    definitions = (
        ToolDefinition(
            name=spec.name,
            description=spec.description,
            args_model=spec.args_model,
            requires_write=spec.requires_write,
            handler=_load_handler(spec.handler_module, spec.handler_name),
        )
        for spec in TOOL_DEFINITION_SPECS
    )
    return {definition.name: definition for definition in definitions}
