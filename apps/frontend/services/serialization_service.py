"""
Serialization Service - JSON serialization helpers for API responses.

Pure functions for converting domain objects (Entity, Venue)
to JSON-serializable dictionaries.
"""

from typing import Any

from apps.frontend.models import (
    ArtistCredit,
    CuratorProfile,
    EventDetail,
    EventSummary,
    PosterMedia,
)
from apps.shared.entity_types import EntityType
from apps.shared.html_sanitizer import sanitize_pulse_script

__all__ = [
    "entity_to_dict",
    "venue_to_dict",
    "curator_to_dict",
    "artist_credit_to_dict",
    "event_summary_to_dict",
    "serialize_event_detail",
]


def entity_to_dict(entity: Any) -> dict[str, Any]:
    """
    Convert Entity model to dict.

    @type entity: Entity
    @param entity: Entity object with entity_id, name, entity_type, etc.

    @rtype: dict[str, Any]
    @return: JSON-serializable dictionary
    """
    return {
        "entity_id": str(entity.entity_id),
        "name": entity.name,
        "entity_type": entity.entity_type,
        "confidence": entity.confidence,
        "is_musical": entity.is_musical,
        "description": entity.description,
        "event_role": entity.event_role,
        "social_media": entity.social_media if isinstance(entity.social_media, dict) else None,
        "google_places": entity.google_places if isinstance(entity.google_places, dict) else None,
        "spotify": entity.spotify if isinstance(entity.spotify, dict) else None,
        "soundcloud": entity.soundcloud if isinstance(entity.soundcloud, dict) else None,
        "google_kg": entity.google_kg if isinstance(entity.google_kg, dict) else None,
        "enriched_at": entity.enriched_at.isoformat() if entity.enriched_at else None,
    }


def venue_to_dict(venue: Any) -> dict[str, Any] | None:
    """
    Convert venue Entity to dict.

    @type venue: Optional[Entity]
    @param venue: Venue entity object or None

    @rtype: Optional[dict[str, Any]]
    @return: JSON-serializable dictionary or None
    """
    if not venue:
        return None
    return entity_to_dict(venue)


def curator_to_dict(curator: CuratorProfile | None) -> dict[str, Any] | None:
    """
    Convert CuratorProfile model to dict.
    """
    if curator is None:
        return None
    return {
        "curator_id": curator.curator_id,
        "display_name": curator.display_name,
        "avatar_url": curator.avatar_url,
    }


def artist_credit_to_dict(credit: ArtistCredit) -> dict[str, Any]:
    """
    Convert ArtistCredit model to dict.
    """
    return {
        "name": credit.name,
        "slug": credit.slug,
        "role": credit.role,
    }


def poster_media_to_dict(media: PosterMedia) -> dict[str, Any]:
    """Convert PosterMedia model to dict."""
    return {
        "id": media.id,
        "poster_id": media.poster_id,
        "media_type": media.media_type,
        "storage_path": media.storage_path,
        "preview_path": media.preview_path,
        "sort_order": media.sort_order,
        "is_primary": media.is_primary,
        "width": media.width,
        "height": media.height,
        "duration_seconds": media.duration_seconds,
        "media_url": media.media_url,
        "preview_url": media.preview_url,
    }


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
        "event_datetime": event.event_datetime.isoformat() if event.event_datetime else None,
        "event_datetimes": [dt.isoformat() for dt in event.event_datetimes if dt]
        if event.event_datetimes
        else None,
        "location": event.location,
        "venue_name": event.venue_name,
        "venue_city": event.venue_city,
        "performers": event.performers,
        "genres": event.genres,
        "pricing": event.pricing,
        "overall_theme": event.overall_theme,
        "atmosphere": event.atmosphere,
        "atmosphere_tags": event.atmosphere_tags,
        "event_type": event.event_type,
        "poster_url": event.poster_url,
        "poster_media": [poster_media_to_dict(media) for media in event.poster_media],
        "is_recurring": event.is_recurring,
        "recurrence_pattern": event.recurrence_pattern,
        "is_multi_day": event.is_multi_day,
        "is_series_instance": event.is_series_instance,
        "series_name": event.series_name,
        "is_rejected": event.is_rejected,
        "rejection_reason": event.rejection_reason,
        "rejection_details": event.rejection_details,
    }


def serialize_event_detail(
    event_detail: EventDetail,
    *,
    include_private: bool = False,
    log_context: str = "",
) -> dict[str, Any]:
    """
    Serialize EventDetail to a JSON-ready dictionary.

    @param event_detail: EventDetail domain object
    @param include_private: Include sensitive fields like uploaded_by
    @param log_context: Log context for pulse script sanitization
    """
    sanitized_pulse_script = sanitize_pulse_script(
        event_detail.poster.compiled_pulse_script,
        log_context=log_context,
    )

    poster_payload = {
        "poster_id": str(event_detail.poster.poster_id),
        "file_path": event_detail.poster.file_path,
        "status": event_detail.poster.status,
        "poster_text": event_detail.poster.poster_text,
        "overall_theme": event_detail.poster.overall_theme,
        "visual_style": event_detail.poster.visual_style,
        "atmosphere": event_detail.poster.atmosphere,
        "atmosphere_tags": event_detail.poster.atmosphere_tags,
        "target_audience": event_detail.poster.target_audience,
        "audience_tags": event_detail.poster.audience_tags,
        "website_url": event_detail.poster.website_url,
        "website_source": event_detail.poster.website_source,
        "user_provided_urls": event_detail.poster.user_provided_urls,
        "ticketing_url": event_detail.poster.ticketing_url,
        "vision_status": event_detail.poster.vision_status,
        "vision_completed_at": event_detail.poster.vision_completed_at.isoformat()
        if event_detail.poster.vision_completed_at
        else None,
        "enriched_at": event_detail.poster.enriched_at.isoformat()
        if event_detail.poster.enriched_at
        else None,
        "compiled_pulse_script": sanitized_pulse_script,
        "curator": curator_to_dict(event_detail.poster.curator),
        "artist_credits": [
            artist_credit_to_dict(credit) for credit in event_detail.poster.artist_credits
        ],
    }

    if include_private:
        poster_payload["uploaded_by"] = event_detail.poster.uploaded_by

    event_payload = {
        "event_id": str(event_detail.event.event_id),
        "title": event_detail.event.title,
        "description": event_detail.event.description,
        "schedule": event_detail.event.schedule,
        "event_datetime": event_detail.event.event_datetime.isoformat()
        if event_detail.event.event_datetime
        else None,
        "event_datetimes": [dt.isoformat() for dt in event_detail.event.event_datetimes if dt]
        if event_detail.event.event_datetimes
        else None,
        "location": event_detail.event.location,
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
    }

    performers = [
        entity_to_dict(entity)
        for entity in event_detail.performers
        if EntityType.normalize(entity.entity_type).is_performer
    ]

    return {
        "poster": poster_payload,
        "event": event_payload,
        "performers": performers,
        "venue": venue_to_dict(event_detail.venue),
        "poster_url": event_detail.poster_url,
        "poster_media": [poster_media_to_dict(media) for media in event_detail.poster_media],
    }
