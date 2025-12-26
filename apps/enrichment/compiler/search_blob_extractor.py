"""
Search Blob Extractor - Extract searchable metadata from compiled Pulse Script.

Purpose:
    Parses compiled Pulse Script markdown to extract raw, searchable fields
    for efficient frontend filtering and full-text search.

Design Philosophy:
    - NO hardcoded event types or categories
    - Extract ONLY raw text values that appear in the Pulse Script
    - Tags are user-facing descriptors (genres, vibes), not internal categories
    - Full-text search blob for flexible querying

Architecture:
    Input: Compiled Pulse Script markdown string
    Output: SearchBlob dictionary with extracted fields

SearchBlob Structure:
    {
        "title": "Event Title",
        "date": "Wednesday, January 15, 2026",
        "time": "20:00",
        "event_datetime": "2026-01-15T20:00:00",  # ISO format for sorting/filtering
        "event_datetimes": ["2026-01-15", "2026-01-16"],  # For multi-day events
        "venue_name": "TivoliVredenburg",
        "venue_address": "Vredenburgkade 11, 3511 WC Utrecht",
        "venue_city": "Utrecht",
        "artists": ["Artist 1", "Artist 2"],
        "tags": ["jazz", "fusion", "intimate"],
        "is_recurring": false,
        "recurrence_pattern": null,
        "is_multi_day": false,
        "ticketing_url": "https://...",
        "full_text": "Full searchable text..."
    }
"""

import logging
import re
from datetime import datetime
from typing import Any, Optional

from dateutil import parser as date_parser

logger = logging.getLogger(__name__)


def extract_search_blob(pulse_script: str) -> dict[str, Any]:
    """
    Extract searchable metadata from compiled Pulse Script.

    Parses the markdown structure to extract raw text values for search
    and filtering. Does NOT infer categories or event types - only extracts
    what's explicitly present in the Pulse Script.

    @param pulse_script: Compiled Pulse Script markdown
    @type pulse_script: str
    @return: Dictionary with extracted search fields
    @rtype: dict[str, Any]
    """
    if not pulse_script or not pulse_script.strip():
        logger.warning("Empty pulse script provided to extract_search_blob")
        return _empty_search_blob()

    # Split off entity sections - we only search the main event document
    main_content = _extract_main_content(pulse_script)

    title = _extract_title(main_content)
    date = _extract_info_field(main_content, "Date")
    time = _extract_info_field(main_content, "Time")
    price = _extract_info_field(main_content, "Price")
    venue_name, venue_address = _extract_venue(main_content)
    venue_city = _extract_city_from_address(venue_address)
    artists = _extract_artists(main_content)
    tags = _extract_tags(main_content)
    full_text = _build_full_text(main_content)

    event_datetime = _parse_date_to_iso(date, time) if date else None
    event_datetimes = _parse_multi_day_dates(date) if date else []
    is_multi_day = len(event_datetimes) > 1
    is_recurring, recurrence_pattern = _detect_recurring_pattern(main_content)
    ticketing_url = _extract_ticketing_url(main_content)

    search_blob = {
        "title": title,
        "date": date,
        "time": time,
        "price": price,
        "event_datetime": event_datetime,
        "event_datetimes": event_datetimes,
        "venue_name": venue_name,
        "venue_address": venue_address,
        "venue_city": venue_city,
        "artists": artists,
        "tags": tags,
        "is_recurring": is_recurring,
        "recurrence_pattern": recurrence_pattern,
        "is_multi_day": is_multi_day,
        "ticketing_url": ticketing_url,
        "full_text": full_text,
    }

    logger.info(
        f"📋 Extracted search_blob: title='{title}', venue='{venue_name}', "
        f"city='{venue_city}', artists={len(artists)}, tags={len(tags)}, "
        f"recurring={is_recurring}, multi_day={is_multi_day}"
    )

    return search_blob


def _empty_search_blob() -> dict[str, Any]:
    return {
        "title": None,
        "date": None,
        "time": None,
        "price": None,
        "event_datetime": None,
        "event_datetimes": [],
        "venue_name": None,
        "venue_address": None,
        "venue_city": None,
        "artists": [],
        "tags": [],
        "is_recurring": False,
        "recurrence_pattern": None,
        "is_multi_day": False,
        "ticketing_url": None,
        "full_text": "",
    }


def _extract_main_content(pulse_script: str) -> str:
    entity_separator = "=== ENTITY:"
    if entity_separator in pulse_script:
        main_content = pulse_script.split(entity_separator)[0]
    else:
        main_content = pulse_script
    return main_content.strip()


def _parse_date_to_iso(date_str: str, time_str: Optional[str] = None) -> Optional[str]:
    if not date_str:
        return None
    try:
        dt = date_parser.parse(date_str, fuzzy=True, dayfirst=True)
        if time_str:
            time_match = re.search(r"(\d{1,2}):(\d{2})", time_str)
            if time_match:
                dt = dt.replace(hour=int(time_match.group(1)), minute=int(time_match.group(2)))
        return dt.isoformat()
    except (ValueError, TypeError) as e:
        logger.debug(f"Could not parse date '{date_str}': {e}")
        return None


def _parse_multi_day_dates(date_str: str) -> list[str]:
    if not date_str:
        return []
    dates = []

    # Range pattern: "15-17 January 2025"
    range_match = re.match(r"(\d{1,2})\s*[-–]\s*(\d{1,2})\s+(\w+)\s+(\d{4})", date_str)
    if range_match:
        start_day, end_day = int(range_match.group(1)), int(range_match.group(2))
        month, year = range_match.group(3), range_match.group(4)
        for day in range(start_day, end_day + 1):
            try:
                dt = date_parser.parse(f"{day} {month} {year}", dayfirst=True)
                dates.append(dt.date().isoformat())
            except ValueError:
                continue
        if dates:
            return dates

    # List pattern: "15, 16 January 2025" or "15 & 17 January 2025"
    list_match = re.match(r"([\d,\s&]+)\s+(\w+)\s+(\d{4})", date_str)
    if list_match:
        days = re.findall(r"\d+", list_match.group(1))
        month, year = list_match.group(2), list_match.group(3)
        for day in days:
            try:
                dt = date_parser.parse(f"{day} {month} {year}", dayfirst=True)
                dates.append(dt.date().isoformat())
            except ValueError:
                continue
        if dates:
            return dates

    # Single date fallback
    parsed = _parse_date_to_iso(date_str)
    if parsed:
        try:
            dt = datetime.fromisoformat(parsed.replace("Z", "+00:00"))
            return [dt.date().isoformat()]
        except ValueError:
            return [parsed.split("T")[0]]
    return []


def _detect_recurring_pattern(content: str) -> tuple[bool, Optional[str]]:
    weekday_match = re.search(
        r"\bevery\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        content,
        re.IGNORECASE,
    )
    if weekday_match:
        return True, f"every_{weekday_match.group(1).lower()}"

    if re.search(r"\b(weekly|bi-weekly|monthly)\b", content, re.IGNORECASE):
        match = re.search(r"\b(weekly|bi-weekly|monthly)\b", content, re.IGNORECASE)
        return True, match.group(1).lower() if match else None

    return False, None


def _extract_ticketing_url(content: str) -> Optional[str]:
    pattern = r"-\s+\*\*Ticketing:\*\*\s*(https?://\S+)"
    match = re.search(pattern, content, re.MULTILINE | re.IGNORECASE)
    return match.group(1).strip() if match else None


def _extract_title(content: str) -> Optional[str]:
    match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
    return match.group(1).strip() if match else None


def _extract_info_field(content: str, field_name: str) -> Optional[str]:
    pattern = rf"-\s+\*\*{re.escape(field_name)}:\*\*\s*(.+)$"
    match = re.search(pattern, content, re.MULTILINE | re.IGNORECASE)
    return match.group(1).strip() if match else None


def _extract_venue(content: str) -> tuple[Optional[str], Optional[str]]:
    pattern = r"-\s+\*\*Venue:\*\*\s*(.+)$"
    match = re.search(pattern, content, re.MULTILINE | re.IGNORECASE)
    if not match:
        return None, None

    venue_line = match.group(1).strip()
    link_match = re.search(r"\[([^\]]+)\]\(@venue\)", venue_line)

    if link_match:
        venue_name = link_match.group(1).strip()
        address_part = venue_line[link_match.end() :].strip()
        address_part = re.sub(r"^,\s*", "", address_part)
        venue_address = address_part if address_part else None
    else:
        parts = venue_line.split(",", 1)
        venue_name = parts[0].strip()
        venue_address = parts[1].strip() if len(parts) > 1 else None

    return venue_name, venue_address


def _extract_city_from_address(address: Optional[str]) -> Optional[str]:
    if not address:
        return None

    parts = [p.strip() for p in address.split(",")]
    country_names = {"netherlands", "nederland", "nl", "germany", "deutschland", "belgium"}
    street_indicators = {
        "straat",
        "weg",
        "laan",
        "plein",
        "kade",
        "gracht",
        "street",
        "road",
        "avenue",
    }

    for part in reversed(parts):
        if not part or part.lower() in country_names:
            continue

        # Dutch postal format: "1234 AB Utrecht"
        postal_match = re.match(r"^\d{4}\s*[A-Z]{2}\s+(.+)$", part)
        if postal_match:
            city = postal_match.group(1).strip()
            if city and len(city) > 1:
                return city

        # Generic postal format: "12345 Berlin"
        postal_match_generic = re.match(r"^\d{4,5}\s+(.+)$", part)
        if postal_match_generic:
            city = postal_match_generic.group(1).strip()
            if city and len(city) > 1:
                return city

        words = part.lower().split()
        has_digits = any(any(c.isdigit() for c in word) for word in words)
        has_street_indicator = any(word in street_indicators for word in words)

        min_city_name_length = 3
        if has_digits or has_street_indicator or len(part) < min_city_name_length:
            continue

        return part

    return None


def _extract_artists(content: str) -> list[str]:
    artists = []
    seen = set()
    for match in re.finditer(r"\[([^\]]+)\]\(@artist\)", content):
        artist_name = match.group(1).strip()
        if artist_name.lower() not in seen:
            artists.append(artist_name)
            seen.add(artist_name.lower())
    return artists


def _extract_tags(content: str) -> list[str]:
    tags = []
    seen = set()
    tag_fields = ["Genre", "Vibe", "Style", "Mood", "Type"]

    for field in tag_fields:
        value = _extract_info_field(content, field)
        if value:
            for tag in value.split(","):
                tag = tag.strip().lower()
                if tag and tag not in seen:
                    tags.append(tag)
                    seen.add(tag)
    return tags


def _build_full_text(content: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", content)
    text = re.sub(r"\*{1,2}([^*]+)\*{1,2}", r"\1", text)
    text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# Export main function
__all__ = ["extract_search_blob"]
