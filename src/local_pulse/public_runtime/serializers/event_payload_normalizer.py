"""Normalize event-related payloads once at the boundary.

Converts legacy field variants into canonical shapes so downstream consumers
can read one field name without or-chains or multi-key probing.

Canonical field names:
  Google Places:
    addressComponents  (list[dict])  — each component uses ``longText``
    formattedAddress   (str)
  Search blob:
    pricing            (Any)         — ``price`` is aliased to ``pricing``
  Spotify payload:
    top_tracks         (list)        — unwrapped from ``{"tracks": [...]}``
    albums             (list)        — unwrapped from ``{"items": [...]}``
    followers          (int)         — unwrapped from ``{"total": N}``
"""

from typing import Any

# ---------------------------------------------------------------------------
# Google Places
# ---------------------------------------------------------------------------


def _normalize_address_component(component: dict[str, Any]) -> dict[str, Any]:
    """Ensure each address component uses ``longText`` as the canonical field."""
    if "longText" not in component:
        component["longText"] = component.get("longName") or component.get("long_name")
    return component


def normalize_google_places(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a Google Places payload to canonical field names.

    After normalization:
    - ``addressComponents`` always exists (may be empty list)
    - ``formattedAddress`` always exists (may be empty string)
    - Each address component has ``longText``
    """
    places = dict(raw)

    # Merge address_components (old) into addressComponents (canonical)
    components = places.get("addressComponents") or places.get("address_components") or []
    if isinstance(components, list):
        components = [
            _normalize_address_component(dict(c)) for c in components if isinstance(c, dict)
        ]
    else:
        components = []
    places["addressComponents"] = components

    # Merge address (old) into formattedAddress (canonical)
    formatted = places.get("formattedAddress") or places.get("address") or ""
    places["formattedAddress"] = formatted

    return places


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
