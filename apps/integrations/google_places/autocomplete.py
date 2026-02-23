"""
Google Places Autocomplete (New) Extractor.

Purpose:
    Fetches place predictions using the Places Autocomplete (New) endpoint.
    Returns minimal place data (place_id, displayName, formattedAddress) for
    user-driven venue selection without full venue resolution.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, ValidationError

from apps.integrations.extractors.base import APIRequestError, BaseAPIExtractor
from apps.pipeline.metrics.cost_calculator import APIProvider
from apps.shared.constants import GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS
from apps.shared.http_client import async_http_client
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

DEFAULT_FIELD_MASK = (
    "suggestions.placePrediction.placeId,"
    "suggestions.placePrediction.structuredFormat,"
    "suggestions.placePrediction.text"
)


class AutocompleteText(BaseModel):
    model_config = ConfigDict(extra="ignore")
    text: str | None = None


class AutocompleteStructuredFormat(BaseModel):
    model_config = ConfigDict(extra="ignore")
    main_text: AutocompleteText | None = Field(
        default=None, validation_alias=AliasChoices("mainText", "main_text")
    )
    secondary_text: AutocompleteText | None = Field(
        default=None, validation_alias=AliasChoices("secondaryText", "secondary_text")
    )


class AutocompletePlacePrediction(BaseModel):
    model_config = ConfigDict(extra="ignore")
    place_id: str | None = Field(default=None, validation_alias=AliasChoices("placeId", "place_id"))
    structured_format: AutocompleteStructuredFormat | None = Field(
        default=None, validation_alias=AliasChoices("structuredFormat", "structured_format")
    )
    text: AutocompleteText | None = None


class AutocompleteSuggestion(BaseModel):
    model_config = ConfigDict(extra="ignore")
    place_prediction: AutocompletePlacePrediction = Field(
        ..., validation_alias=AliasChoices("placePrediction", "place_prediction")
    )


class AutocompleteResponsePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    suggestions: list[AutocompleteSuggestion] = Field(default_factory=list)


class GooglePlacesAutocompleteExtractor(BaseAPIExtractor):
    """Google Places Autocomplete (New) extractor."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout: float = GOOGLE_PLACES_DEFAULT_TIMEOUT_SECONDS,
        api_url: str | None = None,
    ) -> None:
        super().__init__(provider=APIProvider.GOOGLE_PLACES, timeout=timeout)
        self.api_key = api_key or settings.google_places_api_key
        self.api_url = api_url or settings.google_places_autocomplete_api_url
        self._validate_config()

    def _validate_config(self) -> None:
        if not self.api_key:
            raise APIRequestError("Google Places API key required for autocomplete")
        if not self.api_url:
            raise APIRequestError("Google Places autocomplete API URL is not configured")

    def _build_headers(self, field_mask: str) -> dict[str, str]:
        return {
            "X-Goog-Api-Key": self.api_key or "",
            "X-Goog-FieldMask": field_mask,
        }

    def _build_payload(self, query: str) -> dict[str, Any]:
        return {"input": query}

    def _parse_predictions(self, data: dict[str, Any]) -> list[dict[str, Any]]:
        suggestions = data.get("suggestions", [])
        results: list[dict[str, Any]] = []

        for suggestion in suggestions:
            if not isinstance(suggestion, dict):
                continue

            prediction = suggestion.get("placePrediction") or suggestion.get("place_prediction")
            if not isinstance(prediction, dict):
                continue

            place_id = prediction.get("placeId") or prediction.get("place_id")
            structured = prediction.get("structuredFormat") or prediction.get("structured_format")
            if not isinstance(structured, dict):
                structured = {}

            main_text = structured.get("mainText") or structured.get("main_text") or {}
            secondary_text = (
                structured.get("secondaryText") or structured.get("secondary_text") or {}
            )

            name = main_text.get("text") if isinstance(main_text, dict) else str(main_text)
            address = (
                secondary_text.get("text")
                if isinstance(secondary_text, dict)
                else str(secondary_text)
            )

            text_block = prediction.get("text") or {}
            if not name and isinstance(text_block, dict):
                name = text_block.get("text", "")

            place: dict[str, Any] = {
                "id": place_id,
                "displayName": {"text": name} if name else None,
                "formattedAddress": address or "",
            }

            results.append(place)

        return results

    async def autocomplete(
        self,
        *,
        query: str,
        max_results: int | None = None,
        field_mask: str = DEFAULT_FIELD_MASK,
        poster_id: str | None = None,
        run_id: str | None = None,
        stage: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Fetch autocomplete predictions for a query.

        @param query: User input string
        @param max_results: Optional max results to return
        @param field_mask: Fields to return
        @return: List of normalized place dicts
        """
        if not query or not query.strip():
            logger.warning("Empty query provided to autocomplete")
            return []

        payload = self._build_payload(query)

        try:
            with self._cost_tracking_context(
                operation="autocomplete",
                cost_calculator=self.cost_tracker.calculate_google_places_cost,
                api_calls=1,
                poster_id=poster_id,
                run_id=run_id,
                stage=stage,
            ):
                headers = self._build_headers(field_mask)
                async with async_http_client(timeout=self.timeout) as client:
                    response = await client.post(self.api_url, headers=headers, json=payload)
                    response.raise_for_status()
                    data = response.json()

            try:
                validated = AutocompleteResponsePayload.model_validate(data)
            except ValidationError as exc:
                logger.error("Autocomplete response validation failed: %s", exc)
                raise APIRequestError(
                    "Google Places autocomplete response schema is invalid"
                ) from exc

            places = self._parse_predictions(validated.model_dump(by_alias=True))
            if max_results is not None:
                return places[:max_results]
            return places
        except APIRequestError:
            raise
        except httpx.HTTPError as exc:
            logger.error("Autocomplete HTTP request failed: %s", exc, exc_info=True)
            raise APIRequestError("Google Places autocomplete request failed") from exc
        except Exception as exc:
            logger.error("Autocomplete request failed unexpectedly: %s", exc, exc_info=True)
            raise APIRequestError("Google Places autocomplete failed unexpectedly") from exc


__all__ = ["GooglePlacesAutocompleteExtractor"]
