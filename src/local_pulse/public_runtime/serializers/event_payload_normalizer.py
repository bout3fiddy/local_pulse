"""Normalize event-related payloads once at the boundary.

Converts legacy field variants into canonical shapes so downstream consumers
can read one field name without or-chains or multi-key probing.

Canonical field names:
  Search blob:
    pricing            (Any)         — ``price`` is aliased to ``pricing``
  Spotify payload:
    top_tracks         (list)        — unwrapped from ``{"tracks": [...]}``
    albums             (list)        — unwrapped from ``{"items": [...]}``
    followers          (int)         — unwrapped from ``{"total": N}``
"""

from typing import Any

# ---------------------------------------------------------------------------
# Search blob
# ---------------------------------------------------------------------------


def normalize_search_blob_pricing(search_blob: dict[str, Any]) -> Any:
    """Return the canonical pricing value from a search blob."""
    return search_blob.get("pricing") or search_blob.get("price")


# ---------------------------------------------------------------------------
# Spotify
# ---------------------------------------------------------------------------


def normalize_spotify_fields(spotify: dict[str, Any]) -> dict[str, Any]:
    """Flatten nested Spotify field variants into canonical shapes.

    After normalization:
    - ``top_tracks`` is always a list
    - ``albums`` is always a list
    - ``followers`` is always an int
    """
    result = dict(spotify)

    top_tracks = result.get("top_tracks", [])
    if isinstance(top_tracks, dict):
        top_tracks = top_tracks.get("tracks", [])
    result["top_tracks"] = top_tracks

    albums = result.get("albums", [])
    if isinstance(albums, dict):
        albums = albums.get("items", [])
    result["albums"] = albums

    followers = result.get("followers", 0)
    if isinstance(followers, dict):
        followers = followers.get("total", 0)
    result["followers"] = followers

    return result
