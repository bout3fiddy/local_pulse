"""Resolution-focused helpers for VenueResolver."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from apps.pipeline.enrichment.protocols import PlacesExtractorProtocol
from apps.pipeline.venues.venue_data_builder import build_venue_data

logger = logging.getLogger(__name__)

ResolveVenueCallable = Callable[
    [dict[str, Any], str | None, str, str, str, str],
    Awaitable[dict[str, Any] | None],
]


@dataclass(frozen=True)
class VenueResolutionDelegate:
    """Encapsulates provider resolution and provider metadata logic."""

    def sort_venue_candidates(self, venues: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(venues, key=lambda e: e.get("importance_score", 0), reverse=True)

    async def resolve_venue(
        self,
        *,
        places_extractor: PlacesExtractorProtocol | None,
        venue_entity: dict[str, Any],
        location_hint: str | None,
        poster_id: str | None,
        run_id: str | None,
        stage: str | None,
    ) -> dict[str, Any] | None:
        if not places_extractor:
            return None

        query = venue_entity["name"]
        if location_hint:
            query = f"{venue_entity['name']} {location_hint}"
            logger.debug(f"   Using location context in query: {location_hint}")

        try:
            results = await places_extractor.search_places(
                query,
                max_results=1,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            )
            if results and len(results) > 0:
                place = results[0]
                place_name = self.get_place_name(place)
                provider_label = self.get_provider_label(places_extractor)
                logger.info(
                    f"✅ Venue resolved via {provider_label}: '{venue_entity['name']}' → '{place_name}'"
                )
                return self.build_venue_result(
                    place=place,
                    venue_entity=venue_entity,
                    provider=self.get_provider_value(places_extractor),
                )
        except Exception as exc:
            logger.warning(f"⚠️  Venue resolution failed for '{venue_entity['name']}': {exc}")

        return None

    async def resolve_venue_candidates(
        self,
        *,
        sorted_venues: list[dict[str, Any]],
        location_hint: str | None,
        poster_text: str,
        poster_id: str,
        run_id: str,
        stage: str,
        resolve_venue: ResolveVenueCallable,
        provider_label: str,
    ) -> dict[str, Any] | None:
        failure_reasons: list[str] = []
        total_candidates = len(sorted_venues)

        for i, venue_entity in enumerate(sorted_venues, 1):
            venue_name = venue_entity.get("name", "Unknown")
            importance_score = venue_entity.get("importance_score", 0)
            logger.info(
                f"   [{i}/{total_candidates}] Trying venue: {venue_name} "
                f"(importance_score: {importance_score:.2f})"
            )

            venue_data = await resolve_venue(
                venue_entity, location_hint, poster_text, poster_id, run_id, stage
            )

            if venue_data:
                logger.info(f"   ✅ Venue '{venue_name}' resolved successfully")
                return venue_data

            failure_reasons.append(
                f"'{venue_name}' resolution failed (no results from {provider_label})"
            )
            logger.warning(f"   ⚠️  Venue '{venue_name}' resolution failed, trying next candidate")

        failure_summary = "; ".join(failure_reasons) if failure_reasons else "unknown reasons"
        logger.warning(
            f"   ⚠️  All {total_candidates} venue candidate(s) failed resolution. "
            f"Reasons: {failure_summary}. "
            f"Location hint: {location_hint or 'none'}."
        )
        return None

    def get_provider_value(self, places_extractor: PlacesExtractorProtocol | None) -> str | None:
        if not places_extractor:
            return None
        provider = getattr(places_extractor, "provider", None)
        if provider is None:
            return None
        if isinstance(provider, str):
            return provider
        return getattr(provider, "value", None) or str(provider)

    def get_provider_label(self, places_extractor: PlacesExtractorProtocol | None) -> str:
        return self.get_provider_value(places_extractor) or "venue lookup"

    def cached_provider_matches(
        self,
        *,
        cached_data: dict[str, Any],
        places_extractor: PlacesExtractorProtocol | None,
    ) -> bool:
        current_provider = self.get_provider_value(places_extractor)
        if not current_provider:
            return True
        cached_provider = cached_data.get("provider")
        if cached_provider:
            return cached_provider == current_provider
        return current_provider == "google_places"

    def get_place_name(self, place: dict[str, Any]) -> str:
        display_name = place.get("displayName", {})
        if isinstance(display_name, dict):
            return display_name.get("text", "") or place.get("name", "")
        return str(display_name) or place.get("name", "")

    def build_venue_result(
        self,
        *,
        place: dict[str, Any],
        venue_entity: dict[str, Any],
        provider: str | None,
    ) -> dict[str, Any]:
        return build_venue_data(place, venue_entity, provider=provider)
