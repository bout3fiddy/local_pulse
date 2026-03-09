"""Shared dataclasses for ingestion pipeline."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class IngestionMetadata:
    """Metadata provided by the uploader."""

    user_provided_urls: list[str] | None = None
    location_hint: str | None = None
    venue_place_id: str | None = None
    extra_context: str | None = None
    ticketing_url: str | None = None
    event_title: str | None = None
    event_datetime: datetime | None = None
    venue_name: str | None = None
    venue_city: str | None = None
    uploaded_by: str | None = None


@dataclass(frozen=True)
class ProcessingResult:
    """Result container for Stage 1 processing pipeline."""

    accepted: bool
    poster_id: str | None = None
    poster_url: str | None = None
    is_duplicate: bool = False
    duplicate_similarity: float | None = None
    existing_event_url: str | None = None
    processing_time: float = 0.0
    event_title: str | None = None
    venue_name: str | None = None
    vision_completed: bool = False
    message: str = ""


@dataclass(frozen=True)
class ValidatedMedia:
    """A validated media file ready for processing."""

    media_type: str
    suffix: str
    content: bytes
    sort_order: int
    is_primary: bool


@dataclass(frozen=True)
class UploadCommand:
    """Typed command capturing all inputs for upload orchestration.

    This is the boundary type between HTTP parsing and business logic.
    Framework-agnostic: no FastAPI/UploadFile references.
    """

    primary_media: ValidatedMedia
    additional_media: list[ValidatedMedia] = field(default_factory=list)
    processing_metadata: dict[str, Any] = field(default_factory=dict)
    draft_id: str | None = None
    user_email: str = ""


@dataclass(frozen=True)
class UploadResult:
    """Typed result of upload orchestration.

    Framework-agnostic: maps 1:1 to HTTP response but carries no HTTP concerns.
    """

    success: bool
    accepted: bool
    poster_id: str | None = None
    poster_url: str | None = None
    event_url: str | None = None
    existing_event_url: str | None = None
    event_title: str | None = None
    venue_name: str | None = None
    is_duplicate: bool = False
    duplicate_similarity: float | None = None
    processing_time: float = 0.0
    vision_completed: bool = False
    message: str = ""
