"""Normalize event-related payloads once at the boundary.

Converts legacy field variants into canonical shapes so downstream consumers
can read one field name without or-chains or multi-key probing.

Canonical field names:
  Search blob:
    pricing            (Any)         — ``price`` is aliased to ``pricing``
"""

from typing import Any


def normalize_search_blob_pricing(search_blob: dict[str, Any]) -> Any:
    """Return the canonical pricing value from a search blob."""
    return search_blob.get("pricing") or search_blob.get("price")
