from __future__ import annotations

from typing import Any

from apps.pipeline.enrichment.services.venue_resolver import VenueResolver


def resolve_venue(
    *,
    entities: list[dict[str, Any]],
    poster_text: str = "",
    location_hint: str | None = None,
    user_urls: list[str] | None = None,
    website_url: str | None = None,
    ticketing_url: str | None = None,
) -> dict[str, Any]:
    merged_user_urls: list[str] | None = None
    if user_urls:
        merged_user_urls = [url for url in user_urls if isinstance(url, str) and url.strip()]
    if ticketing_url and isinstance(ticketing_url, str) and ticketing_url.strip():
        if merged_user_urls is None:
            merged_user_urls = []
        merged_user_urls.append(ticketing_url.strip())
        seen: set[str] = set()
        deduped: list[str] = []
        for url in merged_user_urls:
            key = url.lower()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(url)
        merged_user_urls = deduped

    resolver = VenueResolver(None)
    venue_entity = resolver.find_venue_entity(
        entities,
        location_hint=location_hint,
        poster_text=poster_text,
    )
    source = "vision"
    if not venue_entity:
        venue_entity = resolver.extract_venue_from_fallbacks(
            poster_text,
            merged_user_urls,
            website_url,
            location_hint,
        )
        source = "fallback" if venue_entity else "none"

    return {
        "venue_entity": venue_entity,
        "venue_data": None,
        "source": source,
    }


__all__ = ["resolve_venue"]
