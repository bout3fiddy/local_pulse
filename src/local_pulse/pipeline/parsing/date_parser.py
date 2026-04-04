"""
Date Parser Service - Unified date parsing utilities for enrichment pipeline.

Consolidates duplicate date parsing logic from:
- event_repository.py (~60 lines)
- search_blob.py (~60 lines)
- pre_enrichment.py (~95 lines - duplicate of event_repository)

Total reduction: ~155 lines of duplicated code → single source of truth.

Design Philosophy:
- Pure functions with no side effects
- All functions are stateless and can be tested in isolation
- Handles edge cases: Feb 29 on non-leap years, past dates, multi-day ranges
- Preserves timezone information when present
"""

import logging
import re
from datetime import date, datetime, timezone
from typing import Any

from dateutil import parser as dateutil_parser
from dateutil.parser import ParserError

from local_pulse.shared.enrichment_constants import MONTHFIRST_REGIONS, UNKNOWN_REGION
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


def safe_date_parse(
    date_string: str,
    default: datetime | None = None,
    *,
    fuzzy: bool = False,
    dayfirst: bool = False,
) -> datetime | None:
    """
    Parse date string safely, returning default on failure.

    Wraps dateutil_parser.parse() with standardized error handling.

    @param date_string: The date string to parse
    @type date_string: str
    @param default: Value to return on parse failure (default: None)
    @type default: datetime | None
    @param fuzzy: Whether to use fuzzy parsing
    @type fuzzy: bool
    @param dayfirst: Whether to interpret ambiguous dates as day-first
    @type dayfirst: bool
    @return: Parsed datetime or default value
    @rtype: datetime | None
    """
    try:
        return dateutil_parser.parse(date_string, fuzzy=fuzzy, dayfirst=dayfirst)
    except (ValueError, ParserError, TypeError):
        return default


def safe_isoparse(
    date_string: str,
    default: datetime | None = None,
) -> datetime | None:
    """
    Parse ISO format date string safely, returning default on failure.

    Wraps dateutil_parser.isoparse() with standardized error handling.

    @param date_string: The ISO format date string to parse
    @type date_string: str
    @param default: Value to return on parse failure (default: None)
    @type default: datetime | None
    @return: Parsed datetime or default value
    @rtype: datetime | None
    """
    try:
        return dateutil_parser.isoparse(date_string)
    except (ValueError, TypeError):
        return default


def normalize_to_next_occurrence(
    event_datetime: datetime,
    reference_date: date | None = None,
) -> datetime:
    """
    Normalize an event date to its NEXT occurrence from the reference date.

    If the extracted date is in the future, trust the LLM's year extraction.
    If the date is in the past, normalize to next occurrence.

    Examples (reference = Dec 12, 2025):
    - Dec 18, 2026 → Dec 18, 2026 (future date, trust LLM)
    - Jan 23, 2026 → Jan 23, 2026 (future date, trust LLM)
    - Dec 5, 2025 → Dec 5, 2026 (past date, normalize to next occurrence)
    - Jan 2, 2025 → Jan 2, 2026 (past date, normalize to next occurrence)

    @param event_datetime: The datetime extracted from organizer agent analysis
    @type event_datetime: datetime
    @param reference_date: The reference date (defaults to today in UTC)
    @type reference_date: Optional[date]
    @return: Datetime adjusted to next occurrence (if past) or as-is (if future)
    @rtype: datetime
    """
    # Use UTC as reference to avoid locale-specific assumptions
    if reference_date is None:
        reference_date = datetime.now(timezone.utc).date()

    # Preserve the event's original timezone if present, otherwise assume UTC
    if event_datetime.tzinfo is None:
        event_datetime = event_datetime.replace(tzinfo=timezone.utc)

    event_date = event_datetime.date()

    # If the extracted date is in the future, trust the LLM's year extraction
    if event_date >= reference_date:
        logger.debug(
            "Date %s -> keeping year %s (LLM extracted future date, ref: %s)",
            event_date,
            event_datetime.year,
            reference_date,
        )
        return event_datetime

    # Date is in the past - normalize to next occurrence
    month = event_datetime.month
    day = event_datetime.day
    time_part = event_datetime.time()

    # Try this year first
    try:
        this_year_date = date(reference_date.year, month, day)
    except ValueError:
        # Handle Feb 29 on non-leap years
        this_year_date = date(reference_date.year, month, 28)

    if this_year_date >= reference_date:
        target_year = reference_date.year
        logger.debug(
            "Date %s -> %s/%s/%s (normalized to next occurrence this year, ref: %s)",
            event_date,
            month,
            day,
            target_year,
            reference_date,
        )
    else:
        target_year = reference_date.year + 1
        logger.info(
            "Date %s -> %s/%s/%s (normalized to next occurrence next year, ref: %s)",
            event_date,
            month,
            day,
            target_year,
            reference_date,
        )

    # Build the corrected datetime preserving the original timezone
    try:
        corrected_date = date(target_year, month, day)
    except ValueError:
        # Handle Feb 29 on non-leap years
        corrected_date = date(target_year, month, 28)

    corrected_datetime = datetime.combine(
        corrected_date,
        time_part,
        tzinfo=event_datetime.tzinfo,
    )

    return corrected_datetime


def _resolve_dayfirst(region: str | None) -> bool:
    region_value = (region or settings.default_region or "").strip().upper()
    if not region_value or region_value == UNKNOWN_REGION.upper():
        return True
    return region_value not in MONTHFIRST_REGIONS


def parse_date_to_iso(
    date_str: str,
    time_str: str | None = None,
    *,
    region: str | None = None,
) -> str | None:
    """
    Parse a date string to ISO format, optionally with time.

    @param date_str: Date string (e.g., "Wednesday, January 15, 2026")
    @type date_str: str
    @param time_str: Optional time string (e.g., "20:00")
    @type time_str: Optional[str]
    @param region: Optional region code for day-first/month-first parsing
    @return: ISO format datetime string or None if parsing fails
    @rtype: Optional[str]
    """
    if not date_str:
        return None

    dayfirst = _resolve_dayfirst(region)
    dt = safe_date_parse(date_str, fuzzy=True, dayfirst=dayfirst)
    if dt is None:
        logger.debug("Could not parse date '%s'", date_str)
        return None

    if time_str:
        time_match = re.search(r"(\d{1,2}):(\d{2})", time_str)
        if time_match:
            dt = dt.replace(
                hour=int(time_match.group(1)),
                minute=int(time_match.group(2)),
            )
    return dt.isoformat()


MONTH_NAME_ALIASES = {
    "jan": "January",
    "januari": "January",
    "feb": "February",
    "februari": "February",
    "mrt": "March",
    "maart": "March",
    "apr": "April",
    "april": "April",
    "mei": "May",
    "jun": "June",
    "juni": "June",
    "jul": "July",
    "juli": "July",
    "aug": "August",
    "augustus": "August",
    "sep": "September",
    "sept": "September",
    "september": "September",
    "okt": "October",
    "oktober": "October",
    "nov": "November",
    "november": "November",
    "dec": "December",
    "december": "December",
}


def _normalize_month_names(value: str) -> str:
    if not value:
        return value
    normalized = value
    for alias, month in MONTH_NAME_ALIASES.items():
        normalized = re.sub(rf"\b{alias}\b", month, normalized, flags=re.IGNORECASE)
    return normalized


def _parse_range_dates(normalized_str: str, *, dayfirst: bool) -> list[str]:
    range_match = re.match(
        r"(\d{1,2})\s*[-–]\s*(\d{1,2})\s+(\w+)\s+(\d{4})",
        normalized_str,
    )
    if not range_match:
        return []

    start_day, end_day = int(range_match.group(1)), int(range_match.group(2))
    month, year = range_match.group(3), range_match.group(4)

    parsed_dates: list[str] = []
    for day in range(start_day, end_day + 1):
        parsed = safe_date_parse(f"{day} {month} {year}", dayfirst=dayfirst)
        if parsed:
            parsed_dates.append(parsed.date().isoformat())
    return parsed_dates


def _parse_list_dates(normalized_str: str, *, dayfirst: bool) -> list[str]:
    list_match = re.match(r"([\d,\s&/+]+)\s+(\w+)\s+(\d{4})", normalized_str)
    if not list_match:
        return []

    days = re.findall(r"\d+", list_match.group(1))
    month, year = list_match.group(2), list_match.group(3)

    parsed_dates: list[str] = []
    for day in days:
        parsed = safe_date_parse(f"{day} {month} {year}", dayfirst=dayfirst)
        if parsed:
            parsed_dates.append(parsed.date().isoformat())
    return parsed_dates


def _parse_repeated_month_dates(normalized_str: str, *, dayfirst: bool) -> list[str]:
    year_match = re.search(r"\b(\d{4})\b", normalized_str)
    default_year = year_match.group(1) if year_match else None

    pair_pattern = re.compile(
        r"(?:\b[a-zA-ZÀ-ÿ]{2,9}\b\s+)?(\d{1,2})\s+([A-Za-zÀ-ÿ]{3,9})\.?(?:\s+(\d{4}))?"
    )

    parsed_dates: list[str] = []
    for match in pair_pattern.finditer(normalized_str):
        day = match.group(1)
        month = match.group(2)
        year = match.group(3) or default_year
        token = f"{day} {month} {year}" if year else f"{day} {month}"
        parsed = safe_date_parse(token, dayfirst=dayfirst)
        if parsed:
            parsed_dates.append(parsed.date().isoformat())
    return parsed_dates


def _dedupe_dates(date_values: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for value in date_values:
        if value in seen:
            continue
        seen.add(value)
        deduped.append(value)
    return deduped


def parse_multi_day_dates(date_str: str, *, region: str | None = None) -> list[str]:
    """
    Parse multi-day date strings into a list of ISO date strings.

    Handles formats:
    - Range: "15-17 January 2025" → ["2025-01-15", "2025-01-16", "2025-01-17"]
    - List: "15, 16 January 2025" → ["2025-01-15", "2025-01-16"]
    - Single: "15 January 2025" → ["2025-01-15"]

    @param date_str: Date string to parse
    @type date_str: str
    @param region: Optional region code for day-first/month-first parsing
    @return: List of ISO date strings (YYYY-MM-DD format)
    @rtype: list[str]
    """
    if not date_str:
        return []

    normalized_str = _normalize_month_names(date_str.strip())
    if not normalized_str:
        return []

    dayfirst = _resolve_dayfirst(region)
    stage_parsers = (
        _parse_range_dates,
        _parse_list_dates,
        _parse_repeated_month_dates,
    )
    for parser in stage_parsers:
        parsed_dates = parser(normalized_str, dayfirst=dayfirst)
        if parsed_dates:
            return _dedupe_dates(parsed_dates)

    # Single date fallback
    parsed = parse_date_to_iso(normalized_str, region=region)
    if parsed:
        try:
            dt = datetime.fromisoformat(parsed.replace("Z", "+00:00"))
            return [dt.date().isoformat()]
        except ValueError:
            return [parsed.split("T")[0]]

    return []


def parse_event_datetime(
    event: dict[str, Any],
    *,
    reference_date: date | None = None,
) -> datetime | None:
    """
    Parse event_datetime from event dict.

    Handles both 'datetime' (from organizer agent prompt) and 'event_datetime' (from DB).
    Only normalizes to next occurrence when the event is marked as recurring.

    @param event: Event dict with 'datetime' or 'event_datetime' key
    @type event: dict[str, Any]
    @param reference_date: Optional reference date used for recurrence normalization
    @type reference_date: Optional[date]
    @return: Parsed datetime normalized to next occurrence, or None
    @rtype: Optional[datetime]
    """
    event_datetime = event.get("datetime") or event.get("event_datetime")

    if not event_datetime:
        return None

    if isinstance(event_datetime, str):
        parsed = safe_isoparse(event_datetime)
        if parsed is None:
            logger.warning("Failed to parse event_datetime: %s", event_datetime)
            return None
    elif isinstance(event_datetime, datetime):
        parsed = event_datetime
    else:
        logger.warning("event_datetime is unexpected type: %s", type(event_datetime))
        return None

    if event.get("is_recurring") or event.get("recurrence_pattern"):
        return normalize_to_next_occurrence(parsed, reference_date=reference_date)

    return parsed


def parse_event_datetimes(
    event: dict[str, Any],
    primary_datetime: datetime | None,
    *,
    reference_date: date | None = None,
) -> list[datetime]:
    """
    Parse event_datetimes array from event dict.

    Normalizes to next occurrence only when recurrence flags are present,
    then sorts chronologically.

    @param event: Event dict with 'datetimes' or 'event_datetimes' key
    @type event: dict[str, Any]
    @param primary_datetime: Primary datetime (added if datetimes array is empty)
    @type primary_datetime: Optional[datetime]
    @param reference_date: Optional reference date used for recurrence normalization
    @type reference_date: Optional[date]
    @return: List of parsed datetimes, sorted chronologically
    @rtype: list[datetime]
    """
    event_datetimes = event.get("datetimes", []) or event.get("event_datetimes", [])
    parsed_datetimes: list[datetime] = []

    normalize = bool(event.get("is_recurring") or event.get("recurrence_pattern"))

    if event_datetimes:
        for dt_str in event_datetimes:
            if isinstance(dt_str, str):
                dt = safe_isoparse(dt_str)
                if dt is None:
                    logger.warning("Failed to parse datetime in array: %s", dt_str)
                    continue
            else:
                dt = dt_str
            if normalize:
                dt = normalize_to_next_occurrence(dt, reference_date=reference_date)
            parsed_datetimes.append(dt)

    # Add primary datetime if no datetimes parsed
    if primary_datetime and not parsed_datetimes:
        parsed_datetimes = [primary_datetime]

    # Sort chronologically
    if parsed_datetimes:
        parsed_datetimes = sorted(parsed_datetimes)

    return parsed_datetimes


# Export all functions
__all__ = [
    "safe_date_parse",
    "normalize_to_next_occurrence",
    "parse_date_to_iso",
    "parse_multi_day_dates",
    "parse_event_datetime",
    "parse_event_datetimes",
]
