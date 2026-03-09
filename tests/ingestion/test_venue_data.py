"""Tests for VenueData normalization and merge semantics."""

import json

from local_pulse.ingestion.core.types import IngestionMetadata
from local_pulse.ingestion.core.venue_data import VenueData


class TestVenueDataFromValue:
    """VenueData.from_value should normalize heterogeneous inputs."""

    def test_none_returns_empty(self) -> None:
        assert VenueData.from_value(None).values is None

    def test_empty_dict_returns_empty(self) -> None:
        assert VenueData.from_value({}).values is None

    def test_dict_with_values(self) -> None:
        result = VenueData.from_value({"address": "123 Main", "place_id": "abc"})
        assert result.values == {"address": "123 Main", "place_id": "abc"}

    def test_dict_strips_none_values(self) -> None:
        result = VenueData.from_value({"address": "123 Main", "place_id": None})
        assert result.values == {"address": "123 Main"}

    def test_json_string_parsed(self) -> None:
        raw = json.dumps({"address": "Amsterdam", "place_id": "xyz"})
        result = VenueData.from_value(raw)
        assert result.values == {"address": "Amsterdam", "place_id": "xyz"}

    def test_invalid_json_string_returns_empty(self) -> None:
        result = VenueData.from_value("{broken")
        assert result.values is None

    def test_sequence_of_pairs(self) -> None:
        result = VenueData.from_value([["address", "Berlin"], ["place_id", "def"]])
        assert result.values == {"address": "Berlin", "place_id": "def"}

    def test_sequence_with_none_values(self) -> None:
        result = VenueData.from_value([["address", None], ["place_id", "abc"]])
        assert result.values == {"place_id": "abc"}

    def test_malformed_sequence_returns_empty(self) -> None:
        result = VenueData.from_value(["broken"])
        assert result.values is None

    def test_unexpected_type_returns_empty(self) -> None:
        result = VenueData.from_value(42)
        assert result.values is None

    def test_empty_string_returns_empty(self) -> None:
        result = VenueData.from_value("")
        assert result.values is None

    def test_tuple_of_pairs(self) -> None:
        result = VenueData.from_value((("a", "1"), ("b", "2")))
        assert result.values == {"a": "1", "b": "2"}


class TestVenueDataFromMetadata:
    """VenueData.from_metadata should build venue dict from IngestionMetadata."""

    def test_empty_metadata_returns_empty(self) -> None:
        metadata = IngestionMetadata()
        assert VenueData.from_metadata(metadata).values is None

    def test_location_hint_only(self) -> None:
        metadata = IngestionMetadata(location_hint="Amsterdam, Netherlands")
        result = VenueData.from_metadata(metadata)
        assert result.values is not None
        assert result.values["address"] == "Amsterdam, Netherlands"
        assert result.values["place_id"] == ""

    def test_place_id_only(self) -> None:
        metadata = IngestionMetadata(venue_place_id="ChIJ123")
        result = VenueData.from_metadata(metadata)
        assert result.values is not None
        assert result.values["place_id"] == "ChIJ123"
        assert result.values["address"] == ""


class TestVenueDataMergeMissing:
    """VenueData.merge_missing should fill gaps without overwriting."""

    def test_incoming_fills_missing_keys(self) -> None:
        existing = VenueData(values={"address": "Old City"})
        incoming = VenueData(values={"address": "New City", "place_id": "abc"})
        merged = existing.merge_missing(incoming)
        assert merged.values == {"address": "Old City", "place_id": "abc"}

    def test_incoming_none_returns_existing(self) -> None:
        existing = VenueData(values={"address": "Old City"})
        incoming = VenueData(values=None)
        merged = existing.merge_missing(incoming)
        assert merged.values == {"address": "Old City"}

    def test_existing_none_returns_incoming(self) -> None:
        existing = VenueData(values=None)
        incoming = VenueData(values={"address": "New City"})
        merged = existing.merge_missing(incoming)
        assert merged.values == {"address": "New City"}

    def test_both_none_returns_empty(self) -> None:
        merged = VenueData(values=None).merge_missing(VenueData(values=None))
        assert merged.values is None

    def test_incoming_empty_value_not_merged(self) -> None:
        existing = VenueData(values={"address": "Old"})
        incoming = VenueData(values={"address": "", "place_id": "new"})
        merged = existing.merge_missing(incoming)
        assert merged.values == {"address": "Old", "place_id": "new"}


class TestVenueDataProperties:
    """VenueData address property and to_json."""

    def test_address_property(self) -> None:
        data = VenueData(values={"address": "123 Main St"})
        assert data.address == "123 Main St"

    def test_address_none_when_missing(self) -> None:
        data = VenueData(values={"place_id": "abc"})
        assert data.address is None

    def test_address_none_when_empty(self) -> None:
        data = VenueData(values={"address": ""})
        assert data.address is None

    def test_address_none_when_no_values(self) -> None:
        data = VenueData(values=None)
        assert data.address is None

    def test_to_json(self) -> None:
        data = VenueData(values={"address": "Test"})
        assert json.loads(data.to_json()) == {"address": "Test"}

    def test_to_json_none(self) -> None:
        data = VenueData(values=None)
        assert data.to_json() is None
