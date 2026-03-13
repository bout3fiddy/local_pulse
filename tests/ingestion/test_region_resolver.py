"""Tests for region resolution from location hints and venue data."""

from unittest.mock import patch

from local_pulse.ingestion.core.poster_repository import derive_region, extract_region_from_hint
from local_pulse.shared.constants import UNKNOWN_REGION


class TestExtractRegionFromHint:
    """extract_region_from_hint should resolve country codes from location strings."""

    def test_none_returns_none(self) -> None:
        assert extract_region_from_hint(None) is None

    def test_empty_string_returns_none(self) -> None:
        with patch(
            "local_pulse.ingestion.core.poster_repository.get_country_code",
            return_value=None,
        ):
            assert extract_region_from_hint("") is None

    def test_single_country(self) -> None:
        with patch(
            "local_pulse.ingestion.core.poster_repository.get_country_code",
            return_value="US",
        ):
            assert extract_region_from_hint("United States") == "US"

    def test_comma_separated_picks_rightmost(self) -> None:
        """Should try from the right, returning the first country code match."""

        def mock_get_country_code(part: str) -> str | None:
            return {"Netherlands": "NL"}.get(part)

        with patch(
            "local_pulse.ingestion.core.poster_repository.get_country_code",
            side_effect=mock_get_country_code,
        ):
            assert extract_region_from_hint("Amsterdam, Netherlands") == "NL"


class TestDeriveRegion:
    """derive_region should combine location_hint and venue data for resolution."""

    def test_returns_unknown_when_no_inputs(self) -> None:
        with patch(
            "local_pulse.ingestion.core.poster_repository.get_country_code",
            return_value=None,
        ):
            assert derive_region(None, None) == UNKNOWN_REGION

    def test_uses_location_hint(self) -> None:
        with patch(
            "local_pulse.ingestion.core.poster_repository.get_country_code",
            return_value="DE",
        ):
            assert derive_region("Berlin, Germany", None) == "DE"

    def test_falls_back_to_venue_address(self) -> None:
        """When location_hint yields nothing, venue address should be tried."""

        def mock_get_country_code(part: str) -> str | None:
            return {"France": "FR"}.get(part)

        with patch(
            "local_pulse.ingestion.core.poster_repository.get_country_code",
            side_effect=mock_get_country_code,
        ):
            result = derive_region(None, {"address": "Paris, France"})
            assert result == "FR"

    def test_returns_unknown_when_nothing_resolves(self) -> None:
        with patch(
            "local_pulse.ingestion.core.poster_repository.get_country_code",
            return_value=None,
        ):
            assert derive_region("Unknown Place", {"address": "Nowhere"}) == UNKNOWN_REGION
