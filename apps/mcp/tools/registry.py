"""Registry for MCP tools and metadata."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from apps.mcp.tools.schemas import (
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
    IngestGenerateEmbeddingArgs,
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


def build_tool_registry() -> dict[str, ToolDefinition]:
    """Build canonical v1 tool registry."""

    from apps.mcp.services.tool_handlers_capabilities import capabilities_get_handler
    from apps.mcp.services.tool_handlers_drafts import (
        drafts_create_from_input_handler,
        drafts_get_handler,
        drafts_list_handler,
        drafts_save_handler,
        drafts_update_handler,
    )
    from apps.mcp.services.tool_handlers_events import (
        events_get_detail_handler,
        events_get_summary_handler,
        search_events_handler,
    )
    from apps.mcp.services.tool_handlers_ingest import (
        ingest_apply_draft_handler,
        ingest_generate_embedding_handler,
        ingest_get_directives_handler,
        ingest_get_run_status_handler,
        ingest_validate_apply_request_handler,
        ingest_validate_vision_result_handler,
    )
    from apps.mcp.services.tool_handlers_links import links_open_handler
    from apps.mcp.services.tool_handlers_media import (
        drafts_attach_media_handler,
        media_commit_upload_handler,
        media_create_upload_session_handler,
    )

    definitions = (
        ToolDefinition(
            name="lp.capabilities.get",
            description="Return Local Pulse MCP capabilities, tool groups, and auth model.",
            args_model=CapabilitiesGetArgs,
            requires_write=False,
            handler=capabilities_get_handler,
        ),
        ToolDefinition(
            name="lp.search.events",
            description="Search public events and return compact cards with frontend URLs.",
            args_model=SearchEventsArgs,
            requires_write=False,
            handler=search_events_handler,
        ),
        ToolDefinition(
            name="lp.events.get_summary",
            description="Fetch a compact summary for a single event by poster id.",
            args_model=EventSummaryArgs,
            requires_write=False,
            handler=events_get_summary_handler,
        ),
        ToolDefinition(
            name="lp.events.get_detail",
            description="Fetch sectioned event detail with bounded payloads.",
            args_model=EventDetailArgs,
            requires_write=False,
            handler=events_get_detail_handler,
        ),
        ToolDefinition(
            name="lp.ingest.get_directives",
            description="Start here for ingest directives, quality rubric, and required version.",
            args_model=IngestGetDirectivesArgs,
            requires_write=False,
            handler=ingest_get_directives_handler,
        ),
        ToolDefinition(
            name="lp.ingest.generate_embedding",
            description=(
                "Generate a MobileNetV3 embedding from draft primary media using model service."
            ),
            args_model=IngestGenerateEmbeddingArgs,
            requires_write=True,
            handler=ingest_generate_embedding_handler,
        ),
        ToolDefinition(
            name="lp.ingest.validate_vision_result",
            description=(
                "Validate caller-supplied vision_result + media provenance against ingest directives."
            ),
            args_model=IngestValidateVisionResultArgs,
            requires_write=True,
            handler=ingest_validate_vision_result_handler,
        ),
        ToolDefinition(
            name="lp.ingest.validate_apply_request",
            description=(
                "Validate lp.ingest.apply_draft Stage 0 payload; directives/prompt receipts are advisory "
                "without creating runs or applying writes."
            ),
            args_model=IngestValidateApplyRequestArgs,
            requires_write=True,
            handler=ingest_validate_apply_request_handler,
        ),
        ToolDefinition(
            name="lp.drafts.list",
            description="List caller-owned drafts with editor URLs.",
            args_model=DraftListArgs,
            requires_write=True,
            handler=drafts_list_handler,
        ),
        ToolDefinition(
            name="lp.drafts.get",
            description="Read a caller-owned draft with computed review-readiness blockers.",
            args_model=DraftGetArgs,
            requires_write=True,
            handler=drafts_get_handler,
        ),
        ToolDefinition(
            name="lp.drafts.create_from_input",
            description="Create a caller-owned draft from text input fields.",
            args_model=DraftCreateArgs,
            requires_write=True,
            handler=drafts_create_from_input_handler,
        ),
        ToolDefinition(
            name="lp.drafts.update",
            description="Update caller-owned draft metadata.",
            args_model=DraftUpdateArgs,
            requires_write=True,
            handler=drafts_update_handler,
        ),
        ToolDefinition(
            name="lp.media.create_upload_session",
            description="Create a short-lived signed upload session for draft media.",
            args_model=MediaCreateUploadSessionArgs,
            requires_write=True,
            handler=media_create_upload_session_handler,
        ),
        ToolDefinition(
            name="lp.media.commit_upload",
            description="Commit an uploaded media session after upload completion.",
            args_model=MediaCommitUploadArgs,
            requires_write=True,
            handler=media_commit_upload_handler,
        ),
        ToolDefinition(
            name="lp.drafts.attach_media",
            description="Attach committed media to a caller-owned draft.",
            args_model=DraftAttachMediaArgs,
            requires_write=True,
            handler=drafts_attach_media_handler,
        ),
        ToolDefinition(
            name="lp.drafts.save",
            description="Persist caller-owned draft state. Publish is explicitly rejected.",
            args_model=DraftSaveArgs,
            requires_write=True,
            handler=drafts_save_handler,
        ),
        ToolDefinition(
            name="lp.ingest.apply_draft",
            description=(
                "Run caller Stage 0 handoff through the server ingestion upload pipeline for a draft. "
                "lp.ingest.get_directives is recommended but not required."
            ),
            args_model=IngestApplyDraftArgs,
            requires_write=True,
            handler=ingest_apply_draft_handler,
        ),
        ToolDefinition(
            name="lp.ingest.get_run_status",
            description="Get durable status for a previously created ingest run.",
            args_model=IngestGetRunStatusArgs,
            requires_write=True,
            handler=ingest_get_run_status_handler,
        ),
        ToolDefinition(
            name="lp.links.open",
            description="Return a validated user-navigable URL.",
            args_model=LinksOpenArgs,
            requires_write=False,
            handler=links_open_handler,
        ),
    )
    return {definition.name: definition for definition in definitions}
