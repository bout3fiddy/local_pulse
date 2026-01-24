from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class VenueData(BaseModel):
    """Normalized venue data stored on posters.venue_data."""

    model_config = ConfigDict(extra="allow")

    name: str | None = None
    address: str | None = None
    place_id: str | None = None
    google_maps_uri: str | None = None
    provider: str | None = None


class PosterPatch(BaseModel):
    """Partial update to posters.* fields."""

    model_config = ConfigDict(extra="forbid")

    # External URLs / web content
    website_url: str | None = None
    website_source: str | None = None
    website_content: str | None = None

    # User/admin-provided extra URLs
    user_provided_url: str | None = None
    user_provided_urls: list[str] | None = None

    # Location & context
    location_hint: str | None = None
    extra_context: str | None = None

    # Event URLs
    ticketing_url: str | None = None

    # Region routing
    region: str | None = None

    # Venue data
    venue_data: VenueData | dict[str, Any] | None = None

    # Ownership / visibility
    uploaded_by: str | None = None
    published: bool | None = None

    # Debug / bookkeeping
    enrichment_providers: list[str] | None = None


class VisionPatch(BaseModel):
    """Payload for vision_analysis table."""

    model_config = ConfigDict(extra="forbid")

    vision_model: str | None = None
    vision_result: dict[str, Any] = Field(default_factory=dict)

    # Context doc used for compilation
    context_document: str | None = None

    # Extraction artifacts (optional)
    extracted_events: list[dict[str, Any]] | None = None
    extracted_entities: list[dict[str, Any]] | None = None

    # Moderation / safety
    is_safe: bool | None = None
    rejection_reason: str | None = None
    rejection_details: dict[str, Any] | None = None

    # Timing
    processing_time: float | None = None


class CompiledPatch(BaseModel):
    """Compiled pulse script + search blob."""

    model_config = ConfigDict(extra="forbid")

    compiled_pulse_script: str
    # Optional: if omitted, gateway can derive it from compiled_pulse_script.
    search_blob: dict[str, Any] | None = None

    # Optional: override region for search_blob extraction.
    region: str | None = None

    # Optional: explicitly set published flag.
    published: bool | None = None


class AgenticPacket(BaseModel):
    """Single idempotent payload the agent can apply to the DB."""

    model_config = ConfigDict(extra="forbid")

    poster_id: str

    # Who is applying this packet (should be the admin email so they can edit in prod)
    actor_email: str | None = None

    # Deterministic, partial updates
    poster: PosterPatch | None = None
    vision: VisionPatch | None = None

    # Enrichment payloads
    events: list[dict[str, Any]] | None = None
    entities: list[dict[str, Any]] | None = None

    compiled: CompiledPatch | None = None

    # Control flags
    mode: Literal["merge", "overwrite"] = "merge"
    replace_events: bool = True
    replace_entities: bool = True

    # Optional metadata for local run tracking
    run_id: str | None = None
    notes: str | None = None


class ValidatePulseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pulse_script: str
    region: str | None = None


class ValidatePulseResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    valid: bool
    errors: list[str] = Field(default_factory=list)
    sanitized_script: str | None = None
    search_blob: dict[str, Any] | None = None


class ScrapeUrlResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    excerpt: str
    extraction: dict[str, Any]


class CreatePosterResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    poster_id: str | None = None
    duplicate: bool = False

    # When duplicate=True
    existing_poster_id: str | None = None
    similarity: float | None = None

    # Storage
    poster_url: str | None = None

    # Website URL (legacy qr_url field)
    qr_url: str | None = None

    # Similar posters
    similar_posters: list[dict[str, Any]] | None = None

    # Convenience
    status: str | None = None


class PosterBundle(BaseModel):
    """Convenience dump for debugging/resume."""

    model_config = ConfigDict(extra="forbid")

    poster: dict[str, Any]
    poster_media: list[dict[str, Any]]
    vision_analysis: dict[str, Any] | None
    events: list[dict[str, Any]]
    entities: list[dict[str, Any]]
