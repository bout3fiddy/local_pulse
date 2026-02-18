"""Input schemas for MCP tools."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from apps.shared.constants import (
    MAX_EXTRA_CONTEXT_LENGTH,
    MAX_LOCATION_HINT_LENGTH,
    MAX_URL_LENGTH,
)


class BaseToolArgs(BaseModel):
    """Base model for tool arguments."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CapabilitiesGetArgs(BaseToolArgs):
    """No-input args for capabilities tool."""


class SearchEventsArgs(BaseToolArgs):
    """Search events tool args."""

    query: str = Field(default="", max_length=200)
    city: str | None = Field(default=None, min_length=1, max_length=120)
    time_intent: Literal["today", "weekend"] | None = None
    timezone: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=10, ge=1, le=25)
    cursor: int = Field(default=0, ge=0, le=200)

    @field_validator("timezone")
    @classmethod
    def _validate_timezone_requires_intent(cls, value: str | None, info: Any) -> str | None:
        if value and not info.data.get("time_intent"):
            raise ValueError("timezone requires time_intent")
        return value


class EventSummaryArgs(BaseToolArgs):
    """Event summary lookup args."""

    poster_id: str = Field(..., min_length=8, max_length=64)


class EventDetailArgs(BaseToolArgs):
    """Event detail lookup args."""

    poster_id: str = Field(..., min_length=8, max_length=64)
    sections: list[
        Literal["event", "poster", "performers", "venue", "media", "pulse_script", "links"]
    ] = Field(default_factory=lambda: ["event", "links"])


class DraftListArgs(BaseToolArgs):
    """Draft list args."""

    limit: int = Field(default=20, ge=1, le=50)
    cursor: int = Field(default=0, ge=0, le=500)


class DraftCreateArgs(BaseToolArgs):
    """Draft creation args."""

    urls: list[str] = Field(default_factory=list, max_length=20)
    ticket_url: str | None = Field(default=None, max_length=MAX_URL_LENGTH)
    location_hint: str | None = Field(default=None, max_length=MAX_LOCATION_HINT_LENGTH)
    extra_context: str | None = Field(default=None, max_length=MAX_EXTRA_CONTEXT_LENGTH)
    status: Literal["uploading", "processing", "ready", "failed"] = "uploading"
    error_message: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class DraftUpdateArgs(BaseToolArgs):
    """Draft update args."""

    draft_id: str = Field(..., min_length=8, max_length=64)
    urls: list[str] | None = Field(default=None, max_length=20)
    ticket_url: str | None = Field(default=None, max_length=MAX_URL_LENGTH)
    location_hint: str | None = Field(default=None, max_length=MAX_LOCATION_HINT_LENGTH)
    extra_context: str | None = Field(default=None, max_length=MAX_EXTRA_CONTEXT_LENGTH)
    status: Literal["uploading", "processing", "ready", "failed"] | None = None
    error_message: str | None = None
    metadata: dict[str, Any] | None = None


class MediaCreateUploadSessionArgs(BaseToolArgs):
    """Create-upload-session args."""

    draft_id: str = Field(..., min_length=8, max_length=64)
    media_type: Literal["image", "video"]
    filename: str | None = Field(default=None, max_length=200)
    content_type: str = Field(..., min_length=3, max_length=255)
    size_bytes: int = Field(..., ge=1, le=52_428_800)
    checksum_sha256: str | None = Field(default=None, min_length=32, max_length=128)
    sort_order: int = Field(default=0, ge=0)
    is_primary: bool = False


class MediaCommitUploadArgs(BaseToolArgs):
    """Commit-upload args."""

    upload_handle: str = Field(..., min_length=12, max_length=128)
    actual_size_bytes: int | None = Field(default=None, ge=1, le=52_428_800)
    actual_content_type: str | None = Field(default=None, min_length=3, max_length=255)
    checksum_sha256: str | None = Field(default=None, min_length=32, max_length=128)


class DraftAttachMediaArgs(BaseToolArgs):
    """Attach-media args."""

    draft_id: str = Field(..., min_length=8, max_length=64)
    media_handle: str = Field(..., min_length=10, max_length=128)
    sort_order: int | None = Field(default=None, ge=0)
    is_primary: bool | None = None


class DraftSaveArgs(BaseToolArgs):
    """Save draft args."""

    draft_id: str = Field(..., min_length=8, max_length=64)
    status: Literal["uploading", "processing", "ready", "failed"] | None = None
    error_message: str | None = None
    metadata: dict[str, Any] | None = None
    publish: bool = False


class LinksOpenArgs(BaseToolArgs):
    """URL-open helper args."""

    url: str = Field(..., min_length=1, max_length=MAX_URL_LENGTH)
