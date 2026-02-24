"""Shared JSON object coercion helpers for frontend routes."""

from __future__ import annotations

import json
import logging
from typing import Any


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
