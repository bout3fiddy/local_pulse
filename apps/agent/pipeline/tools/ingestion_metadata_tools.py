from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from apps.ingestion.api.requests import UploadRequest

CAMEL_TO_SNAKE = {
    "userProvidedUrls": "user_provided_urls",
    "locationHint": "location_hint",
    "venuePlaceId": "venue_place_id",
    "extraContext": "extra_context",
    "ticketingUrl": "ticketing_url",
}

ALLOWED_FIELDS = {
    "user_provided_urls",
    "location_hint",
    "venue_place_id",
    "extra_context",
    "ticketing_url",
}


def _normalize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    normalized: dict[str, Any] = {}
    for key, value in payload.items():
        if key in CAMEL_TO_SNAKE:
            normalized[CAMEL_TO_SNAKE[key]] = value
        elif key in ALLOWED_FIELDS:
            normalized[key] = value
    return normalized


def validate_inputs(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    normalized = _normalize_payload(payload)
    try:
        model = UploadRequest.model_validate(normalized)
    except ValidationError as exc:
        errors = [
            {"loc": error.get("loc", ()), "msg": error.get("msg", "Invalid value")}
            for error in exc.errors()
        ]
        return {"valid": False, "errors": errors, "normalized": None}
    return {"valid": True, "errors": [], "normalized": model.model_dump()}


__all__ = ["validate_inputs"]
