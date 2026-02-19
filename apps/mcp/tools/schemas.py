"""Input schemas for MCP tools."""

from __future__ import annotations

from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from apps.shared.constants import MAX_EXTRA_CONTEXT_LENGTH, MAX_LOCATION_HINT_LENGTH, MAX_URL_LENGTH
from apps.shared.url_validator import URLValidationError, validate_url_safe

RESEARCH_PAYLOAD_SCHEMA_VERSION = "1.0"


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
    status: Literal["uploading", "processing", "failed"] = "uploading"
    error_message: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class DraftUpdateArgs(BaseToolArgs):
    """Draft update args."""

    draft_id: str = Field(..., min_length=8, max_length=64)
    urls: list[str] | None = Field(default=None, max_length=20)
    ticket_url: str | None = Field(default=None, max_length=MAX_URL_LENGTH)
    location_hint: str | None = Field(default=None, max_length=MAX_LOCATION_HINT_LENGTH)
    extra_context: str | None = Field(default=None, max_length=MAX_EXTRA_CONTEXT_LENGTH)
    status: Literal["uploading", "processing", "failed"] | None = None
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
    status: Literal["uploading", "processing", "failed"] | None = None
    error_message: str | None = None
    metadata: dict[str, Any] | None = None
    publish: bool = False


class LinksOpenArgs(BaseToolArgs):
    """URL-open helper args."""

    url: str = Field(..., min_length=1, max_length=MAX_URL_LENGTH)


class DraftGetArgs(BaseToolArgs):
    """Detailed draft read args."""

    draft_id: str = Field(..., min_length=8, max_length=64)


class IngestGetDirectivesArgs(BaseToolArgs):
    """No-input args for ingest directives tool."""


class VisionMediaProvenanceArgs(BaseToolArgs):
    """Provenance metadata for vision evidence media."""

    source_url: str | None = Field(default=None, max_length=MAX_URL_LENGTH)
    source_domain: str | None = Field(default=None, max_length=255)
    retrieval_method: Literal[
        "direct_image_url",
        "og_image",
        "json_ld_image",
        "linked_asset",
        "adjacent_url_discovery",
        "upload_session",
        "webpage_screenshot",
        "other",
    ] = "other"
    media_handle: str | None = Field(default=None, min_length=10, max_length=128)
    media_type: Literal["image", "video"] | None = None
    is_primary: bool = False
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _require_source(self) -> VisionMediaProvenanceArgs:
        if not self.source_url and not self.media_handle:
            raise ValueError("media_provenance entry requires source_url or media_handle")
        return self

    @field_validator("source_url")
    @classmethod
    def _validate_source_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            return validate_url_safe(value)
        except URLValidationError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("source_domain")
    @classmethod
    def _normalize_domain(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        return normalized or None

    @model_validator(mode="after")
    def _derive_domain(self) -> VisionMediaProvenanceArgs:
        if self.source_domain is None and self.source_url:
            parsed = urlparse(self.source_url)
            host = parsed.netloc.strip().lower()
            self.source_domain = host or None
        return self


class PromptReceiptArgs(BaseToolArgs):
    """Prompt usage receipt sent by caller harness for contract verification."""

    prompt_key: Literal["system", "vision_analysis", "compiler", "verifier"]
    prompt_hash: str = Field(..., min_length=8, max_length=128)
    model: str | None = Field(default=None, max_length=255)


class ResearchSourceArgs(BaseToolArgs):
    """Evidence source extracted by the caller-side agent harness."""

    url: str = Field(..., min_length=1, max_length=MAX_URL_LENGTH)
    source_type: Literal["event", "ticketing", "venue", "organizer", "artist", "other"]
    confidence: float = Field(..., ge=0.0, le=1.0)
    evidence_snippets: list[str] = Field(..., min_length=1, max_length=3)

    @field_validator("url")
    @classmethod
    def _validate_source_url(cls, value: str) -> str:
        try:
            return validate_url_safe(value)
        except URLValidationError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("evidence_snippets")
    @classmethod
    def _validate_snippets(cls, value: list[str]) -> list[str]:
        snippets = [snippet.strip() for snippet in value if snippet and snippet.strip()]
        if not snippets:
            raise ValueError("evidence_snippets must include at least one non-empty snippet")
        return snippets[:3]


class ResearchSelectionArgs(BaseToolArgs):
    """Canonical selection chosen by the caller-side harness."""

    event_page_url: str = Field(..., min_length=1, max_length=MAX_URL_LENGTH)
    ticketing_url: str | None = Field(default=None, max_length=MAX_URL_LENGTH)
    location_hint: str | None = Field(default=None, max_length=MAX_LOCATION_HINT_LENGTH)
    venue_place_id: str | None = Field(default=None, max_length=200)
    extra_context: str | None = Field(default=None, max_length=MAX_EXTRA_CONTEXT_LENGTH)

    @field_validator("event_page_url")
    @classmethod
    def _validate_event_page_url(cls, value: str) -> str:
        try:
            return validate_url_safe(value)
        except URLValidationError as exc:
            raise ValueError(str(exc)) from exc

    @field_validator("ticketing_url")
    @classmethod
    def _validate_ticketing_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            return validate_url_safe(value)
        except URLValidationError as exc:
            raise ValueError(str(exc)) from exc


class ResearchIngestionMetadataArgs(BaseToolArgs):
    """Normalized metadata forwarded into deterministic apply."""

    user_provided_urls: list[str] = Field(default_factory=list, max_length=20)
    ticketing_url: str | None = Field(default=None, max_length=MAX_URL_LENGTH)
    location_hint: str | None = Field(default=None, max_length=MAX_LOCATION_HINT_LENGTH)
    venue_place_id: str | None = Field(default=None, max_length=200)
    extra_context: str | None = Field(default=None, max_length=MAX_EXTRA_CONTEXT_LENGTH)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("user_provided_urls", mode="before")
    @classmethod
    def _normalize_user_urls(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("user_provided_urls must be a list")
        normalized: list[str] = []
        for item in value:
            if not isinstance(item, str):
                continue
            try:
                normalized.append(validate_url_safe(item))
            except URLValidationError as exc:
                raise ValueError(str(exc)) from exc
        return normalized

    @field_validator("ticketing_url")
    @classmethod
    def _normalize_ticketing_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            return validate_url_safe(value)
        except URLValidationError as exc:
            raise ValueError(str(exc)) from exc


class ResearchPayloadArgs(BaseToolArgs):
    """Required research payload for deterministic server apply."""

    schema_version: str = Field(
        default=RESEARCH_PAYLOAD_SCHEMA_VERSION, min_length=1, max_length=16
    )
    sources: list[ResearchSourceArgs] = Field(..., min_length=1, max_length=25)
    selection: ResearchSelectionArgs
    ingestion_metadata: ResearchIngestionMetadataArgs

    @field_validator("schema_version")
    @classmethod
    def _validate_schema_version(cls, value: str) -> str:
        normalized = value.strip()
        if normalized != RESEARCH_PAYLOAD_SCHEMA_VERSION:
            raise ValueError(f"schema_version must be {RESEARCH_PAYLOAD_SCHEMA_VERSION}")
        return normalized

    @field_validator("sources")
    @classmethod
    def _require_event_source(cls, value: list[ResearchSourceArgs]) -> list[ResearchSourceArgs]:
        if not any(source.source_type == "event" for source in value):
            raise ValueError("sources must include at least one event source")
        return value


class IngestAgentArtifactsArgs(BaseToolArgs):
    """Caller-supplied deterministic artifacts for apply-only ingest."""

    compiled_pulse_script: str = Field(..., min_length=1, max_length=120_000)
    embedding_vector: list[float] = Field(..., min_length=1, max_length=8192)
    vision_result: dict[str, Any] = Field(default_factory=dict)
    vision_media_provenance: list[VisionMediaProvenanceArgs] = Field(
        default_factory=list, max_length=100
    )
    vision_model: str | None = Field(default=None, max_length=255)
    embedding_model: str | None = Field(default=None, max_length=255)
    text_hash: str | None = Field(default=None, min_length=8, max_length=128)
    similarity_matches: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    context_document_stage2: str | None = Field(default=None, max_length=200_000)
    context_document_final: str | None = Field(default=None, max_length=200_000)
    venue_entity: dict[str, Any] | None = None
    venue_data: dict[str, Any] | None = None
    enriched_entities: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    search_blob: dict[str, Any] | None = None


class IngestGenerateEmbeddingArgs(BaseToolArgs):
    """Generate MobileNet embeddings for a draft's primary media."""

    draft_id: str = Field(..., min_length=8, max_length=64)
    min_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    top_n: int | None = Field(default=None, ge=1, le=50)


class IngestValidateVisionResultArgs(BaseToolArgs):
    """Validate caller-supplied vision output against MCP ingest contract."""

    draft_id: str = Field(..., min_length=8, max_length=64)
    directives_version: str = Field(..., min_length=1, max_length=64)
    vision_result: dict[str, Any] = Field(default_factory=dict)
    media_provenance: list[VisionMediaProvenanceArgs] = Field(..., min_length=1, max_length=100)
    strict_mode: bool = True


class IngestApplyDraftArgs(BaseToolArgs):
    """Run deterministic apply for a caller-owned draft."""

    draft_id: str = Field(..., min_length=8, max_length=64)
    research_payload: ResearchPayloadArgs
    directives_version: str | None = Field(default=None, min_length=1, max_length=64)
    prompt_receipts: list[PromptReceiptArgs] = Field(default_factory=list, max_length=16)
    agent_artifacts: IngestAgentArtifactsArgs | None = None
    force_create: bool = False
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=200)


class IngestValidateApplyRequestArgs(IngestApplyDraftArgs):
    """Validate apply_draft request contract without creating ingest runs."""


class IngestGetRunStatusArgs(BaseToolArgs):
    """Read status of a previously created ingest run."""

    run_id: str = Field(..., min_length=8, max_length=64)
