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
    DraftListArgs,
    DraftSaveArgs,
    DraftUpdateArgs,
    EventDetailArgs,
    EventSummaryArgs,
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

    from apps.mcp.services.tool_handlers import (
        capabilities_get_handler,
        drafts_attach_media_handler,
        drafts_create_from_input_handler,
        drafts_list_handler,
        drafts_save_handler,
        drafts_update_handler,
        events_get_detail_handler,
        events_get_summary_handler,
        links_open_handler,
        media_commit_upload_handler,
        media_create_upload_session_handler,
        search_events_handler,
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
            name="lp.drafts.list",
            description="List caller-owned drafts with editor URLs.",
            args_model=DraftListArgs,
            requires_write=True,
            handler=drafts_list_handler,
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
            name="lp.links.open",
            description="Return a validated user-navigable URL.",
            args_model=LinksOpenArgs,
            requires_write=False,
            handler=links_open_handler,
        ),
    )
    return {definition.name: definition for definition in definitions}
