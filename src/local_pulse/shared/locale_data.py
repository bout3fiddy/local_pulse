"""
Internationalized locale data with asset-backed loading.

This module keeps the same public constants/functions as before while loading
large static maps from a versioned JSON asset.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

LOCALE_DATA_ASSET_PATH = Path(__file__).resolve().parent / "data" / "locale_data.v1.json"
LOCALE_DATA_SCHEMA_VERSION = 1
REQUIRED_LOCALE_KEYS = frozenset(
    {
        "schema_version",
        "country_data",
        "currency_data",
        "street_indicators",
        "articles",
        "weekday_names",
        "month_names",
        "recurrence_keywords",
    }
)

DEFAULT_UNKNOWN_COUNTRY_CURRENCY = "USD"
DEFAULT_UNKNOWN_COUNTRY_TIMEZONE = "UTC"


def _require_mapping(value: Any, *, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise RuntimeError(f"Locale asset key '{name}' must be an object")
    return value


def _require_str(value: Any, *, name: str) -> str:
    if not isinstance(value, str):
        raise RuntimeError(f"Locale asset key '{name}' must be a string")
    return value


def _require_str_list(value: Any, *, name: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise RuntimeError(f"Locale asset key '{name}' must be an array of strings")
    return value


@lru_cache(maxsize=1)
def _load_locale_payload() -> dict[str, Any]:
    try:
        with LOCALE_DATA_ASSET_PATH.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except OSError as exc:
        raise RuntimeError(f"Failed to read locale asset: {LOCALE_DATA_ASSET_PATH}") from exc
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Locale asset is not valid JSON: {LOCALE_DATA_ASSET_PATH}") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("Locale asset root must be an object")

    missing_keys = REQUIRED_LOCALE_KEYS.difference(payload.keys())
    if missing_keys:
        missing = ", ".join(sorted(missing_keys))
        raise RuntimeError(f"Locale asset missing required keys: {missing}")

    schema_version = payload.get("schema_version")
    if schema_version != LOCALE_DATA_SCHEMA_VERSION:
        raise RuntimeError(
            "Locale asset schema mismatch: "
            f"expected {LOCALE_DATA_SCHEMA_VERSION}, got {schema_version}"
        )
    return payload


def _build_country_data(raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
    country_data: dict[str, dict[str, Any]] = {}
    for country_code, value in raw.items():
        if not isinstance(country_code, str):
            raise RuntimeError("Locale asset country code keys must be strings")
        entry = _require_mapping(value, name=f"country_data.{country_code}")
        country_data[country_code.upper()] = {
            "name": _require_str(entry.get("name"), name=f"country_data.{country_code}.name"),
            "names": _require_str_list(
                entry.get("names"), name=f"country_data.{country_code}.names"
            ),
            "currency": _require_str(
                entry.get("currency"), name=f"country_data.{country_code}.currency"
            ),
            "default_timezone": _require_str(
                entry.get("default_timezone"),
                name=f"country_data.{country_code}.default_timezone",
            ),
            "languages": _require_str_list(
                entry.get("languages"), name=f"country_data.{country_code}.languages"
            ),
        }
    return country_data


def _build_currency_data(raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
    currency_data: dict[str, dict[str, Any]] = {}
    for currency_code, value in raw.items():
        if not isinstance(currency_code, str):
            raise RuntimeError("Locale asset currency code keys must be strings")
        entry = _require_mapping(value, name=f"currency_data.{currency_code}")
        decimal_places = entry.get("decimal_places")
        symbol_before = entry.get("symbol_before")
        if not isinstance(decimal_places, int):
            raise RuntimeError(
                f"Locale asset key 'currency_data.{currency_code}.decimal_places' must be an integer"
            )
        if not isinstance(symbol_before, bool):
            raise RuntimeError(
                f"Locale asset key 'currency_data.{currency_code}.symbol_before' must be a boolean"
            )
        currency_data[currency_code.upper()] = {
            "symbol": _require_str(
                entry.get("symbol"), name=f"currency_data.{currency_code}.symbol"
            ),
            "name": _require_str(entry.get("name"), name=f"currency_data.{currency_code}.name"),
            "decimal_places": decimal_places,
            "symbol_before": symbol_before,
        }
    return currency_data


def _build_frozenset_map(raw: dict[str, Any], *, key_name: str) -> dict[str, frozenset[str]]:
    result: dict[str, frozenset[str]] = {}
    for language, value in raw.items():
        if not isinstance(language, str):
            raise RuntimeError(f"Locale asset {key_name} keys must be strings")
        result[language] = frozenset(_require_str_list(value, name=f"{key_name}.{language}"))
    return result


def _build_weekday_names(raw: dict[str, Any]) -> dict[str, dict[str, int]]:
    weekday_names: dict[str, dict[str, int]] = {}
    for language, value in raw.items():
        if not isinstance(language, str):
            raise RuntimeError("Locale asset weekday_names keys must be strings")
        weekdays_raw = _require_mapping(value, name=f"weekday_names.{language}")
        weekdays: dict[str, int] = {}
        for weekday_name, weekday_number in weekdays_raw.items():
            if not isinstance(weekday_name, str) or not isinstance(weekday_number, int):
                raise RuntimeError(f"Locale asset weekday_names.{language} must map string->int")
            weekdays[weekday_name] = weekday_number
        weekday_names[language] = weekdays
    return weekday_names


def _build_recurrence_keywords(raw: dict[str, Any]) -> dict[str, dict[str, str]]:
    recurrence_keywords: dict[str, dict[str, str]] = {}
    for language, value in raw.items():
        if not isinstance(language, str):
            raise RuntimeError("Locale asset recurrence_keywords keys must be strings")
        keywords_raw = _require_mapping(value, name=f"recurrence_keywords.{language}")
        keywords: dict[str, str] = {}
        for keyword, normalized in keywords_raw.items():
            if not isinstance(keyword, str) or not isinstance(normalized, str):
                raise RuntimeError(
                    f"Locale asset recurrence_keywords.{language} must map string->string"
                )
            keywords[keyword] = normalized
        recurrence_keywords[language] = keywords
    return recurrence_keywords


_LOCALE_PAYLOAD = _load_locale_payload()

COUNTRY_DATA: dict[str, dict[str, Any]] = _build_country_data(
    _require_mapping(_LOCALE_PAYLOAD["country_data"], name="country_data")
)
CURRENCY_DATA: dict[str, dict[str, Any]] = _build_currency_data(
    _require_mapping(_LOCALE_PAYLOAD["currency_data"], name="currency_data")
)
STREET_INDICATORS: dict[str, frozenset[str]] = _build_frozenset_map(
    _require_mapping(_LOCALE_PAYLOAD["street_indicators"], name="street_indicators"),
    key_name="street_indicators",
)
ARTICLES: dict[str, frozenset[str]] = _build_frozenset_map(
    _require_mapping(_LOCALE_PAYLOAD["articles"], name="articles"),
    key_name="articles",
)
WEEKDAY_NAMES: dict[str, dict[str, int]] = _build_weekday_names(
    _require_mapping(_LOCALE_PAYLOAD["weekday_names"], name="weekday_names")
)
MONTH_NAMES: dict[str, frozenset[str]] = _build_frozenset_map(
    _require_mapping(_LOCALE_PAYLOAD["month_names"], name="month_names"),
    key_name="month_names",
)
RECURRENCE_KEYWORDS: dict[str, dict[str, str]] = _build_recurrence_keywords(
    _require_mapping(_LOCALE_PAYLOAD["recurrence_keywords"], name="recurrence_keywords")
)

# Build reverse lookup: country name -> country code
_COUNTRY_NAME_TO_CODE: dict[str, str] = {}
for code, data in COUNTRY_DATA.items():
    for name in data["names"]:
        _COUNTRY_NAME_TO_CODE[name.lower()] = code

# Build reverse lookup: symbol -> currency code
_SYMBOL_TO_CURRENCY: dict[str, str] = {}
for code, data in CURRENCY_DATA.items():
    symbol = data["symbol"]
    if symbol not in _SYMBOL_TO_CURRENCY:
        _SYMBOL_TO_CURRENCY[symbol] = code

ALL_STREET_INDICATORS = (
    frozenset().union(*STREET_INDICATORS.values()) if STREET_INDICATORS else frozenset()
)
ALL_ARTICLES = frozenset().union(*ARTICLES.values()) if ARTICLES else frozenset()

# Build reverse lookup: weekday name -> weekday_number
_WEEKDAY_LOOKUP: dict[str, int] = {}
for _language, weekdays in WEEKDAY_NAMES.items():
    for name, number in weekdays.items():
        _WEEKDAY_LOOKUP[name.lower()] = number
ALL_WEEKDAY_NAMES = frozenset(_WEEKDAY_LOOKUP.keys())

ALL_MONTH_NAMES = frozenset().union(*MONTH_NAMES.values()) if MONTH_NAMES else frozenset()

# Build combined recurrence keyword lookup
_RECURRENCE_LOOKUP: dict[str, str] = {}
for _language, keywords in RECURRENCE_KEYWORDS.items():
    for keyword, normalized in keywords.items():
        _RECURRENCE_LOOKUP[keyword.lower()] = normalized


def get_country_code(name_or_code: str) -> str | None:
    upper = name_or_code.strip().upper()
    if upper in COUNTRY_DATA:
        return upper
    return _COUNTRY_NAME_TO_CODE.get(name_or_code.strip().lower())


def get_currency_for_country(country_code: str) -> str | None:
    country = COUNTRY_DATA.get(country_code.upper())
    if country:
        return country["currency"]
    return None


def get_timezone_for_country(country_code: str) -> str | None:
    country = COUNTRY_DATA.get(country_code.upper())
    if country:
        return country["default_timezone"]
    return None


def get_currency_for_country_or_default(
    country_code: str,
    *,
    default_currency: str = DEFAULT_UNKNOWN_COUNTRY_CURRENCY,
) -> str:
    return get_currency_for_country(country_code) or default_currency


def get_timezone_for_country_or_default(
    country_code: str,
    *,
    default_timezone: str = DEFAULT_UNKNOWN_COUNTRY_TIMEZONE,
) -> str:
    return get_timezone_for_country(country_code) or default_timezone


def get_currency_symbol(currency_code: str) -> str:
    currency = CURRENCY_DATA.get(currency_code.upper())
    if currency:
        return currency["symbol"]
    return currency_code


def get_currency_from_symbol(symbol: str) -> str | None:
    return _SYMBOL_TO_CURRENCY.get(symbol)


def normalize_country_name(text: str) -> str | None:
    code = get_country_code(text)
    if code:
        return COUNTRY_DATA[code]["name"]
    return None


def is_country_name(text: str) -> bool:
    return get_country_code(text) is not None


def get_country_names_set() -> frozenset[str]:
    return frozenset(_COUNTRY_NAME_TO_CODE.keys())


def get_street_indicators(language: str | None = None) -> frozenset[str]:
    if language:
        return STREET_INDICATORS.get(language, frozenset())
    return ALL_STREET_INDICATORS


def get_articles(language: str | None = None) -> frozenset[str]:
    if language:
        return ARTICLES.get(language, frozenset())
    return ALL_ARTICLES


def get_weekday_number(name: str) -> int | None:
    return _WEEKDAY_LOOKUP.get(name.lower())


def normalize_recurrence_keyword(keyword: str) -> str | None:
    return _RECURRENCE_LOOKUP.get(keyword.lower())


def get_all_country_codes() -> list[str]:
    return list(COUNTRY_DATA.keys())


def get_all_currency_codes() -> list[str]:
    return list(CURRENCY_DATA.keys())


__all__ = [
    "COUNTRY_DATA",
    "CURRENCY_DATA",
    "STREET_INDICATORS",
    "ALL_STREET_INDICATORS",
    "ARTICLES",
    "ALL_ARTICLES",
    "WEEKDAY_NAMES",
    "ALL_WEEKDAY_NAMES",
    "MONTH_NAMES",
    "ALL_MONTH_NAMES",
    "RECURRENCE_KEYWORDS",
    "DEFAULT_UNKNOWN_COUNTRY_CURRENCY",
    "DEFAULT_UNKNOWN_COUNTRY_TIMEZONE",
    "get_country_code",
    "get_currency_for_country",
    "get_currency_for_country_or_default",
    "get_timezone_for_country",
    "get_timezone_for_country_or_default",
    "get_currency_symbol",
    "get_currency_from_symbol",
    "normalize_country_name",
    "is_country_name",
    "get_country_names_set",
    "get_street_indicators",
    "get_articles",
    "get_weekday_number",
    "normalize_recurrence_keyword",
    "get_all_country_codes",
    "get_all_currency_codes",
]
