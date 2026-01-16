"""Append enrichment sections to context documents."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from apps.pipeline.enrichment.utils.embed_url_generator import SpotifyEmbedGenerator

logger = logging.getLogger(__name__)

EnrichmentAppender = Callable[[str, str, dict[str, Any]], str]

ENRICHMENT_APPENDERS: dict[str, EnrichmentAppender] = {}

MAX_TOP_TRACKS = 5
MAX_VENUE_TYPES = 5


def append_spotify_section(context_doc: str, entity_name: str, spotify_data: dict[str, Any]) -> str:
    """Append Spotify enrichment data as a structured section."""
    if not spotify_data:
        logger.debug("No Spotify data to append for entity: %s", entity_name)
        return context_doc

    external_urls = spotify_data.get("external_urls", {})
    embed_urls = spotify_data.get("embed_urls", {})
    spotify_url = external_urls.get("spotify", "") or spotify_data.get("url", "")

    embed_url = embed_urls.get("spotify_embed", "") or spotify_data.get("embed_url", "")
    if not embed_url and spotify_url:
        generated = SpotifyEmbedGenerator.generate("", "artist", spotify_url)
        embed_url = generated.get("spotify_embed", "")

    genres = spotify_data.get("genres", [])
    followers = spotify_data.get("followers", {})
    follower_count = (
        followers.get("total", 0)
        if isinstance(followers, dict)
        else (followers if isinstance(followers, int) else 0)
    )
    popularity = spotify_data.get("popularity", 0)

    top_tracks_data = spotify_data.get("top_tracks", {})
    if isinstance(top_tracks_data, dict):
        tracks = top_tracks_data.get("tracks", [])
    elif isinstance(top_tracks_data, list):
        tracks = top_tracks_data
    else:
        tracks = []

    track_lines: list[str] = []
    for track in tracks[:MAX_TOP_TRACKS]:
        track_name = track.get("name", "Unknown")
        track_popularity = track.get("popularity", 0)
        album_info = track.get("album", {})
        album_name = album_info.get("name", "") if isinstance(album_info, dict) else ""
        if album_name:
            track_lines.append(
                f"  - {track_name} (from *{album_name}*, popularity: {track_popularity})"
            )
        else:
            track_lines.append(f"  - {track_name} (popularity: {track_popularity})")

    tracks_text = "\n".join(track_lines) if track_lines else "  (no top tracks available)"

    section_parts = [f"\n\n=== SPOTIFY: {entity_name} ==="]
    if spotify_url:
        section_parts.append(f"Artist URL: {spotify_url}")
    if embed_url:
        section_parts.append(f"Embed URL: {embed_url}")
    if genres:
        section_parts.append(f"Genres: {', '.join(genres)}")
    section_parts.append(f"Top Tracks:\n{tracks_text}")

    if follower_count > 0:
        section_parts.append(f"Followers: {follower_count:,}")
    if popularity > 0:
        section_parts.append(f"Popularity: {popularity}/100")

    section = "\n".join(section_parts)
    logger.debug("Appended Spotify section for %s: %s chars", entity_name, len(section))
    return context_doc + section


def append_soundcloud_section(
    context_doc: str, entity_name: str, soundcloud_data: dict[str, Any]
) -> str:
    """Append SoundCloud enrichment data as a structured section."""
    if not soundcloud_data:
        logger.debug("No SoundCloud data to append for entity: %s", entity_name)
        return context_doc

    soundcloud_url = soundcloud_data.get("url", "")
    embed = (
        soundcloud_data.get("embed", {}) if isinstance(soundcloud_data.get("embed"), dict) else {}
    )
    embed_url = embed.get("url", "")

    followers = soundcloud_data.get("followers_count", 0)
    tracks = soundcloud_data.get("track_count", 0)
    playlists = soundcloud_data.get("playlist_count", 0)
    favorites = soundcloud_data.get("public_favorites_count", 0)
    reposts = soundcloud_data.get("reposts_count", 0)
    city = soundcloud_data.get("city", "")
    country = soundcloud_data.get("country", "")
    description = soundcloud_data.get("description", "")

    top_tracks = soundcloud_data.get("top_tracks", [])
    track_lines: list[str] = []
    if isinstance(top_tracks, list):
        for track in top_tracks[:MAX_TOP_TRACKS]:
            track_name = track.get("title") or track.get("name") or "Unknown"
            track_genre = track.get("genre") or ""
            if track_genre:
                track_lines.append(f"  - {track_name} (genre: {track_genre})")
            else:
                track_lines.append(f"  - {track_name}")

    tracks_text = "\n".join(track_lines) if track_lines else "  (no top tracks available)"

    section_parts = [f"\n\n=== SOUNDCLOUD: {entity_name} ==="]
    if soundcloud_url:
        section_parts.append(f"Profile URL: {soundcloud_url}")
    if embed_url:
        section_parts.append(f"Embed URL: {embed_url}")
    if followers:
        section_parts.append(f"Followers: {followers:,}")
    if tracks:
        section_parts.append(f"Tracks: {tracks}")
    if playlists:
        section_parts.append(f"Playlists: {playlists}")
    if favorites:
        section_parts.append(f"Favorites: {favorites}")
    if reposts:
        section_parts.append(f"Reposts: {reposts}")
    if city or country:
        section_parts.append(f"Location: {', '.join([p for p in [city, country] if p])}")
    if description:
        section_parts.append(f"Description: {description}")

    section_parts.append(f"Top Tracks:\n{tracks_text}")

    section = "\n".join(section_parts)
    logger.debug("Appended SoundCloud section for %s: %s chars", entity_name, len(section))
    return context_doc + section


def append_google_places_section(
    context_doc: str,
    venue_name: str,
    places_data: dict[str, Any],
) -> str:
    """Append venue lookup data as a structured section."""
    if not places_data:
        logger.debug("No venue lookup data to append for venue: %s", venue_name)
        return context_doc

    provider = places_data.get("provider")
    header = "GOOGLE_PLACES" if not provider or provider == "google_places" else "VENUE_LOOKUP"
    address = places_data.get("address", "") or places_data.get("formattedAddress", "")
    website = places_data.get("website", "") or places_data.get("websiteUri", "")
    phone = (
        places_data.get("phone", "")
        or places_data.get("phone_international", "")
        or places_data.get("internationalPhoneNumber", "")
    )
    rating = places_data.get("rating", 0)
    review_count = places_data.get("user_rating_count", 0) or places_data.get("userRatingCount", 0)
    google_maps_uri = places_data.get("google_maps_uri", "") or places_data.get("googleMapsUri", "")
    editorial_summary = places_data.get("editorial_summary", "")
    venue_types = places_data.get("types", [])

    section_parts = [f"\n\n=== {header}: {venue_name} ==="]
    if provider and provider != "google_places":
        section_parts.append(f"Provider: {provider}")
    if address:
        section_parts.append(f"Address: {address}")
    if website:
        section_parts.append(f"Website: {website}")
    if phone:
        section_parts.append(f"Phone: {phone}")
    if rating > 0:
        if review_count > 0:
            section_parts.append(f"Rating: {rating}/5 ({review_count} reviews)")
        else:
            section_parts.append(f"Rating: {rating}/5")
    if google_maps_uri:
        section_parts.append(f"Google Maps: {google_maps_uri}")
    if editorial_summary:
        section_parts.append(f"Description: {editorial_summary}")
    if venue_types:
        formatted_types = [t.replace("_", " ").title() for t in venue_types[:MAX_VENUE_TYPES]]
        section_parts.append(f"Type: {', '.join(formatted_types)}")

    section = "\n".join(section_parts)
    logger.debug("Appended Google Places section for %s: %s chars", venue_name, len(section))
    return context_doc + section


def append_enrichment_sections(
    context_doc: str,
    enrichments: list[dict[str, Any]],
) -> str:
    """Append multiple enrichment sections to a context document."""
    for enrichment in enrichments:
        enrichment_type = enrichment.get("type", "").lower()
        entity_name = enrichment.get("name", "Unknown")
        data = enrichment.get("data", {})

        appender = ENRICHMENT_APPENDERS.get(enrichment_type)
        if appender:
            context_doc = appender(context_doc, entity_name, data)
        else:
            logger.warning("Unknown enrichment type: %s for %s", enrichment_type, entity_name)

    return context_doc


ENRICHMENT_APPENDERS["spotify"] = append_spotify_section
ENRICHMENT_APPENDERS["soundcloud"] = append_soundcloud_section
ENRICHMENT_APPENDERS["google_places"] = append_google_places_section
