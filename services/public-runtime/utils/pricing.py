"""Pricing helpers for frontend serializers."""

from __future__ import annotations

from typing import Any

from local_pulse.pipeline.parsing.pricing_utils import parse_raw_pricing


def build_pricing_summary(pricing: Any) -> dict[str, Any] | None:
    if pricing is None:
        return None

    if isinstance(pricing, str):
        normalized = parse_raw_pricing(pricing)
        summary = _extract_numeric_summary(normalized)
        if summary:
            if "free" in pricing.lower():
                summary["free"] = True
            return summary
        if "free" in pricing.lower():
            return {"free": True}
        return None

    normalized = parse_raw_pricing(pricing)
    summary = _extract_numeric_summary(normalized)
    return summary if summary else None


def _extract_numeric_summary(pricing: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(pricing, dict):
        return {}

    summary: dict[str, Any] = {}
    is_free = pricing.get("free") is True
    has_numeric = False
    if is_free:
        summary["free"] = True

    if "amount" in pricing:
        amount = pricing["amount"]
        if is_free or amount != 0:
            summary["amount"] = amount
            has_numeric = True
    if "min" in pricing and "max" in pricing:
        min_price = pricing["min"]
        max_price = pricing["max"]
        if is_free or not (min_price == 0 and max_price == 0):
            summary["min"] = min_price
            summary["max"] = max_price
            has_numeric = True
    if "currency" in pricing and (has_numeric or is_free):
        summary["currency"] = pricing["currency"]

    return summary
