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

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from apps.pipeline.enrichment.services.content_moderator import ModerationResult
from apps.pipeline.enrichment.services.vision_processor import VisionAnalysisResult
from apps.pipeline.enrichment.services.vision_storage import VisionStorageInput
from apps.pipeline.metrics.cost_calculator import APIProvider


class VisionProcessorProtocol(Protocol):
    """Protocol for vision analysis operations."""

    async def analyze(
        self,
        image_path: str,
        context_doc: str,
        location_hint: str | None = None,
        extra_context: str | None = None,
        existing_event_types: list[str] | None = None,
        max_tokens: int | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> VisionAnalysisResult:
        """
        Run vision analysis on a poster image.

        @param image_path: Path to image (local, GCS, or HTTP URL)
        @param context_doc: Context document for enhanced analysis
        @param location_hint: Location hint for disambiguation
        @param extra_context: Additional context from user
        @param existing_event_types: Existing event types for prompt injection
        @param poster_id: Poster UUID for logging
        @param run_id: Run UUID for logging
        @param stage: Stage name for logging
        @return: VisionAnalysisResult with analysis data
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
        query: str,
        max_results: int = 1,
        *,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
        **_kwargs: Any,
    ) -> list[dict[str, Any]]:
        """
        Search for places using a provider-specific API.

        @param query: Text search query (venue name + optional location)
        @param max_results: Max results to return
        @param poster_id: Poster UUID for cost tracking
        @param run_id: Run UUID for cost tracking
        @param stage: Pipeline stage name
        @return: List of normalized venue result dicts
        """
        ...


class VenueResolverProtocol(Protocol):
    """Protocol for venue resolution operations."""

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

    async def resolve_venue_with_fallback(
        self,
        all_venue_entities: list[dict[str, Any]],
        location_hint: str | None,
        poster_text: str,
        poster_id: str,
        run_id: str,
        stage: str,
    ) -> dict[str, Any] | None:
        """
        Try venue resolution with fallback to alternatives if primary fails.

        @param all_venue_entities: All venue entities from vision extraction
        @param location_hint: Location hint for disambiguation
        @param poster_text: Extracted poster text for validation
        @param poster_id: Poster UUID for logging
        @param run_id: Run UUID for logging
        @param stage: Stage name for logging
        @return: Resolved venue data or None
        """
        ...

    async def store_venue_entity(
        self,
        poster_id: str,
        venue_entity: dict[str, Any],
        venue_data: dict[str, Any] | None,
    ) -> None:
        """
        Store venue as entity for frontend queries.

        @param poster_id: UUID of poster
        @param venue_entity: Venue entity from vision extraction
        @param venue_data: Resolved venue data from Google Places (can be None)
        """
        ...


class VisionStorageProtocol(Protocol):
    """Protocol for vision result storage operations."""

    async def store(self, input_data: VisionStorageInput) -> None:
        """
        Store vision analysis result to database.

        @param input_data: Vision storage input data
        """
        ...

    async def store_and_reject_poster(
        self,
        input_data: VisionStorageInput,
        poster_repo: Any,
    ) -> None:
        """
        Store vision result and mark poster as rejected.

        @param input_data: Vision storage input data (should have is_safe=False)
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
    @param provider_data: Provider-specific data (e.g., Spotify URL, followers, etc.)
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
    - SpotifyEnrichmentProvider: Enriches musical entities with Spotify data
    - BandcampEnrichmentProvider: Enriches musical entities with Bandcamp data (future)
    - SoundCloudEnrichmentProvider: Enriches musical entities with SoundCloud data (future)
    """

    @property
    def provider_name(self) -> str:
        """
        Return the unique identifier for this provider.

        @return: Provider name (e.g., "spotify", "bandcamp")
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

    def get_extractor(self) -> Any | None:
        """
        Get the underlying extractor for this provider (optional).

        This method exists to avoid isinstance() checks when accessing
        provider-specific extractors. Providers that don't have an extractor
        should return None.

        @return: The underlying extractor instance, or None if not applicable
        @rtype: Optional[Any]
        """
        ...


class EnrichmentProviderRegistry:
    """
    Registry for enrichment providers (OCP compliance).

    Allows registration of providers at runtime without modifying
    the DeepEnrichmentProcessor code. New providers can be added
    by simply registering them.

    Usage:
        registry = EnrichmentProviderRegistry()
        registry.register(SpotifyEnrichmentProvider(client_id, client_secret))
        registry.register(BandcampEnrichmentProvider())  # Future provider

        # Get all providers that can handle an entity type
        for provider in registry.get_providers_for("musical_performer"):
            result = await provider.enrich(entity)
    """

    def __init__(self) -> None:
        """Initialize empty provider registry."""
        self._providers: list[EnrichmentProviderProtocol] = []

    def register(self, provider: EnrichmentProviderProtocol) -> None:
        """
        Register an enrichment provider.

        @param provider: Provider instance implementing EnrichmentProviderProtocol
        @type provider: EnrichmentProviderProtocol
        """
        self._providers.append(provider)

    def get_providers_for(self, entity_type: str) -> list[EnrichmentProviderProtocol]:
        """
        Get all providers that can enrich the given entity type.

        @param entity_type: Entity type string
        @type entity_type: str
        @return: List of providers that can handle this entity type
        @rtype: list[EnrichmentProviderProtocol]
        """
        return [p for p in self._providers if p.can_enrich(entity_type)]

    def get_all_providers(self) -> list[EnrichmentProviderProtocol]:
        """
        Get all registered providers.

        @return: List of all registered providers
        @rtype: list[EnrichmentProviderProtocol]
        """
        return list(self._providers)

    def __len__(self) -> int:
        """Return number of registered providers."""
        return len(self._providers)

    def __bool__(self) -> bool:
        """Return True if any providers are registered."""
        return bool(self._providers)
