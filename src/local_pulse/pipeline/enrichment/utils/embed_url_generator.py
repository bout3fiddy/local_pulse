"""
Embed URL Generator - Shared Utility for Generating Embeddable URLs

Purpose:
    Provides centralized embed URL generation for various external services.
    Extracts and consolidates embed URL logic from individual extractors to follow DRY.

Design Principles:
    - DRY: Single source of truth for embed URL patterns
    - SRP: Each generator handles one service type
    - OCP: New generators can be added without modifying existing code

Components:
    - SpotifyEmbedGenerator: Generates Spotify embed URLs for artists, tracks, albums
    - LocationEmbedGenerator: Generates Google Maps embed URLs for places/venues

Usage:
    from local_pulse.pipeline.enrichment.utils.embed_url_generator import (
        SpotifyEmbedGenerator,
        LocationEmbedGenerator,
    )

    # Spotify embeds
    spotify_embeds = SpotifyEmbedGenerator.generate("artist_id", "artist")

    # Location embeds
    location_embeds = LocationEmbedGenerator.generate(
        latitude=37.7749,
        longitude=-122.4194,
        place_id="ChIJN1t_tDeuEmsRUsoyG83frY4",
        place_name="Blue Bottle Coffee",
        address="1 Ferry Building, San Francisco",
    )
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from local_pulse.shared.settings import settings
from local_pulse.shared.url_validator import extract_spotify_id_and_type_from_url

# =============================================================================
# Constants
# =============================================================================

SPOTIFY_URL_TOKENS: dict[str, str] = {
    "artist": "/artist/",
    "track": "/track/",
    "album": "/album/",
}

GOOGLE_SEARCH_BASE_URL = "https://www.google.com/maps"
SPOTIFY_WEB_BASE_URL = "https://open.spotify.com"
SPOTIFY_EMBED_BASE_URL = "https://open.spotify.com/embed"


@dataclass(frozen=True)
class UrlTemplateSpec:
    key: str
    template: str
    condition: Callable[[Mapping[str, Any]], bool] | None = None


def _render_template_specs(
    *,
    specs: Sequence[UrlTemplateSpec],
    values: Mapping[str, Any],
) -> dict[str, str]:
    rendered: dict[str, str] = {}
    for spec in specs:
        if spec.condition and not spec.condition(values):
            continue
        rendered[spec.key] = spec.template.format(**values)
    return rendered


def _has_coordinates(values: Mapping[str, Any]) -> bool:
    return bool(values.get("latitude")) and bool(values.get("longitude"))


def _has_place_id(values: Mapping[str, Any]) -> bool:
    place_id = values.get("place_id")
    return isinstance(place_id, str) and bool(place_id)


def _has_place_name(values: Mapping[str, Any]) -> bool:
    place_name_encoded = values.get("place_name_encoded")
    return isinstance(place_name_encoded, str) and bool(place_name_encoded)


def _has_directions_input(values: Mapping[str, Any]) -> bool:
    return _has_place_name(values) and bool(values.get("address"))


def _as_mapping(value: Any) -> Mapping[str, Any] | None:
    if isinstance(value, dict):
        return value
    return None


def _spotify_web_base() -> str:
    return SPOTIFY_WEB_BASE_URL.rstrip("/")


def _spotify_embed_base() -> str:
    return SPOTIFY_EMBED_BASE_URL.rstrip("/")


def _google_maps_base() -> str:
    return settings.google_maps_base_url.rstrip("/")


def _google_maps_api_base() -> str:
    return settings.google_maps_api_base_url.rstrip("/")


SPOTIFY_CORE_TEMPLATE_SPECS: tuple[UrlTemplateSpec, ...] = (
    UrlTemplateSpec(key="spotify_uri", template="spotify:{entity_type}:{spotify_id}"),
)

SPOTIFY_ENTITY_TEMPLATE_REGISTRY: dict[str, tuple[UrlTemplateSpec, ...]] = {
    "artist": (
        UrlTemplateSpec(key="spotify_embed", template="{spotify_embed_base}/artist/{spotify_id}"),
        UrlTemplateSpec(
            key="spotify_embed_radio",
            template="{spotify_embed_base}/artist/{spotify_id}?utm_source=generator&theme=0",
        ),
    ),
    "track": (
        UrlTemplateSpec(key="spotify_embed", template="{spotify_embed_base}/track/{spotify_id}"),
        UrlTemplateSpec(
            key="spotify_embed_compact",
            template=(
                "{spotify_embed_base}/track/{spotify_id}?utm_source=generator&theme=0&size=compact"
            ),
        ),
    ),
    "album": (
        UrlTemplateSpec(key="spotify_embed", template="{spotify_embed_base}/album/{spotify_id}"),
        UrlTemplateSpec(
            key="spotify_embed_compact",
            template=(
                "{spotify_embed_base}/album/{spotify_id}?utm_source=generator&theme=0&size=compact"
            ),
        ),
    ),
}

LOCATION_TEMPLATE_SPECS: tuple[UrlTemplateSpec, ...] = (
    UrlTemplateSpec(
        key="google_maps_embed",
        template="{google_maps_base}?q={latitude},{longitude}&output=embed",
        condition=_has_coordinates,
    ),
    UrlTemplateSpec(
        key="google_maps_static_embed",
        template=(
            "{google_maps_api_base}/staticmap"
            "?center={latitude},{longitude}"
            "&zoom=15&size=400x300"
            "&markers=color:red%7C{latitude},{longitude}"
        ),
        condition=_has_coordinates,
    ),
    UrlTemplateSpec(
        key="google_street_view_embed",
        template="{google_maps_base}?q=&layer=c&cbll={latitude},{longitude}&output=embed",
        condition=_has_coordinates,
    ),
    UrlTemplateSpec(
        key="google_places_embed",
        template="{google_maps_base}?cid={place_id}&output=embed",
        condition=_has_place_id,
    ),
    UrlTemplateSpec(
        key="google_search_url",
        template=f"{GOOGLE_SEARCH_BASE_URL}/search/{{place_name_encoded}}",
        condition=_has_place_name,
    ),
    UrlTemplateSpec(
        key="google_directions_url",
        template=f"{GOOGLE_SEARCH_BASE_URL}/dir/?api=1&destination={{place_name_encoded}}",
        condition=_has_directions_input,
    ),
)


# =============================================================================
# Spotify Embed URL Generator
# =============================================================================


class SpotifyEmbedGenerator:
    """
    Generates embeddable URLs for Spotify entities (artists, tracks, albums).

    All methods are static - no instance state required.
    """

    @staticmethod
    def generate(
        spotify_id: str,
        entity_type: str,
        web_url: str = "",
    ) -> dict[str, str]:
        """
        Generate embeddable URLs for a Spotify entity.

        @param spotify_id: Spotify entity ID (artist, track, or album)
        @param entity_type: Type of entity ("artist", "track", or "album")
        @param web_url: Original Spotify web URL (optional, will extract ID if not provided)
        @return: Dictionary of embed URLs
        """
        if not spotify_id and not web_url:
            return {}

        # Extract ID from web URL if not provided directly
        if not spotify_id and web_url:
            spotify_id, entity_type = SpotifyEmbedGenerator._extract_id_from_url(
                web_url, entity_type
            )

        if not spotify_id:
            return {}

        template_values = SpotifyEmbedGenerator._template_values(spotify_id, entity_type)
        embed_urls = {
            "spotify_web": web_url
            or f"{template_values['spotify_web_base']}/{entity_type}/{spotify_id}",
        }
        embed_urls.update(
            _render_template_specs(specs=SPOTIFY_CORE_TEMPLATE_SPECS, values=template_values)
        )
        embed_urls.update(
            _render_template_specs(
                specs=SPOTIFY_ENTITY_TEMPLATE_REGISTRY.get(entity_type, ()),
                values=template_values,
            )
        )

        return embed_urls

    @staticmethod
    def _extract_id_from_url(web_url: str, default_entity_type: str) -> tuple[str, str]:
        """
        Extract Spotify ID and entity type from a web URL.

        @param web_url: Spotify web URL (e.g., https://open.spotify.com/artist/12345)
        @param default_entity_type: Fallback entity type if not found in URL
        @return: Tuple of (spotify_id, entity_type)
        """
        return extract_spotify_id_and_type_from_url(
            web_url,
            SPOTIFY_URL_TOKENS,
            default_entity_type,
        )

    @staticmethod
    def _template_values(spotify_id: str, entity_type: str) -> dict[str, Any]:
        return {
            "spotify_id": spotify_id,
            "entity_type": entity_type,
            "spotify_web_base": _spotify_web_base(),
            "spotify_embed_base": _spotify_embed_base(),
        }


# =============================================================================
# Location Embed URL Generator (Google Maps)
# =============================================================================


class LocationEmbedGenerator:
    """
    Generates embeddable URLs for location-based content (Google Maps, Places).

    All methods are static - no instance state required.
    """

    @staticmethod
    def generate(
        latitude: float | None = None,
        longitude: float | None = None,
        place_id: str | None = None,
        place_name: str | None = None,
        address: str | None = None,
    ) -> dict[str, str]:
        """
        Generate embeddable URLs for a location.

        @param latitude: Location latitude
        @param longitude: Location longitude
        @param place_id: Google Places place ID
        @param place_name: Name of the place (for directions/search URLs)
        @param address: Address of the place
        @return: Dictionary of embed URLs
        """
        template_values = LocationEmbedGenerator._template_values(
            latitude=latitude,
            longitude=longitude,
            place_id=place_id,
            place_name=place_name,
            address=address,
        )
        return _render_template_specs(specs=LOCATION_TEMPLATE_SPECS, values=template_values)

    @staticmethod
    def generate_from_place_data(place_data: dict[str, Any]) -> dict[str, str]:
        """
        Generate embeddable URLs from raw Google Places API place data.

        @param place_data: Raw place data from Google Places API
        @return: Dictionary of embed URLs
        """
        location = _as_mapping(place_data.get("location")) or {}
        display_name = _as_mapping(place_data.get("displayName")) or {}
        latitude = location.get("latitude")
        longitude = location.get("longitude")
        place_id = place_data.get("id")
        place_name = display_name.get("text", "")
        address = place_data.get("formattedAddress", "")

        return LocationEmbedGenerator.generate(
            latitude=latitude,
            longitude=longitude,
            place_id=place_id,
            place_name=place_name,
            address=address,
        )

    @staticmethod
    def _template_values(
        *,
        latitude: float | None,
        longitude: float | None,
        place_id: str | None,
        place_name: str | None,
        address: str | None,
    ) -> dict[str, Any]:
        place_name_value = place_name if isinstance(place_name, str) else ""
        address_value = address if isinstance(address, str) else ""
        return {
            "latitude": latitude,
            "longitude": longitude,
            "place_id": place_id,
            "place_name_encoded": place_name_value.replace(" ", "+"),
            "address": address_value,
            "google_maps_base": _google_maps_base(),
            "google_maps_api_base": _google_maps_api_base(),
        }
