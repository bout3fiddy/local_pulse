"""Build search context from extension metadata payloads."""

from __future__ import annotations

from typing import Any

from apps.agent.search.models import SearchContext


def _get_list(payload: dict[str, Any], key: str) -> list[str]:
    value = payload.get(key)
    if not value:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()]


def build_search_context(metadata: dict[str, Any]) -> SearchContext:
    """Build SearchContext from extension metadata."""

    return SearchContext(
        event_name=metadata.get("event_name"),
        venue_name=metadata.get("venue_name"),
        city=metadata.get("city") or metadata.get("location_name"),
        country=metadata.get("country"),
        event_date=metadata.get("event_date"),
        artists=_get_list(metadata, "artists"),
        instagram_caption=metadata.get("caption_text"),
        instagram_post_url=metadata.get("post_url"),
        caption_urls=_get_list(metadata, "caption_urls"),
        hashtags=_get_list(metadata, "hashtags"),
        mentions=_get_list(metadata, "mentions"),
        tagged_accounts=_get_list(metadata, "tagged_accounts"),
        location_url=metadata.get("location_url"),
    )


__all__ = ["build_search_context"]
