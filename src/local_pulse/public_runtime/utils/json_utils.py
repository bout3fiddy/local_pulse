"""JSON parsing and coercion helpers for frontend backend."""

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def coerce_json_object(
    raw_value: Any,
    *,
    field_name: str,
    record_id: str | None = None,
    logger: logging.Logger | None = None,
) -> dict[str, Any] | None:
    if isinstance(raw_value, dict):
        return raw_value
    if not isinstance(raw_value, str):
        return None

    try:
        parsed = json.loads(raw_value)
    except json.JSONDecodeError as exc:
        if logger is not None:
            logger.warning(
                "Failed to parse %s for record_id=%s: %s",
                field_name,
                record_id,
                exc,
            )
        return None

    return parsed if isinstance(parsed, dict) else None


def parse_json_field(json_text: Any | None) -> dict[str, Any] | list[Any] | None:
    if not json_text:
        return None

    if isinstance(json_text, (dict, list)):
        if isinstance(json_text, dict) and not any(json_text.values()):
            return None
        if isinstance(json_text, list) and not json_text:
            return None
        return json_text

    if isinstance(json_text, str):
        if json_text in {"{}", "null"}:
            return None
        try:
            parsed = json.loads(json_text)
            if not parsed:
                return None
            if isinstance(parsed, dict) and not any(parsed.values()):
                return None
            return parsed
        except (json.JSONDecodeError, TypeError) as exc:
            logger.warning("Failed to parse JSON: %s... Error: %s", json_text[:100], exc)
            return None

    return None


def flatten_url_list(value: Any | None) -> list[str] | None:
    if not value:
        return None

    if isinstance(value, list):
        flat_urls: list[str] = []
        for item in value:
            if isinstance(item, list):
                flat_urls.extend([str(url) for url in item])
            else:
                flat_urls.append(str(item))
        return flat_urls if flat_urls else None

    parsed = parse_json_field(value)
    if isinstance(parsed, list):
        return [str(url) for url in parsed]

    return None
