"""
Venue Resolution Service - Orchestrates venue resolution and storage.

Purpose:
    Coordinates venue finding, resolution via venue providers, and storage.
    Acts as the main entry point for venue operations.

Responsibilities:
    - Orchestrate venue finding via VenueFinder
    - Resolve venues via Google Places
    - Store venue entities to database
    - Handle caching of venue lookup data

Design Principles:
    - SRP: Orchestration, resolution, and storage (closely coupled operations)
    - DIP: Accepts PlacesExtractor abstraction
    - Composition: Uses VenueFinder and VenueNameNormalizer for delegated work
"""

import logging
from dataclasses import dataclass
from typing import Any

import asyncpg

from local_pulse.pipeline.enrichment.protocols import (
    PlacesExtractorProtocol,
    VenueEntityStoreRequest,
    VenueResolutionRequest,
)
from local_pulse.pipeline.enrichment.repositories.venue_repository import VenueRepository
from local_pulse.pipeline.enrichment.services.venue_finder import VenueFinder
from local_pulse.pipeline.enrichment.services.venue_name_normalizer import VenueNameNormalizer
from local_pulse.pipeline.enrichment.services.venue_provider_policy import (
    VenueProviderIdentityPolicy,
)
from local_pulse.pipeline.enrichment.services.venue_resolution_delegate import (
    VenueResolutionDelegate,
)
from local_pulse.pipeline.enrichment.services.venue_storage_delegate import (
    GENERIC_VENUE_WORDS,
    VENUE_ARTICLES,
    VenueStorageDelegate,
)

logger = logging.getLogger(__name__)


# Constants for venue resolution
DEFAULT_VENUE_CONFIDENCE = 0.9
VENUE_ENTITY_TYPE = "venue"

SQL_DELETE_VENUE_ENTITY_BY_NAME = """
DELETE FROM entities
WHERE poster_id = $1 AND entity_type = $2 AND name = $3
"""

SQL_SELECT_EXISTING_VENUE_ENTITY = """
SELECT entity_id, google_places FROM entities
WHERE poster_id = $1 AND entity_type = $2 AND name = $3
LIMIT 1
"""

SQL_UPDATE_VENUE_ENTITY_WITH_LOOKUP = """
UPDATE entities SET
    confidence = $1,
    google_places = COALESCE($2::jsonb, google_places),
    enriched_at = NOW(),
    updated_at = NOW()
WHERE entity_id = $3
"""

SQL_UPDATE_VENUE_ENTITY_CONFIDENCE_ONLY = """
UPDATE entities SET
    confidence = $1,
    updated_at = NOW()
WHERE entity_id = $2
"""

SQL_INSERT_VENUE_ENTITY = """
INSERT INTO entities (
    poster_id, name, entity_type, confidence,
    google_places, enriched_at
) VALUES ($1, $2, $3, $4, $5, NOW())
"""


@dataclass
class VenueResolutionResult:
    """Result of venue resolution attempt."""

    venue_entity: dict[str, Any] | None
    venue_data: dict[str, Any] | None  # Provider-specific venue data
    source: str  # "vision", "fallback", "cache"


class VenueResolver:
    """
    Service for resolving and storing venue entities.

    Orchestrates the complete venue resolution flow:
    1. Find venue entity (delegated to VenueFinder)
    2. Resolve via venue lookup provider
    3. Store entity to database

    For venue finding and fallback extraction, delegates to VenueFinder.
    For name normalization, delegates to VenueNameNormalizer.
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool | None,
        places_extractor: PlacesExtractorProtocol | None = None,
        repository: VenueRepository | None = None,
        finder: VenueFinder | None = None,
        normalizer: VenueNameNormalizer | None = None,
    ) -> None:
        """
        Initialize venue resolver.

        @param db_pool: Database connection pool
        @param places_extractor: Venue lookup extractor (optional)
        @param finder: VenueFinder instance for venue finding (optional, creates default if not provided)
        @param normalizer: VenueNameNormalizer instance for name normalization (optional, creates default if not provided)
        """
        self._db_pool = db_pool
        self._repository = repository or (VenueRepository(db_pool) if db_pool else None)
        self.places_extractor = places_extractor
        self._finder = finder or VenueFinder()
        self._normalizer = normalizer or VenueNameNormalizer()
        self._provider_policy = VenueProviderIdentityPolicy()
        self._resolution_delegate = VenueResolutionDelegate(provider_policy=self._provider_policy)
        self._storage_delegate = VenueStorageDelegate(
            venue_articles=VENUE_ARTICLES,
            generic_venue_words=GENERIC_VENUE_WORDS,
            provider_policy=self._provider_policy,
        )

    # =========================================================================
    # Database Helper Methods - DRY pattern for DB operations
    # =========================================================================

    async def _execute(
        self,
        query: str,
        *args: Any,
        conn: asyncpg.Connection | None = None,
    ) -> str:
        """
        Execute a query and return status.

        @param query: SQL query with positional parameters
        @param args: Query parameters
        @return: Status string from execute
        """
        if conn is not None:
            return await conn.execute(query, *args)
        if not self._repository:
            raise ValueError("db_pool is required for database operations")
        return await self._repository.execute(query, *args)

    async def _fetch_one(
        self,
        query: str,
        *args: Any,
        conn: asyncpg.Connection | None = None,
    ) -> asyncpg.Record | None:
        """
        Fetch a single row from the database.

        @param query: SQL query with positional parameters
        @param args: Query parameters
        @return: Single record or None
        """
        if conn is not None:
            return await conn.fetchrow(query, *args)
        if not self._repository:
            raise ValueError("db_pool is required for database operations")
        return await self._repository.fetch_one(query, *args)

    # =========================================================================
    # Delegated Methods - Forward to VenueFinder
    # =========================================================================

    def find_venue_entity(
        self,
        entities: list[dict[str, Any]],
        location_hint: str | None = None,
        poster_text: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Find venue entity from extracted entities.

        Delegates to VenueFinder for the actual finding logic.

        @param entities: List of extracted entities
        @param location_hint: User-provided location hint for disambiguation
        @param poster_text: Extracted poster text for validation
        @return: Venue entity dict or None
        """
        return self._finder.find_venue_entity(entities, location_hint, poster_text)

    def extract_venue_from_fallbacks(
        self,
        poster_text: str,
        user_urls: list[str] | None,
        website_url: str | None,
        location_hint: str | None,
    ) -> dict[str, Any] | None:
        """
        Fallback venue extraction when vision analysis doesn't find a venue.

        Delegates to VenueFinder for the actual extraction logic.

        @param poster_text: Extracted poster text
        @param user_urls: List of user-provided URLs
        @param website_url: Website URL to consider for fallback
        @param location_hint: User-provided location hint
        @return: Venue entity dict or None
        """
        return self._finder.extract_venue_from_fallbacks(
            poster_text, user_urls, website_url, location_hint
        )

    # =========================================================================
    # Delegated Methods - Forward to VenueNameNormalizer
    # =========================================================================

    def normalize_venue_name(self, name: str) -> str:
        """
        Normalize venue name for comparison.

        Delegates to VenueNameNormalizer.

        @param name: Raw venue name
        @return: Normalized lowercase venue name
        """
        return self._normalizer.normalize_venue_name(name)

    def extract_city_from_place(self, venue_result: dict[str, Any]) -> str | None:
        """
        Extract city name from venue result (provider-specific).

        Delegates to VenueNameNormalizer.

        @param venue_result: Venue result dict from provider
        @return: City name or None
        """
        return self._normalizer.extract_city_from_place(venue_result)

    # =========================================================================
    # Resolution Methods - Core responsibility
    # =========================================================================

    async def resolve_venue(
        self,
        venue_entity: dict[str, Any],
        location_hint: str | None,
        _poster_text: str = "",  # noqa: ARG002 - Reserved for future city extraction
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> dict[str, Any] | None:
        """
        Resolve venue via provider lookup with dynamic location.

        @param venue_entity: Venue entity from vision extraction
        @param location_hint: Location hint for disambiguation
        @param _poster_text: Reserved for future city context extraction
        @param poster_id: Poster UUID for logging
        @param run_id: Run UUID for logging
        @param stage: Stage name for logging
        @return: Resolved venue data or None
        """
        return await self._resolution_delegate.resolve_venue(
            places_extractor=self.places_extractor,
            venue_entity=venue_entity,
            location_hint=location_hint,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
        )

    async def resolve_venue_with_fallback(
        self,
        request: VenueResolutionRequest,
    ) -> dict[str, Any] | None:
        """
        Try venue resolution with fallback to alternatives if primary fails.

        Sorts venues by importance_score and tries each until one succeeds.

        @param request: Structured venue-resolution workflow request
        @return: Resolved venue data or None
        """
        if not request.all_venue_entities:
            return None

        sorted_venues = self._sort_venue_candidates(request.all_venue_entities)

        logger.info(
            f"   Trying venue resolution for {len(sorted_venues)} venue candidates "
            f"(sorted by importance_score)"
        )

        return await self._resolve_venue_candidates(
            sorted_venues,
            request.location_hint,
            request.poster_text,
            request.poster_id,
            request.run_id,
            request.stage,
        )

    def _sort_venue_candidates(self, venues: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Sort venue candidates by importance score, descending."""
        return self._resolution_delegate.sort_venue_candidates(venues)

    async def _resolve_venue_candidates(
        self,
        sorted_venues: list[dict[str, Any]],
        location_hint: str | None,
        poster_text: str,
        poster_id: str,
        run_id: str,
        stage: str,
    ) -> dict[str, Any] | None:
        return await self._resolution_delegate.resolve_venue_candidates(
            sorted_venues=sorted_venues,
            location_hint=location_hint,
            poster_text=poster_text,
            poster_id=poster_id,
            run_id=run_id,
            stage=stage,
            resolve_venue=self.resolve_venue,
            provider_label=self._get_provider_label(),
        )

    # =========================================================================
    # Storage Methods - Core responsibility
    # =========================================================================

    async def store_venue_entity(
        self,
        request: VenueEntityStoreRequest,
    ) -> None:
        """
        Store venue as entity for frontend queries.

        @param request: Structured venue storage request
        """
        normalized_venue_data, venue_name, venue_data_json = self._prepare_venue_storage(
            request.venue_entity,
            request.venue_data,
        )

        await self._upsert_venue_entity(
            request.poster_id,
            venue_name,
            request.venue_entity,
            venue_data_json,
            normalized_venue_data,
            location_hint=request.location_hint,
            conn=request.conn,
        )

        self._log_venue_storage(venue_name, normalized_venue_data)

    def _prepare_venue_storage(
        self,
        venue_entity: dict[str, Any],
        venue_data: dict[str, Any] | str | None,
    ) -> tuple[dict[str, Any] | None, str, str | None]:
        return self._storage_delegate.prepare_venue_storage(
            venue_entity=venue_entity,
            venue_data=venue_data,
        )

    async def _upsert_venue_entity(
        self,
        poster_id: str,
        venue_name: str,
        venue_entity: dict[str, Any],
        venue_data_json: str | None,
        normalized_venue_data: dict[str, Any] | None,
        *,
        location_hint: str | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        # Clean up existing venue entities before inserting
        await self._delete_existing_venue_entities(
            poster_id,
            venue_name,
            venue_entity,
            normalized_venue_data,
            conn=conn,
        )

        # Check for existing entity and update or insert
        existing = await self._fetch_existing_venue_entity(poster_id, venue_name, conn=conn)

        if existing:
            await self._update_existing_venue_entity(
                existing,
                venue_entity,
                venue_data_json,
                conn=conn,
            )
        else:
            await self._insert_new_venue_entity(
                poster_id,
                venue_name,
                venue_entity,
                venue_data_json,
                venue_data=normalized_venue_data,
                location_hint=location_hint,
                conn=conn,
            )

    def _determine_venue_name(
        self, venue_entity: dict[str, Any], venue_data: dict[str, Any] | None
    ) -> str:
        """Determine the canonical venue name from entity or resolved data."""
        return self._storage_delegate.determine_venue_name(venue_entity, venue_data)

    def _normalize_venue_data(
        self, venue_data: dict[str, Any] | str | None
    ) -> dict[str, Any] | None:
        return self._storage_delegate.normalize_venue_data(venue_data)

    async def _delete_existing_venue_entities(
        self,
        poster_id: str,
        venue_name: str,
        venue_entity: dict[str, Any],
        venue_data: dict[str, Any] | None,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """Delete existing venue entities for this poster to avoid duplicates."""
        await self._delete_venue_entity_by_name(poster_id, venue_name, conn=conn)

        # Also delete by vision name if different from resolved name
        if venue_data and venue_entity["name"] != venue_name:
            await self._delete_venue_entity_by_name(poster_id, venue_entity["name"], conn=conn)

    async def _delete_venue_entity_by_name(
        self,
        poster_id: str,
        venue_name: str,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """Delete a single venue entity row by poster/name pair."""
        await self._execute(
            SQL_DELETE_VENUE_ENTITY_BY_NAME,
            poster_id,
            VENUE_ENTITY_TYPE,
            venue_name,
            conn=conn,
        )

    async def _fetch_existing_venue_entity(
        self,
        poster_id: str,
        venue_name: str,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> asyncpg.Record | None:
        """Fetch existing venue entity for this poster if it exists."""
        return await self._fetch_one(
            SQL_SELECT_EXISTING_VENUE_ENTITY,
            poster_id,
            VENUE_ENTITY_TYPE,
            venue_name,
            conn=conn,
        )

    def _log_venue_storage(self, venue_name: str, venue_data: dict[str, Any] | None) -> None:
        """Log venue storage result."""
        if venue_data:
            provider_label = venue_data.get("provider") or self._get_provider_label()
            logger.info(f"💾 Stored venue entity with {provider_label}: {venue_name}")
        else:
            logger.info(f"💾 Stored venue entity (no venue lookup): {venue_name}")

    async def _update_existing_venue_entity(
        self,
        existing: asyncpg.Record,
        venue_entity: dict[str, Any],
        venue_data_json: str | None,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """Update existing venue entity."""
        statement, parameters = self._build_update_existing_venue_statement(
            existing=existing,
            venue_entity=venue_entity,
            venue_data_json=venue_data_json,
        )
        await self._execute(statement, *parameters, conn=conn)

    def _build_update_existing_venue_statement(
        self,
        *,
        existing: asyncpg.Record,
        venue_entity: dict[str, Any],
        venue_data_json: str | None,
    ) -> tuple[str, tuple[Any, ...]]:
        """Build SQL statement + args for existing venue row mutations."""
        confidence = venue_entity.get("confidence", DEFAULT_VENUE_CONFIDENCE)
        entity_id = existing["entity_id"]
        if venue_data_json or existing["google_places"] is None:
            return (
                SQL_UPDATE_VENUE_ENTITY_WITH_LOOKUP,
                (confidence, venue_data_json, entity_id),
            )

        return (
            SQL_UPDATE_VENUE_ENTITY_CONFIDENCE_ONLY,
            (confidence, entity_id),
        )

    async def _insert_new_venue_entity(
        self,
        poster_id: str,
        venue_name: str,
        venue_entity: dict[str, Any],
        venue_data_json: str | None,
        *,
        venue_data: dict[str, Any] | str | None = None,
        location_hint: str | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """Insert new venue entity with optional cache reuse."""
        # Check for cached venue data from other posters
        final_google_places = await self._get_cached_venue_data(
            venue_name,
            venue_data_json,
            location_hint=location_hint,
            venue_data=venue_data,
            conn=conn,
        )

        await self._execute(
            SQL_INSERT_VENUE_ENTITY,
            poster_id,
            venue_name,
            VENUE_ENTITY_TYPE,
            venue_entity.get("confidence", DEFAULT_VENUE_CONFIDENCE),
            final_google_places,
            conn=conn,
        )

    async def _get_cached_venue_data(
        self,
        venue_name: str,
        venue_data_json: str | None,
        *,
        location_hint: str | None = None,
        venue_data: dict[str, Any] | str | None = None,
        conn: asyncpg.Connection | None = None,
    ) -> str | None:
        """
        Get cached venue data from other posters if available.

        Uses first-word matching for fuzzy venue name matching.
        """
        return await self._storage_delegate.get_cached_venue_data(
            venue_name=venue_name,
            venue_data_json=venue_data_json,
            location_hint=location_hint,
            venue_data=venue_data,
            conn=conn,
            fetch_one=self._fetch_one,
            current_provider=self._get_provider_value(),
        )

    # =========================================================================
    # Helper Methods
    # =========================================================================

    def _get_provider_value(self) -> str | None:
        """Return provider identifier from extractor if available."""
        return self._resolution_delegate.get_provider_value(self.places_extractor)

    def _get_provider_label(self) -> str:
        """Human-readable provider label for logs."""
        return self._resolution_delegate.get_provider_label(self.places_extractor)

    def _get_place_name(self, place: dict[str, Any]) -> str:
        """Extract display name from provider result."""
        return self._resolution_delegate.get_place_name(place)

    def _build_venue_result(
        self, place: dict[str, Any], venue_entity: dict[str, Any]
    ) -> dict[str, Any]:
        """Build venue result dict from provider data."""
        return self._resolution_delegate.build_venue_result(
            place=place,
            venue_entity=venue_entity,
            provider=self._get_provider_value(),
        )
