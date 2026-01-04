"""
Photon Extractor - OpenStreetMap-based venue lookup.

Purpose:
    Query a self-hosted Photon geocoder instance and normalize
    OpenStreetMap results for venue resolution.

Design Notes:
    - Uses HTTP GET against the /api endpoint (text search).
    - Returns normalized dicts with shared keys (name, address, city, location).
    - Cost tracking is recorded as zero-cost (self-hosted service).
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from apps.enrichment.extractors.base_extractor import BaseAPIExtractor, ConfigurationError
from apps.enrichment.utils.cost_calculator import APIProvider
from apps.shared.constants import (
    HTTP_OK,
    PHOTON_DEFAULT_MAX_RESULTS,
    PHOTON_DEFAULT_TIMEOUT_SECONDS,
)
from apps.shared.http_client import async_http_client
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

PHOTON_SEARCH_PATH = "/api"


class PhotonExtractorError(Exception):
    """Base exception for Photon extraction failures."""

    pass


class PhotonRequestError(PhotonExtractorError):
    """Raised when Photon API request fails."""

    pass


class PhotonExtractor(BaseAPIExtractor):
    """Photon geocoder extractor for venue lookup."""

    def __init__(
        self,
        api_url: str | None = None,
        timeout: float = PHOTON_DEFAULT_TIMEOUT_SECONDS,
        language: str | None = None,
    ) -> None:
        super().__init__(provider=APIProvider.PHOTON, timeout=timeout)

        resolved_url = api_url or settings.photon_api_url
        self.api_url = resolved_url.rstrip("/") if resolved_url else ""
        self.language = language if language is not None else settings.photon_language

        self._validate_config()

        logger.info("Initialized Photon extractor with base URL: %s", self.api_url)

    def _validate_config(self) -> None:
        if not self.api_url:
            raise ConfigurationError(
                "Photon API URL required. Set PHOTON_API_URL or pass api_url parameter."
            )

    async def search_places(
        self,
        query: str,
        max_results: int = PHOTON_DEFAULT_MAX_RESULTS,
        *,
        language: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Search for places using Photon text search.

        @param query: Text search query
        @param max_results: Max results to return
        @param language: Optional language hint (e.g., en, nl)
        @param lat: Optional latitude bias
        @param lon: Optional longitude bias
        @return: List of normalized place dicts
        """
        if not query or not query.strip():
            logger.warning("Empty query provided to Photon; returning empty results")
            return []

        requested_limit = max(1, max_results)
        limit = min(requested_limit, PHOTON_DEFAULT_MAX_RESULTS)

        params: dict[str, Any] = {
            "q": query,
            "limit": limit,
        }
        lang = language or self.language
        if lang:
            params["lang"] = lang
        if lat is not None and lon is not None:
            params["lat"] = lat
            params["lon"] = lon

        url = f"{self.api_url}{PHOTON_SEARCH_PATH}"

        try:
            with self._cost_tracking_context(
                operation="search",
                cost_calculator=self.cost_tracker.calculate_photon_cost,
                api_calls=1,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            ):
                async with async_http_client(timeout=self.timeout) as client:
                    response = await client.get(url, params=params)
                    if response.status_code != HTTP_OK:
                        raise PhotonRequestError(
                            f"Photon returned HTTP {response.status_code} for query '{query}'"
                        )
                    data = response.json()
                    return self._parse_response(data)

        except (httpx.RequestError, httpx.HTTPStatusError) as e:
            logger.warning("Photon request failed for '%s': %s", query, e)
            raise PhotonRequestError(str(e)) from e

    def _parse_response(self, response_data: dict[str, Any]) -> list[dict[str, Any]]:
        """Parse Photon response payload into normalized dicts."""
        features = response_data.get("features", [])
        if not isinstance(features, list):
            return []

        places: list[dict[str, Any]] = []
        for feature in features:
            if not isinstance(feature, dict):
                continue

            properties = feature.get("properties", {})
            geometry = feature.get("geometry", {})
            coordinates = geometry.get("coordinates", []) if isinstance(geometry, dict) else []

            longitude = coordinates[0] if len(coordinates) > 1 else None
            latitude = coordinates[1] if len(coordinates) > 1 else None

            name = properties.get("name") or properties.get("housename") or properties.get("street")
            street = properties.get("street")
            house_number = properties.get("housenumber")
            postcode = properties.get("postcode")
            city = (
                properties.get("city")
                or properties.get("town")
                or properties.get("village")
                or properties.get("municipality")
            )
            state = properties.get("state")
            country = properties.get("country")

            address_parts: list[str] = []
            if street:
                street_line = f"{street} {house_number}".strip() if house_number else street
                address_parts.append(street_line)
            if city:
                city_line = f"{postcode} {city}".strip() if postcode else city
                address_parts.append(city_line)
            if state and state not in address_parts:
                address_parts.append(state)
            if country:
                address_parts.append(country)

            address = ", ".join([part for part in address_parts if part])

            place: dict[str, Any] = {
                "name": name or "",
                "address": address,
                "city": city,
                "postcode": postcode,
                "country": country,
                "country_code": properties.get("countrycode"),
                "osm_id": properties.get("osm_id"),
                "osm_type": properties.get("osm_type"),
                "osm_key": properties.get("osm_key"),
                "osm_value": properties.get("osm_value"),
                "provider": APIProvider.PHOTON.value,
            }

            if latitude is not None and longitude is not None:
                place["location"] = {"latitude": latitude, "longitude": longitude}

            website = properties.get("website") or properties.get("contact:website")
            phone = properties.get("phone") or properties.get("contact:phone")
            if website:
                place["website"] = website
            if phone:
                place["phone"] = phone

            places.append(place)

        return places
