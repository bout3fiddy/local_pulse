"""
Serialization Service - JSON serialization helpers for API responses.

Pure functions for converting domain objects to JSON-serializable dictionaries.
"""

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from local_pulse.public_runtime.models import Entity, EventDetail, EventSummary, PosterMedia

__all__ = [
    "event_summary_to_dict",
    "serialize_event_detail",
]


def _isoformat_or_none(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _isoformat_list_or_none(values: Iterable[datetime | None] | None) -> list[str] | None:
    if values is None:
        return None
    serialized_values = [value.isoformat() for value in values if value]
    return serialized_values or None


def poster_media_to_dict(media: PosterMedia) -> dict[str, Any]:
    """Convert PosterMedia model to dict."""
    return {
        "id": media.id,
        "poster_id": media.poster_id,
        "media_type": media.media_type,
        "sort_order": media.sort_order,
        "is_primary": media.is_primary,
        "width": media.width,
        "height": media.height,
        "duration_seconds": media.duration_seconds,
        "media_url": media.media_url,
        "preview_url": media.preview_url,
    }


def _serialize_poster_media_list(media_items: Iterable[PosterMedia]) -> list[dict[str, Any]]:
    return [poster_media_to_dict(media) for media in media_items]


def event_summary_to_dict(event: EventSummary) -> dict[str, Any]:
    """
    Convert EventSummary model to dict for SPA responses.

    @type event: EventSummary
    @param event: Event summary object

    @rtype: dict[str, Any]
    @return: JSON-serializable dictionary
    """
    return {
        "poster_id": event.poster_id,
        "title": event.title,
        "schedule": event.schedule,
        "event_datetime": _isoformat_or_none(event.event_datetime),
        "event_datetimes": _isoformat_list_or_none(event.event_datetimes),
        "venue_name": event.venue_name,
        "venue_city": event.venue_city,
        "performers": event.performers,
        "pricing": event.pricing,
        "tags": event.tags,
        "event_type": event.event_type,
        "poster_url": event.poster_url,
        "poster_media": _serialize_poster_media_list(event.poster_media),
        "is_recurring": event.is_recurring,
        "recurrence_pattern": event.recurrence_pattern,
        "is_multi_day": event.is_multi_day,
        "is_series_instance": event.is_series_instance,
        "series_name": event.series_name,
        "is_rejected": event.is_rejected,
        "rejection_reason": event.rejection_reason,
        "rejection_details": event.rejection_details,
    }


def _serialize_entity(entity: Entity) -> dict[str, Any]:
    return {
        "entity_id": entity.entity_id,
        "name": entity.name,
        "entity_type": entity.entity_type,
        "description": entity.description,
        "event_role": entity.event_role,
        "social_media": entity.social_media,
        "urls": entity.urls,
    }


def serialize_event_detail(
    event_detail: EventDetail,
    *,
    include_private: bool = False,
) -> dict[str, Any]:
    """
    Serialize EventDetail to a JSON-ready dictionary.

    @param event_detail: EventDetail domain object
    @param include_private: Include sensitive fields like uploaded_by
    """
    poster_payload = {
        "poster_id": str(event_detail.poster.poster_id),
        "status": event_detail.poster.status,
        "poster_text": event_detail.poster.poster_text,
        "visual_style": event_detail.poster.visual_style,
        "atmosphere": event_detail.poster.atmosphere,
        "tags": event_detail.poster.tags,
        "target_audience": event_detail.poster.target_audience,
        "audience_tags": event_detail.poster.audience_tags,
        "website_url": event_detail.poster.website_url,
        "website_source": event_detail.poster.website_source,
        "user_provided_urls": event_detail.poster.user_provided_urls,
        "ticketing_url": event_detail.poster.ticketing_url,
        "vision_status": event_detail.poster.vision_status,
        "vision_completed_at": _isoformat_or_none(event_detail.poster.vision_completed_at),
        "enriched_at": _isoformat_or_none(event_detail.poster.enriched_at),
    }

    if include_private:
        poster_payload["uploaded_by"] = event_detail.poster.uploaded_by

    event_payload = {
        "event_id": str(event_detail.event.event_id),
        "title": event_detail.event.title,
        "description": event_detail.event.description,
        "schedule": event_detail.event.schedule,
        "event_datetime": _isoformat_or_none(event_detail.event.event_datetime),
        "event_datetimes": _isoformat_list_or_none(event_detail.event.event_datetimes),
        "performers": event_detail.event.performers,
        "pricing": event_detail.event.pricing,
        "event_page_url": event_detail.event.event_page_url,
        "is_recurring": event_detail.event.is_recurring,
        "recurrence_pattern": event_detail.event.recurrence_pattern,
        "is_cancelled": event_detail.event.is_cancelled or False,
        "is_sold_out": event_detail.event.is_sold_out or False,
        "is_postponed": event_detail.event.is_postponed or False,
        "is_multi_day": event_detail.event.is_multi_day,
        "is_series_instance": event_detail.event.is_series_instance,
        "series_name": event_detail.event.series_name,
        "event_type": event_detail.event.event_type,
        "description_paragraphs": event_detail.event.description_paragraphs,
        "tags": event_detail.event.tags,
        "lineup_text": event_detail.event.lineup_text,
        "embed_urls": event_detail.event.embed_urls,
    }

    return {
        "poster": poster_payload,
        "event": event_payload,
        "poster_url": event_detail.poster_url,
        "poster_media": _serialize_poster_media_list(event_detail.poster_media),
        "entities": [_serialize_entity(e) for e in event_detail.entities],
        "venue_name": event_detail.venue_name,
        "venue_city": event_detail.venue_city,
        "venue_maps_url": event_detail.venue_maps_url,
    }
