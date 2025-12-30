"""
Serialization Service - JSON serialization helpers for API responses.

Pure functions for converting domain objects (Entity, Venue, VisionContext)
to JSON-serializable dictionaries.
"""

from typing import Any

__all__ = ["entity_to_dict", "venue_to_dict", "vision_context_to_dict"]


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


def vision_context_to_dict(vc: Any) -> dict[str, Any] | None:
    """
    Convert VisionContext to dict.

    @type vc: Optional[VisionContext]
    @param vc: Vision context object or None

    @rtype: Optional[dict[str, Any]]
    @return: JSON-serializable dictionary or None
    """
    if not vc:
        return None
    return {
        "event_type": vc.event_type,
        "overall_theme": vc.overall_theme,
        "visual_style": vc.visual_style,
        "atmosphere_tags": vc.atmosphere_tags,
        "audience_tags": vc.audience_tags,
        "genre_hints": vc.genre_hints,
        "movement_tags": vc.movement_tags,
        "art_style_tags": vc.art_style_tags,
        "notable_clues": vc.notable_clues,
    }
