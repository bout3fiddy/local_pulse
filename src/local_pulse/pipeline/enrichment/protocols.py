"""
Protocol definitions for enrichment services.

Purpose:
    Define abstract interfaces (Protocols) for enrichment service dependencies.
    Enables dependency injection and testability following DIP (Dependency Inversion Principle).

Design Principles:
    - DIP: High-level modules depend on abstractions, not concretions
    - ISP: Small, focused interfaces for each service
    - OCP: New implementations can be added without modifying existing code
"""

from dataclasses import dataclass
from typing import Any, Protocol

from local_pulse.pipeline.enrichment.services.content_moderator import ModerationResult
from local_pulse.pipeline.enrichment.services.organizer_agent_processor import (
    OrganizerAgentContext,
    OrganizerAgentResult,
)
from local_pulse.pipeline.enrichment.services.organizer_agent_storage import (
    OrganizerAgentStorageInput,
)
from local_pulse.pipeline.metrics.cost_calculator_core import APIProvider


@dataclass(frozen=True)
class PlacesSearchRequest:
    """Request object for provider place search operations."""

    query: str
    max_results: int = 1
    poster_id: str | None = None
    run_id: str | None = None
    stage: str | None = None


@dataclass(frozen=True)
class VenueEntityStoreRequest:
    """Request object for venue-entity storage operations."""

    poster_id: str
    venue_entity: dict[str, Any]
    venue_data: dict[str, Any] | str | None
    location_hint: str | None = None
    conn: Any | None = None


class OrganizerAgentProcessorProtocol(Protocol):
    """Protocol for organizer agent analysis operations."""

    async def analyze(
        self,
        image_path: str,
        context_doc: str,
        context: OrganizerAgentContext | None = None,
    ) -> OrganizerAgentResult:
        """
        Run organizer agent analysis on a poster image.

        @param image_path: Path to image (local, GCS, or HTTP URL)
        @param context_doc: Context document for enhanced analysis
        @param context: Optional structured analysis context
        @return: OrganizerAgentResult with analysis data
        """
        ...


class ContentModeratorProtocol(Protocol):
    """Protocol for content moderation operations."""

    def check(self, vision_result: dict[str, Any]) -> ModerationResult:
        """
        Check content moderation for a vision result.

        @param vision_result: Vision analysis result from LLM
        @return: ModerationResult with safety status and rejection details
        """
        ...


class PlacesExtractorProtocol(Protocol):
    """Protocol for venue lookup extractors (Google Places)."""

    provider: APIProvider

    async def search_places(
        self,
        request: PlacesSearchRequest,
    ) -> list[dict[str, Any]]:
        """
        Search for places using a provider-specific API.

        @param request: Structured places search request object
        @return: List of normalized venue result dicts
        """
        ...


class VenueResolverProtocol(Protocol):
    """Protocol for venue resolution: discovery, storage, and optional places lookup."""

    places_extractor: PlacesExtractorProtocol | None

    def find_venue_entity(
        self,
        entities: list[dict[str, Any]],
        location_hint: str | None = None,
        poster_text: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Find venue entity from extracted entities.

        @param entities: List of extracted entities
        @param location_hint: User-provided location hint for disambiguation
        @param poster_text: Extracted poster text for validation
        @return: Venue entity dict or None
        """
        ...

    def extract_venue_from_fallbacks(
        self,
        poster_text: str,
        user_urls: list[str] | None,
        website_url: str | None,
        location_hint: str | None,
    ) -> dict[str, Any] | None:
        """
        Fallback venue extraction when vision analysis doesn't find a venue.

        @param poster_text: Extracted poster text
        @param user_urls: List of user-provided URLs
        @param website_url: Website URL to consider for fallback
        @param location_hint: User-provided location hint
        @return: Venue entity dict or None
        """
        ...

    async def store_venue_entity(
        self,
        request: VenueEntityStoreRequest,
    ) -> None:
        """
        Store venue as entity for frontend queries.

        @param request: Structured venue storage request
        """
        ...


class OrganizerAgentStorageProtocol(Protocol):
    """Protocol for organizer agent result storage operations."""

    async def store(self, input_data: OrganizerAgentStorageInput) -> None:
        """
        Store organizer agent analysis result to database.

        @param input_data: Organizer agent storage input data
        """
        ...

    async def store_and_reject_poster(
        self,
        input_data: OrganizerAgentStorageInput,
        poster_repo: Any,
    ) -> None:
        """
        Store organizer agent result and mark poster as rejected.

        @param input_data: Organizer agent storage input data (should have is_safe=False)
        @param poster_repo: Poster repository for status update
        """
        ...

    async def register_event_type(self, event_type: str) -> None:
        """
        Register a new event type or increment usage count for existing type.

        @param event_type: Event type string to register
        """
        ...

    async def get_existing_event_types(self) -> list[str]:
        """
        Fetch all unique event types from vision_analysis table.

        @return: List of existing event type strings
        """
        ...


# =============================================================================
# Enrichment Provider Protocols (DIP + OCP for Stage 3 Deep Enrichment)
# =============================================================================


@dataclass
class EnrichmentData:
    """
    Result container for entity enrichment from a provider.

    @param description: Text description of the entity
    @param provider_data: Provider-specific data (e.g., SoundCloud URL, followers, etc.)
    @param provider_name: Name of the provider that produced this data
    """

    description: str
    provider_data: dict[str, Any]
    provider_name: str


class EnrichmentProviderProtocol(Protocol):
    """
    Protocol for entity enrichment providers (DIP + OCP).

    Each provider implements this interface to enrich entities with external data.
    New providers can be added without modifying existing code (OCP).
    High-level modules depend on this abstraction, not concrete implementations (DIP).

    Example implementations:
    - SoundCloudEnrichmentProvider: Enriches musical entities with SoundCloud data
    - BandcampEnrichmentProvider: Enriches musical entities with Bandcamp data (future)
    - WebsiteMetadataEnrichmentProvider: Enriches entities with canonical website metadata
    """

    @property
    def provider_name(self) -> str:
        """
        Return the unique identifier for this provider.

        @return: Provider name (e.g., "soundcloud", "bandcamp")
        @rtype: str
        """
        ...

    def can_enrich(self, entity_type: str) -> bool:
        """
        Check if this provider can enrich the given entity type.

        @param entity_type: Normalized entity type string
        @type entity_type: str
        @return: True if provider can enrich this entity type
        @rtype: bool
        """
        ...

    async def enrich(
        self,
        entity: dict[str, Any],
        *,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> EnrichmentData | None:
        """
        Enrich an entity with data from this provider.

        @param entity: Entity to enrich (must have 'name' and 'entity_type')
        @type entity: dict[str, Any]
        @param poster_id: Poster ID for cost tracking
        @type poster_id: Optional[str]
        @param run_id: Run ID for cost tracking
        @type run_id: Optional[str]
        @param stage: Processing stage for cost tracking
        @type stage: Optional[str]
        @return: EnrichmentData with provider results, or None if no match found
        @rtype: Optional[EnrichmentData]
        """
        ...


# Backward-compatible re-export so existing ``from protocols import
# EnrichmentProviderRegistry`` keeps working during migration.
from local_pulse.pipeline.enrichment.provider_registry import (  # noqa: E402
    EnrichmentProviderRegistry as EnrichmentProviderRegistry,
)
