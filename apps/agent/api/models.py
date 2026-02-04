"""Pydantic models for agent service API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from apps.shared.url_validator import URLValidationError, validate_url_safe

RunStatus = Literal[
    "queued", "processing", "compiling", "compiled", "failed", "duplicate", "rejected"
]
RunMode = Literal["agentic", "manual"]


def _normalize_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _normalize_list(value: Any) -> list[str] | None:
    if value is None:
        return None
    items = value if isinstance(value, list) else [value]
    cleaned = [str(item).strip() for item in items if str(item).strip()]
    return cleaned or None


def _normalize_url(value: Any) -> str | None:
    text = _normalize_text(value)
    if not text:
        return None
    try:
        return validate_url_safe(text, allow_local_urls=False)
    except URLValidationError:
        return None


def _normalize_url_list(value: Any) -> list[str] | None:
    items = _normalize_list(value)
    if not items:
        return None
    cleaned: list[str] = []
    for item in items:
        normalized = _normalize_url(item)
        if normalized:
            cleaned.append(normalized)
    return cleaned or None


class InstagramMetadata(BaseModel):
    """Normalized metadata payload from the Chrome extension."""

    model_config = ConfigDict(extra="ignore")

    post_url: str | None = None
    account_handle: str | None = None
    account_url: str | None = None
    post_id: str | None = None
    timestamp_iso: str | None = None
    location_name: str | None = None
    location_url: str | None = None
    caption_text: str | None = None
    caption_urls: list[str] | None = None
    hashtags: list[str] | None = None
    mentions: list[str] | None = None
    tagged_accounts: list[str] | None = None

    event_name: str | None = None
    venue_name: str | None = None
    city: str | None = None
    country: str | None = None
    event_date: str | None = None
    artists: list[str] | None = None

    @field_validator(
        "post_url",
        "account_url",
        "location_url",
        mode="before",
    )
    @classmethod
    def _coerce_url(cls, value: Any) -> str | None:
        return _normalize_url(value)

    @field_validator(
        "account_handle",
        "post_id",
        "timestamp_iso",
        "location_name",
        "caption_text",
        "event_name",
        "venue_name",
        "city",
        "country",
        "event_date",
        mode="before",
    )
    @classmethod
    def _coerce_text(cls, value: Any) -> str | None:
        return _normalize_text(value)

    @field_validator(
        "hashtags",
        "mentions",
        "tagged_accounts",
        "artists",
        mode="before",
    )
    @classmethod
    def _coerce_list(cls, value: Any) -> list[str] | None:
        return _normalize_list(value)

    @field_validator("caption_urls", mode="before")
    @classmethod
    def _coerce_caption_urls(cls, value: Any) -> list[str] | None:
        return _normalize_url_list(value)


class AgenticIngestPayload(BaseModel):
    """Validated ingest payload derived from multipart request fields."""

    model_config = ConfigDict(extra="ignore")

    mode: RunMode
    draft_id: str | None = None
    metadata: InstagramMetadata | None = None
    user_provided_urls: list[str] | None = None
    location_hint: str | None = None
    venue_place_id: str | None = None
    extra_context: str | None = None
    ticketing_url: str | None = None
    search_overrides: dict[str, Any] | None = None


class RunStatusResponse(BaseModel):
    run_id: str
    status: RunStatus
    mode: RunMode
    created_at: str
    updated_at: str
    progress: int | None = None
    draft_id: str | None = None
    draft_status: str | None = None
    draft_metadata: dict[str, Any] | None = None
    poster_id: str | None = None
    error_message: str | None = None
    session_id: str | None = None
    ingestion_response: dict[str, Any] | None = None


class IngestResponse(BaseModel):
    run_id: str
    status: RunStatus
    draft_id: str | None = None
    mode: RunMode
    idempotency_hit: bool | None = None


class PrepareResponse(BaseModel):
    run_id: str
    status: RunStatus
    duplicate_of: dict[str, Any] | None = None
    prepared_bundle: dict[str, Any] | None = None
    prepared_bundle_summary: dict[str, Any] | None = None
    staged_media_path: str | None = None
    warnings: list[str] = Field(default_factory=list)
    error_message: str | None = None


class ApplyRequest(BaseModel):
    run_id: str
    prepared_bundle: dict[str, Any]
    final_pulse_script: str | None = None
    final_overrides: dict[str, Any] | None = None
    publish: bool = True
    force_create: bool = False


class ApplyResponse(BaseModel):
    status: Literal["applied", "duplicate_existing", "failed"]
    poster_id: str | None = None
    event_url: str | None = None
    existing_poster_id: str | None = None
    applied_at: str | None = None
    errors: list[str] | None = None
