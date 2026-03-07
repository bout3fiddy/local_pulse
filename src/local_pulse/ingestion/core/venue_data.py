"""Venue data normalization and merge semantics."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from local_pulse.ingestion.core.types import IngestionMetadata
from local_pulse.shared.maps_url_builder import build_google_maps_url

logger = logging.getLogger(__name__)

VENUE_ITEM_PAIR_LENGTH = 2
GOOGLE_PLACES_PROVIDER = "google_places_autocomplete"


@dataclass(frozen=True)
class VenueData:
    """Typed helper for venue metadata normalization and merge semantics."""

    values: dict[str, str] | None

    @classmethod
    def from_value(cls, value: object) -> VenueData:
        if not value:
            return cls(values=None)

        if isinstance(value, dict):
            normalized = {str(key): str(val) for key, val in value.items() if val is not None}
            return cls(values=normalized or None)

        if isinstance(value, str):
            try:
                return cls.from_value(json.loads(value))
            except (json.JSONDecodeError, TypeError, ValueError):
                logger.warning("Unable to parse venue_data JSON: %s", value)
                return cls(values=None)

        if isinstance(value, (list, tuple)):
            if not all(
                isinstance(item, (list, tuple)) and len(item) == VENUE_ITEM_PAIR_LENGTH
                for item in value
            ):
                logger.warning("Unexpected venue_data sequence type: %s", type(value))
                return cls(values=None)
            normalized = {
                str(key): str(mapped_value)
                for key, mapped_value in value
                if mapped_value is not None
            }
            return cls(values=normalized or None)

        logger.warning("Unexpected venue_data type: %s", type(value))
        return cls(values=None)

    @classmethod
    def from_metadata(cls, metadata: IngestionMetadata) -> VenueData:
        if not metadata.location_hint and not metadata.venue_place_id:
            return cls(values=None)

        maps_url = build_google_maps_url(
            None,
            metadata.location_hint,
            metadata.venue_place_id,
        )
        return cls(
            values={
                "address": metadata.location_hint or "",
                "place_id": metadata.venue_place_id or "",
                "google_maps_uri": maps_url or "",
                "provider": GOOGLE_PLACES_PROVIDER,
            }
        )

    def merge_missing(self, incoming: VenueData) -> VenueData:
        existing_values = self.values
        incoming_values = incoming.values
        if not incoming_values:
            return self
        if not existing_values:
            return incoming

        merged = dict(existing_values)
        for key, value in incoming_values.items():
            if not value:
                continue
            if not merged.get(key):
                merged[key] = value
        return VenueData(values=merged)

    @property
    def address(self) -> str | None:
        if not self.values:
            return None
        address = self.values.get("address")
        return address or None

    def to_json(self) -> str | None:
        return json.dumps(self.values) if self.values else None
