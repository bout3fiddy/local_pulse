"""Storage/cache-focused helpers for VenueResolver."""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from local_pulse.pipeline.enrichment.services.venue_provider_policy import (
    VenueProviderIdentityPolicy,
)
from local_pulse.shared.locale_data import ALL_ARTICLES

logger = logging.getLogger(__name__)

# Generic venue words that shouldn't be used for cache lookups (internationalized)
GENERIC_VENUE_WORDS = frozenset(
    {
        # English
        "cafe",
        "café",
        "bar",
        "restaurant",
        "hotel",
        "theater",
        "theatre",
        "club",
        "hall",
        "venue",
        "pub",
        "tavern",
        "lounge",
        "bistro",
        # Dutch
        "kroeg",
        "schouwburg",
        "podium",
        "zaal",
        # German
        "kneipe",
        "gasthaus",
        "wirtshaus",
        "bühne",
        "halle",
        # French
        "salle",
        "théâtre",
        "cabaret",
        "boîte",
        # Spanish
        "sala",
        "taberna",
        "local",
        "discoteca",
        # Italian
        "locale",
        "osteria",
        "trattoria",
        # Japanese
        "ライブハウス",
        "クラブ",
        "バー",
        # Korean
        "클럽",
        "바",
        "라이브홀",
    }
)

# Use all articles from all supported languages
VENUE_ARTICLES = ALL_ARTICLES

FetchOneCallable = Callable[..., Awaitable[Any]]


@dataclass(frozen=True)
class VenueStorageDelegate:
    """Encapsulates venue payload normalization and cache lookup logic."""

    venue_articles: set[str]
    generic_venue_words: frozenset[str]
    provider_policy: VenueProviderIdentityPolicy

    def prepare_venue_storage(
        self,
        *,
        venue_entity: dict[str, Any],
        venue_data: dict[str, Any] | str | None,
    ) -> tuple[dict[str, Any] | None, str, str | None]:
        normalized_venue_data = self.normalize_venue_data(venue_data)
        venue_name = self.determine_venue_name(venue_entity, normalized_venue_data)
        venue_data_json = json.dumps(normalized_venue_data) if normalized_venue_data else None
        return normalized_venue_data, venue_name, venue_data_json

    def determine_venue_name(
        self,
        venue_entity: dict[str, Any],
        venue_data: dict[str, Any] | None,
    ) -> str:
        if isinstance(venue_data, dict):
            return venue_data.get("name", venue_entity["name"])
        return venue_entity["name"]

    def normalize_venue_data(
        self, venue_data: dict[str, Any] | str | None
    ) -> dict[str, Any] | None:
        if isinstance(venue_data, dict):
            return venue_data
        if isinstance(venue_data, str):
            try:
                parsed = json.loads(venue_data)
            except json.JSONDecodeError as exc:
                logger.warning(
                    "Invalid venue_data JSON; ignoring venue_data: %s",
                    exc,
                    exc_info=True,
                )
                return None
            return parsed if isinstance(parsed, dict) else None
        return None

    async def get_cached_venue_data(
        self,
        *,
        venue_name: str,
        venue_data_json: str | None,
        fetch_one: FetchOneCallable,
        current_provider: str | None,
        location_hint: str | None = None,
        venue_data: dict[str, Any] | str | None = None,
        conn: Any = None,
    ) -> str | None:
        venue_words = venue_name.lower().split()
        first_word = venue_words[0] if venue_words else venue_name.lower()

        if first_word in self.venue_articles:
            first_word = venue_words[1] if len(venue_words) > 1 else first_word

        if first_word.lower() in self.generic_venue_words:
            logger.debug(
                f"⚠️  Skipping first-word cache lookup for generic venue term: '{first_word}'"
            )
            return venue_data_json

        city_hint = None
        if isinstance(venue_data, dict):
            city_hint = venue_data.get("city")
        if not city_hint and location_hint:
            city_hint = location_hint.split(",")[0].strip()

        cached_venue = await fetch_one(
            """
            SELECT google_places FROM entities
            WHERE entity_type = $1
              AND google_places IS NOT NULL
              AND (
                  LOWER(name) LIKE $2 || ' %'
                  OR LOWER(name) = $2
              )
              AND ($3::text IS NULL OR LOWER(google_places->>'city') = LOWER($3))
            ORDER BY enriched_at DESC
            LIMIT 1
            """,
            "venue",
            first_word,
            city_hint,
            conn=conn,
        )

        if cached_venue and cached_venue["google_places"]:
            cached_data = cached_venue["google_places"]
            if isinstance(
                cached_data, dict
            ) and not self.provider_policy.cached_provider_matches_value(
                cached_data=cached_data,
                current_provider=current_provider,
            ):
                return venue_data_json
            final = json.dumps(cached_data) if isinstance(cached_data, dict) else cached_data
            logger.info(
                f"📋 Reusing cached venue data for '{venue_name}' "
                f"(matched on first word: '{first_word}')"
            )
            return final

        return venue_data_json
