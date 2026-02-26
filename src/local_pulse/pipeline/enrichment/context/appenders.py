"""Append enrichment sections to context documents."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from local_pulse.pipeline.enrichment.utils.embed_url_generator import SpotifyEmbedGenerator

logger = logging.getLogger(__name__)

EnrichmentAppender = Callable[[str, str, dict[str, Any]], str]

ENRICHMENT_APPENDERS: dict[str, EnrichmentAppender] = {}

MAX_TOP_TRACKS = 5
MAX_VENUE_TYPES = 5


def _first_non_empty_string(data: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _append_labeled_line(
    lines: list[str],
    *,
    label: str,
    value: str | int | float | None,
) -> None:
    if value in (None, "", 0):
        return
    lines.append(f"{label}: {value}")


def _format_top_tracks(
    tracks: list[dict[str, Any]],
    *,
    formatter: Callable[[dict[str, Any]], str],
) -> str:
    lines = [f"  - {formatter(track)}" for track in tracks[:MAX_TOP_TRACKS]]
    return "\n".join(lines) if lines else "  (no top tracks available)"


def _extract_spotify_tracks(spotify_data: dict[str, Any]) -> list[dict[str, Any]]:
    top_tracks_data = spotify_data.get("top_tracks", {})
    if isinstance(top_tracks_data, dict):
        tracks = top_tracks_data.get("tracks", [])
    elif isinstance(top_tracks_data, list):
        tracks = top_tracks_data
    else:
        tracks = []
    return [track for track in tracks if isinstance(track, dict)]


def _extract_soundcloud_tracks(soundcloud_data: dict[str, Any]) -> list[dict[str, Any]]:
    top_tracks = soundcloud_data.get("top_tracks", [])
    if not isinstance(top_tracks, list):
        return []
    return [track for track in top_tracks if isinstance(track, dict)]


def _format_spotify_track(track: dict[str, Any]) -> str:
    track_name = _first_non_empty_string(track, ("name",)) or "Unknown"
    track_popularity = track.get("popularity", 0)
    album_info = track.get("album", {})
    album_name = album_info.get("name", "") if isinstance(album_info, dict) else ""
    if album_name:
        return f"{track_name} (from *{album_name}*, popularity: {track_popularity})"
    return f"{track_name} (popularity: {track_popularity})"


def _format_soundcloud_track(track: dict[str, Any]) -> str:
    track_name = _first_non_empty_string(track, ("title", "name")) or "Unknown"
    track_genre = _first_non_empty_string(track, ("genre",))
    if track_genre:
        return f"{track_name} (genre: {track_genre})"
    return track_name


def _build_section_block(
    *,
    section_type: str,
    entity_name: str,
    lines: list[str],
) -> str:
    section_parts = [f"\n\n=== {section_type}: {entity_name} ===", *lines]
    return "\n".join(section_parts)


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

    tracks_text = _format_top_tracks(
        _extract_spotify_tracks(spotify_data),
        formatter=_format_spotify_track,
    )

    section_lines: list[str] = []
    _append_labeled_line(section_lines, label="Artist URL", value=spotify_url)
    _append_labeled_line(section_lines, label="Embed URL", value=embed_url)
    if genres:
        section_lines.append(f"Genres: {', '.join(genres)}")
    section_lines.append(f"Top Tracks:\n{tracks_text}")
    if follower_count > 0:
        _append_labeled_line(section_lines, label="Followers", value=f"{follower_count:,}")
    if popularity > 0:
        _append_labeled_line(section_lines, label="Popularity", value=f"{popularity}/100")

    section = _build_section_block(
        section_type="SPOTIFY",
        entity_name=entity_name,
        lines=section_lines,
    )
    logger.debug("Appended Spotify section for %s: %s chars", entity_name, len(section))
    return context_doc + section


def append_soundcloud_section(
    context_doc: str, entity_name: str, soundcloud_data: dict[str, Any]
) -> str:
    """Append SoundCloud enrichment data as a structured section."""
    if not soundcloud_data:
        logger.debug("No SoundCloud data to append for entity: %s", entity_name)
        return context_doc

    soundcloud_url = _first_non_empty_string(soundcloud_data, ("url",))
    embed = (
        soundcloud_data.get("embed", {}) if isinstance(soundcloud_data.get("embed"), dict) else {}
    )
    embed_url = _first_non_empty_string(embed, ("url",))

    followers = soundcloud_data.get("followers_count", 0)
    tracks = soundcloud_data.get("track_count", 0)
    playlists = soundcloud_data.get("playlist_count", 0)
    favorites = soundcloud_data.get("public_favorites_count", 0)
    reposts = soundcloud_data.get("reposts_count", 0)
    city = soundcloud_data.get("city", "")
    country = soundcloud_data.get("country", "")
    description = soundcloud_data.get("description", "")

    tracks_text = _format_top_tracks(
        _extract_soundcloud_tracks(soundcloud_data),
        formatter=_format_soundcloud_track,
    )

    section_lines: list[str] = []
    _append_labeled_line(section_lines, label="Profile URL", value=soundcloud_url)
    _append_labeled_line(section_lines, label="Embed URL", value=embed_url)
    if followers:
        _append_labeled_line(section_lines, label="Followers", value=f"{followers:,}")
    _append_labeled_line(section_lines, label="Tracks", value=tracks)
    _append_labeled_line(section_lines, label="Playlists", value=playlists)
    _append_labeled_line(section_lines, label="Favorites", value=favorites)
    _append_labeled_line(section_lines, label="Reposts", value=reposts)
    if city or country:
        _append_labeled_line(
            section_lines,
            label="Location",
            value=", ".join([part for part in [city, country] if part]),
        )
    if description:
        _append_labeled_line(section_lines, label="Description", value=description)
    section_lines.append(f"Top Tracks:\n{tracks_text}")

    section = _build_section_block(
        section_type="SOUNDCLOUD",
        entity_name=entity_name,
        lines=section_lines,
    )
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

    section_lines: list[str] = []
    if provider and provider != "google_places":
        _append_labeled_line(section_lines, label="Provider", value=provider)
    _append_labeled_line(section_lines, label="Address", value=address)
    _append_labeled_line(section_lines, label="Website", value=website)
    _append_labeled_line(section_lines, label="Phone", value=phone)
    if rating > 0:
        if review_count > 0:
            _append_labeled_line(
                section_lines,
                label="Rating",
                value=f"{rating}/5 ({review_count} reviews)",
            )
        else:
            _append_labeled_line(section_lines, label="Rating", value=f"{rating}/5")
    _append_labeled_line(section_lines, label="Google Maps", value=google_maps_uri)
    _append_labeled_line(section_lines, label="Description", value=editorial_summary)
    if venue_types:
        formatted_types = [t.replace("_", " ").title() for t in venue_types[:MAX_VENUE_TYPES]]
        _append_labeled_line(section_lines, label="Type", value=", ".join(formatted_types))

    section = _build_section_block(
        section_type=header,
        entity_name=venue_name,
        lines=section_lines,
    )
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
