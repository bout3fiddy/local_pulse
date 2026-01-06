"""
Pricing Utilities - Normalization and Validation Functions

Purpose:
    Provides utility functions for normalizing and cleaning pricing data
    to ensure consistent storage and display across the application.

Functions:
    - parse_raw_pricing: Parses raw pricing strings/lists into structured dicts
    - normalize_pricing: Removes null values and normalizes pricing objects
"""

import json
import re
from typing import Any

from apps.shared.locale_data import CURRENCY_DATA
from apps.shared.settings import settings

# Build comprehensive symbol-to-currency map from locale_data
CURRENCY_SYMBOL_MAP: dict[str, str] = {}
for code, data in CURRENCY_DATA.items():
    symbol = data["symbol"]
    if symbol not in CURRENCY_SYMBOL_MAP:
        CURRENCY_SYMBOL_MAP[symbol] = code

# Default currency is configurable via shared settings.
# Falls back to USD as a neutral international default (not EUR which is region-specific).
DEFAULT_CURRENCY = settings.default_currency
DEFAULT_CURRENCY_SYMBOL = CURRENCY_DATA.get(DEFAULT_CURRENCY, {}).get("symbol", "$")

# Extended price pattern to match more currency symbols
# Matches: €, $, £, ¥, ₩, ₹, R$, kr, CHF, etc.
PRICE_PATTERN = re.compile(
    r"([€$£¥₩₹₺₴₽₦₱฿₫₪﷼]|R\$|C\$|A\$|HK\$|S\$|NZ\$|MX\$|kr|CHF|Rp|RM|Kč|zł)?\s*(\d+[.,]?\d*)",
    re.IGNORECASE,
)


def parse_raw_pricing(pricing: Any) -> dict[str, Any]:
    """
    Parse raw pricing data into a structured dict format.

    Handles various input formats:
    - String: "€12.50" → {"amount": 12.50, "currency": "EUR", "details": "€12.50"}
    - List: ["€10", "€15"] → {"min": 10, "max": 15, "currency": "EUR", "details": "€10 | €15"}
    - Dict: Passed through to normalize_pricing

    This function extracts numeric values and currency from strings,
    then delegates final cleanup to normalize_pricing.

    @param pricing: Raw pricing data (string, list, dict, or None)
    @type pricing: Any
    @return: Normalized pricing dictionary
    @rtype: dict[str, Any]

    Examples:
        >>> parse_raw_pricing("€12.50")
        {"amount": 12.50, "currency": "EUR", "details": "€12.50"}

        >>> parse_raw_pricing(["€10", "€15", "€20"])
        {"min": 10.0, "max": 20.0, "currency": "EUR", "details": "€10 | €15 | €20"}

        >>> parse_raw_pricing({"amount": 10, "currency": "EUR"})
        {"amount": 10, "currency": "EUR"}
    """
    if isinstance(pricing, str):
        stripped = pricing.strip()
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, (dict, list)):
                return parse_raw_pricing(parsed)
        return _parse_string_pricing(pricing)

    if isinstance(pricing, list):
        return _parse_list_pricing(pricing)

    if isinstance(pricing, dict):
        return normalize_pricing(pricing)

    return {}


def _parse_price_token(value: str) -> tuple[float | None, str | None]:
    match = PRICE_PATTERN.search(value)
    if not match:
        return None, None
    # Handle European decimal separator (comma instead of dot)
    amount_str = match.group(2).replace(",", ".")
    try:
        return float(amount_str), match.group(1) or None
    except ValueError:
        return None, None


def _parse_string_pricing(pricing_str: str) -> dict[str, Any]:
    if not pricing_str or not pricing_str.strip():
        return {}

    amount, currency_symbol = _parse_price_token(pricing_str)
    if amount is not None:
        currency = CURRENCY_SYMBOL_MAP.get(
            currency_symbol or DEFAULT_CURRENCY_SYMBOL,
            DEFAULT_CURRENCY,
        )
        return normalize_pricing(
            {
                "amount": amount,
                "currency": currency,
                "details": pricing_str.strip(),
            }
        )

    if "free" in pricing_str.strip().lower():
        return normalize_pricing({"free": True, "details": pricing_str.strip()})

    return {"details": pricing_str.strip()}


def _parse_list_pricing(pricing_list: list[Any]) -> dict[str, Any]:
    if not pricing_list:
        return {}

    prices: list[float] = []
    currency: str | None = None

    for price_str in pricing_list:
        if not isinstance(price_str, str):
            continue

        amount, currency_symbol = _parse_price_token(price_str)
        if amount is not None:
            prices.append(amount)
            if currency_symbol and currency is None:
                currency = CURRENCY_SYMBOL_MAP.get(currency_symbol, DEFAULT_CURRENCY)

    details = " | ".join(str(p) for p in pricing_list if p)

    if not prices:
        return {"details": details} if details else {}

    final_currency = currency or DEFAULT_CURRENCY

    if len(prices) == 1:
        result = {
            "amount": prices[0],
            "currency": final_currency,
            "details": details,
        }
    else:
        result = {
            "min": min(prices),
            "max": max(prices),
            "currency": final_currency,
            "details": details,
        }

    return normalize_pricing(result)


def normalize_pricing(pricing: Any) -> dict[str, Any]:
    """
    Normalize pricing data to a clean dict, removing null values.

    Rules:
    - If free is True, return {"free": True}
    - If amount is set (not None), return {"amount": ..., "currency": ...}
    - If min/max are both set (not None), return {"min": ..., "max": ..., "currency": ...}
    - Include details if present and non-empty
    - Remove all keys with None/null values

    @param pricing: Pricing data in various formats (dict, string, list, None)
    @type pricing: Any
    @return: Normalized pricing dictionary with null values removed
    @rtype: Dict[str, Any]

    @raise ValueError: If pricing is an invalid type that cannot be normalized

    Examples:
        >>> normalize_pricing({"free": True})
        {"free": True}

        >>> normalize_pricing({"amount": 10, "currency": "€", "min": None, "max": None})
        {"amount": 10, "currency": "€"}

        >>> normalize_pricing({"min": 5, "max": 10, "currency": "€", "amount": None})
        {"min": 5, "max": 10, "currency": "€"}

        >>> normalize_pricing({"details": "Donation based", "min": None, "max": None})
        {"details": "Donation based"}

        >>> normalize_pricing("Free entry")
        {"details": "Free entry"}

        >>> normalize_pricing(None)
        {}
    """
    # Handle None
    if pricing is None:
        return {}

    # Handle string pricing
    if isinstance(pricing, str):
        if pricing.strip():
            return {"details": pricing.strip()}
        return {}

    # Handle list pricing (convert to details)
    if isinstance(pricing, list):
        if pricing:
            details_str = ", ".join(str(item) for item in pricing if item is not None)
            if details_str:
                return {"details": details_str}
        return {}

    # Handle dict pricing
    if isinstance(pricing, dict):
        normalized = {}

        # If free is True, return just free flag
        if pricing.get("free") is True:
            normalized["free"] = True
            # Still include currency if present
            if pricing.get("currency"):
                normalized["currency"] = pricing["currency"]
            return normalized

        # Check for amount (not None)
        amount = pricing.get("amount")
        if amount is not None:
            normalized["amount"] = amount
            if pricing.get("currency"):
                normalized["currency"] = pricing["currency"]

        # Check for min/max (both must be not None)
        min_price = pricing.get("min")
        max_price = pricing.get("max")
        if min_price is not None and max_price is not None:
            normalized["min"] = min_price
            normalized["max"] = max_price
            if pricing.get("currency"):
                normalized["currency"] = pricing["currency"]

        # Include details if present and non-empty
        details = pricing.get("details")
        if details and isinstance(details, str) and details.strip():
            normalized["details"] = details.strip()

        return normalized

    # Invalid type - return empty dict
    return {}
