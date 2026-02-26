"""
SoundCloud Result Parser - API Response Transformation

Single responsibility: Normalize SoundCloud API responses into standard dicts.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from local_pulse.shared.constants import (
    SOUNDCLOUD_OEMBED_DEFAULT_PLAYLIST_HEIGHT,
    SOUNDCLOUD_OEMBED_DEFAULT_TRACK_HEIGHT,
)

logger = logging.getLogger(__name__)

OEMBED_IFRAME_SRC_PATTERN = re.compile(r'src="([^"]+)"')


class SoundCloudResultParser:
    """Transform SoundCloud API responses into normalized data structures."""

    @staticmethod
    def process_user_data(user: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": user.get("id"),
            "urn": user.get("urn"),
            "username": user.get("username"),
            "full_name": user.get("full_name"),
            "permalink": user.get("permalink"),
            "permalink_url": user.get("permalink_url"),
            "followers_count": user.get("followers_count", 0),
            "track_count": user.get("track_count", 0),
            "playlist_count": user.get("playlist_count", 0),
            "public_favorites_count": user.get("public_favorites_count", 0),
            "reposts_count": user.get("reposts_count", 0),
            "description": user.get("description"),
            "city": user.get("city"),
            "country": user.get("country"),
            "website": user.get("website"),
            "avatar_url": user.get("avatar_url"),
        }

    @staticmethod
    def process_track_data(track: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": track.get("id"),
            "urn": track.get("urn"),
            "title": track.get("title"),
            "genre": track.get("genre"),
            "tag_list": track.get("tag_list"),
            "duration": track.get("duration"),
            "playback_count": track.get("playback_count"),
            "likes_count": track.get("likes_count") or track.get("favoritings_count"),
            "reposts_count": track.get("reposts_count"),
            "permalink_url": track.get("permalink_url"),
            "artwork_url": track.get("artwork_url"),
            "user": track.get("user"),
        }

    @staticmethod
    def parse_oembed(payload: dict[str, Any]) -> dict[str, Any]:
        html = payload.get("html", "")
        src = ""
        if isinstance(html, str):
            match = OEMBED_IFRAME_SRC_PATTERN.search(html)
            if match:
                src = match.group(1)

        height = payload.get("height")
        width = payload.get("width")

        if not isinstance(height, int):
            height = SOUNDCLOUD_OEMBED_DEFAULT_TRACK_HEIGHT
        if not isinstance(width, str):
            width = "100%"

        return {
            "url": src,
            "height": height,
            "width": width,
        }

    @staticmethod
    def infer_embed_height_from_type(content_type: str | None) -> int:
        if content_type == "playlist":
            return SOUNDCLOUD_OEMBED_DEFAULT_PLAYLIST_HEIGHT
        return SOUNDCLOUD_OEMBED_DEFAULT_TRACK_HEIGHT
