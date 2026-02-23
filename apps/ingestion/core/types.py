"""Shared dataclasses for ingestion pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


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
