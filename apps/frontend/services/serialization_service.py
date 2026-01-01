"""
Serialization Service - JSON serialization helpers for API responses.

Pure functions for converting domain objects (Entity, Venue)
to JSON-serializable dictionaries.
"""

from typing import Any

from apps.frontend.models import EventSummary

__all__ = ["entity_to_dict", "venue_to_dict", "event_summary_to_dict"]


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
        "description": entity.description,
        "event_role": entity.event_role,
        "social_media": entity.social_media if isinstance(entity.social_media, dict) else None,
        "spotify": entity.spotify if isinstance(entity.spotify, dict) else None,
        "google_kg": entity.google_kg if isinstance(entity.google_kg, dict) else None,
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
    gp = venue.google_places if isinstance(venue.google_places, dict) else {}
    return {
        "name": venue.name,
        "confidence": venue.confidence,
        "google_places": {
            "address": gp.get("address") or gp.get("formattedAddress"),
            "rating": gp.get("rating"),
            "user_rating_count": gp.get("user_rating_count") or gp.get("userRatingCount"),
            "website": gp.get("website") or gp.get("websiteUri"),
            "phone": gp.get("phone")
            or gp.get("phone_international")
            or gp.get("internationalPhoneNumber"),
            "phone_international": gp.get("phone_international")
            or gp.get("internationalPhoneNumber"),
            "editorial_summary": gp.get("editorial_summary") or gp.get("editorialSummary"),
            "google_maps_uri": gp.get("google_maps_uri") or gp.get("googleMapsUri"),
        }
        if gp
        else None,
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
        "overall_theme": event.overall_theme,
        "atmosphere": event.atmosphere,
        "atmosphere_tags": event.atmosphere_tags,
        "event_type": event.event_type,
        "poster_url": event.poster_url,
        "is_recurring": event.is_recurring,
        "recurrence_pattern": event.recurrence_pattern,
        "is_multi_day": event.is_multi_day,
        "is_series_instance": event.is_series_instance,
        "series_name": event.series_name,
        "is_rejected": event.is_rejected,
        "rejection_reason": event.rejection_reason,
        "rejection_details": event.rejection_details,
    }
