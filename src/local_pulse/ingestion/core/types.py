"""Shared dataclasses for ingestion pipeline."""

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
