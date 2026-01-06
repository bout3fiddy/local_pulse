"""Pricing helpers for frontend serializers."""

from __future__ import annotations

from typing import Any

from apps.enrichment.utils.pricing_utils import parse_raw_pricing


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
    if pricing.get("free") is True:
        summary["free"] = True

    if "amount" in pricing:
        summary["amount"] = pricing["amount"]
    if "min" in pricing and "max" in pricing:
        summary["min"] = pricing["min"]
        summary["max"] = pricing["max"]
    if "currency" in pricing:
        summary["currency"] = pricing["currency"]

    return summary
