"""Timeline formatting helpers.

@summary: Functional utilities for shaping database rows into timeline-ready payloads.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from typing import Any, TypedDict

from apps.shared.constants import (
    MAX_POSTAL_CODE_LENGTH,
    MIN_CANDIDATE_LENGTH,
    MIN_COUNTRY_CODE_LENGTH,
)

logger = logging.getLogger(__name__)


def create_slug(text: str, max_length: int = 50) -> str:
    """
    Create URL-friendly slug from text.

    Converts text to lowercase, removes special characters, replaces spaces with hyphens.
    Handles Unicode characters by normalizing them.

    @type text: str
    @param text: Text to convert to slug

    @type max_length: int
    @param max_length: Maximum length of slug (default: 50)

    @rtype: str
    @return: URL-friendly slug
    """
    if not text:
        return ""

    # Normalize Unicode characters (e.g., é -> e)
    text = unicodedata.normalize("NFKD", text)

    # Convert to lowercase and remove non-ASCII characters
    text = text.encode("ascii", "ignore").decode("ascii").lower()

    # Replace spaces and underscores with hyphens
    text = re.sub(r"[\s_]+", "-", text)

    # Remove all non-alphanumeric characters except hyphens
    text = re.sub(r"[^a-z0-9\-]", "", text)

    # Replace multiple hyphens with single hyphen
    text = re.sub(r"-+", "-", text)

    # Remove leading/trailing hyphens
    text = text.strip("-")

    # Truncate to max_length
    if len(text) > max_length:
        text = text[:max_length].rstrip("-")

    return text


def extract_city_from_google_places(google_places: dict[str, Any] | None) -> str | None:
    """
    Extract city name from Google Places data.

    Uses multiple strategies to find the city:
    1. addressComponents (new API format)
    2. address_components (old format)
    3. Parse from formatted address

    @type google_places: Optional[Dict[str, Any]]
    @param google_places: Google Places data dictionary

    @rtype: Optional[str]
    @return: City name or None if not found
    """
    if not google_places or not isinstance(google_places, dict):
        return None

    venue_city = None

    # Strategy 1: Try addressComponents (New API format)
    address_components = google_places.get("addressComponents", [])
    if address_components:
        for component in address_components:
            types = component.get("types", [])
            if "locality" in types:
                venue_city = (
                    component.get("longText")
                    or component.get("longName")
                    or component.get("long_name")
                )
                break

    # Strategy 2: Try address_components (old format)
    if not venue_city:
        address_components_old = google_places.get("address_components", [])
        if address_components_old:
            for component in address_components_old:
                types = component.get("types", [])
                if "locality" in types:
                    venue_city = component.get("longText") or component.get("long_name")
                    break

    # Strategy 3: Parse from formatted address (extract city part)
    if not venue_city:
        address = (
            google_places.get("address", "")
            or google_places.get("formattedAddress", "")
            or google_places.get("formatted_address", "")
        )
        if address:
            parts = [p.strip() for p in address.split(",")]
            # Typical formats:
            # "Street Address, Postal Code City, Country" (e.g., "Vredenburgkade 11, 3511 WC Utrecht")
            # "Street Address, City, Postal Code, Country"
            # "Street Address, City, Country"
            for _i, part in enumerate(parts[1:], start=1):
                words = part.split()
                if not words:
                    continue

                # Check if this part starts with a postal code (digits or digits+letters)
                # If so, extract city name that comes after the postal code
                first_word = words[0]
                if first_word.isdigit() or (
                    len(first_word) <= MAX_POSTAL_CODE_LENGTH
                    and any(c.isdigit() for c in first_word)
                ):
                    # This part contains postal code - extract city from remaining words
                    city_words = []
                    for word in words[1:]:  # Skip postal code part
                        # Skip country codes (short uppercase)
                        if (
                            len(word) <= MIN_COUNTRY_CODE_LENGTH
                            and word.isupper()
                            and word.isalpha()
                        ):
                            continue
                        # Skip country names
                        if word.lower() in ["nl", "nederland", "netherlands"]:
                            continue
                        city_words.append(word)
                    if city_words:
                        venue_city = " ".join(city_words)
                        break
                    continue

                # If it's a known country name, skip
                if first_word.lower() in ["nl", "nederland", "netherlands", "the"]:
                    continue

                # This looks like a city part - extract it
                city_words = []
                for word in words:
                    # Skip postal codes (all digits or digits+letters)
                    if word.isdigit() or (
                        len(word) <= MAX_POSTAL_CODE_LENGTH and any(c.isdigit() for c in word)
                    ):
                        continue
                    # Skip country codes (short uppercase)
                    if len(word) <= MIN_COUNTRY_CODE_LENGTH and word.isupper() and word.isalpha():
                        continue
                    # Skip country names
                    if word.lower() in ["nl", "nederland", "netherlands"]:
                        continue
                    city_words.append(word)
                if city_words:
                    venue_city = " ".join(city_words)
                    break

    return venue_city


MONTH_KEYWORDS = {
    "jan",
    "january",
    "januari",
    "feb",
    "february",
    "februari",
    "mar",
    "march",
    "mrt",
    "maart",
    "apr",
    "april",
    "may",
    "mei",
    "jun",
    "june",
    "juni",
    "jul",
    "july",
    "juli",
    "aug",
    "august",
    "augustus",
    "sep",
    "sept",
    "september",
    "oct",
    "okt",
    "october",
    "oktober",
    "nov",
    "november",
    "dec",
    "december",
}

MONTH_TRANSLATION = {
    "jan": "Jan",
    "januari": "Jan",
    "january": "Jan",
    "feb": "Feb",
    "februari": "Feb",
    "february": "Feb",
    "mar": "Mar",
    "mrt": "Mar",
    "maart": "Mar",
    "march": "Mar",
    "apr": "Apr",
    "april": "Apr",
    "may": "May",
    "mei": "May",
    "jun": "Jun",
    "juni": "Jun",
    "june": "Jun",
    "jul": "Jul",
    "juli": "Jul",
    "july": "Jul",
    "aug": "Aug",
    "augustus": "Aug",
    "august": "Aug",
    "sep": "Sep",
    "sept": "Sep",
    "september": "Sep",
    "oct": "Oct",
    "okt": "Oct",
    "oktober": "Oct",
    "october": "Oct",
    "nov": "Nov",
    "november": "Nov",
    "dec": "Dec",
    "december": "Dec",
}

# Dutch and English day names to strip from date strings
DAY_NAMES = {
    "maandag",
    "dinsdag",
    "woensdag",
    "donderdag",
    "vrijdag",
    "zaterdag",
    "zondag",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
    "ma",
    "di",
    "wo",
    "do",
    "vr",
    "za",
    "zo",
    "mon",
    "tue",
    "wed",
    "thu",
    "fri",
    "sat",
    "sun",
}

TIME_RANGE_REGEX = re.compile(r"(\d{1,2}[:.]\d{2}(?:\s*(?:[-–—]|to)\s*\d{1,2}[:.]\d{2})?)")
DATE_RANGE_REGEX = re.compile(r"(\d{1,2})\s*(?:[-–—]|\bto\b)\s*(\d{1,2})\s*([a-zA-Z]+)")


def _normalize_month_names(text: str) -> str:
    """Replace non-English month keywords with English abbreviations."""

    def _replace(match: re.Match) -> str:
        key = match.group(0).lower()
        return MONTH_TRANSLATION.get(key, match.group(0).title())

    pattern = re.compile(
        r"\b(" + "|".join(re.escape(key) for key in MONTH_TRANSLATION) + r")\b", re.IGNORECASE
    )
    return pattern.sub(_replace, text)


def _format_date_label(dt: datetime) -> tuple[str, str]:
    """
    Format datetime into date label and full date string.

    @type dt: datetime
    @param dt: Datetime to format

    @rtype: Tuple[str, str]
    @return: Tuple of (date_label, date_full)
    """
    # Format for timeline display - use DD.MM.YYYY format
    date_label = dt.strftime("%d.%m.%Y")

    # Full date for panel display
    date_full = dt.strftime("%B %d, %Y")

    return date_label, date_full


def _format_time_label(dt: datetime) -> str:
    """
    Format datetime into time label.

    @type dt: datetime
    @param dt: Datetime to format

    @rtype: str
    @return: Formatted time string
    """
    return dt.strftime("%H:%M")


class TimelineSchedule(TypedDict):
    """Structured schedule details."""

    date_label: str
    time_label: str
    date_full: str
    sort_key: datetime
    parsed_datetime: datetime | None


class TimelineSocialLink(TypedDict):
    """Social link for performers or venues."""

    label: str
    url: str


class TimelinePerformer(TypedDict, total=False):
    """Performer detail used in the hover panel."""

    name: str
    entity_type: str
    description: str | None
    social_links: list[TimelineSocialLink]
    spotify_url: str | None
    spotify_embed_url: str | None
    genres: list[str]


class TimelineVenue(TypedDict, total=False):
    """Venue information."""

    name: str
    address: str | None
    phone: str | None
    website: str | None
    rating: float | None
    rating_count: int | None
    description: str | None
    google_map_url: str | None


class TimelinePanelData(TypedDict, total=False):
    """Data payload used by the hover panel."""

    id: str
    title: str
    description: str
    time: str
    date_full: str
    location: str
    price: str
    type_code: str
    type_label: str
    poster_url: str | None
    poster_text: str | None
    overall_theme: str | None
    atmosphere_tags: list[str]
    genre_tags: list[str]
    audience_tags: list[str]
    schedule_lines: list[str]
    performers: list[TimelinePerformer]
    venue: TimelineVenue | None
    event_id: str
    detail_url: str


class TimelineRow(TypedDict):
    """Table row representation."""

    id: str
    date: str
    time: str
    title: str
    location: str
    url: str
    sort_key: datetime


def _iter_schedule_entries(payload: Any) -> Iterable[Any]:
    """Yield flattened schedule entries from nested payloads."""

    if payload is None:
        return

    if isinstance(payload, (list, tuple, set)):
        for item in payload:
            yield from _iter_schedule_entries(item)
        return

    if isinstance(payload, str):
        text = payload.strip()
        if not text:
            return
        if text.startswith("[") or text.startswith("{"):
            try:
                parsed = json.loads(text)
                yield from _iter_schedule_entries(parsed)
                return
            except json.JSONDecodeError:
                pass
        yield text
        return

    yield payload


def _pick_schedule_entry(schedule: Iterable[Any] | None) -> Any | None:
    """Return the first non-empty schedule entry if it exists."""

    if schedule is None:
        return None

    for entry in _iter_schedule_entries(schedule):
        if entry is not None and entry != {}:
            return entry

    return None


def _maybe_parse_datetime(value: Any, fallback_year: int | None = None) -> datetime | None:
    """Attempt to parse different datetime representations."""

    if isinstance(value, datetime):
        return (
            value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)
        )

    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None

    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    text = _normalize_month_names(text)
    text = text.replace(" ", "T", 1) if "T" not in text and " " in text else text
    text = text.replace("Z", "+00:00")

    try:
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        pass

    fallback_year = fallback_year or datetime.now(timezone.utc).year

    patterns_with_year = [
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%d-%m-%Y",
        "%d-%m-%Y %H:%M",
        "%d-%m-%Y %H.%M",
        "%d/%m/%Y",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y %H.%M",
        "%d.%m.%Y",
        "%d.%m.%y",
        "%d.%m.%Y %H:%M",
        "%d.%m.%y %H:%M",
        "%B %d, %Y",
        "%b %d, %Y",
        "%B %d %Y",
        "%b %d %Y",
        "%d %B %Y",
        "%d %b %Y",
    ]

    for pattern in patterns_with_year:
        try:
            parsed_naive = datetime.strptime(text, pattern)
            return parsed_naive.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    patterns_without_year = [
        "%B %d",
        "%b %d",
        "%d %B",
        "%d %b",
        "%A, %B %d",
        "%A, %b %d",
        "%B %d %H:%M",
        "%b %d %H:%M",
        "%d %B %H:%M",
        "%d %b %H:%M",
        "%d-%m",
        "%d/%m",
        "%d.%m",
        "%m/%d",  # MM/DD format
        "%m-%d",  # MM-DD format
        "%m.%d",  # MM.DD format
    ]

    for pattern in patterns_without_year:
        try:
            parsed_naive = datetime.strptime(text, pattern)
            parsed_naive = parsed_naive.replace(year=fallback_year)
            return parsed_naive.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    time_only_patterns = ["%H:%M", "%H.%M", "%H:%M:%S"]
    for pattern in time_only_patterns:
        try:
            parsed_time = datetime.strptime(text, pattern).time()
            return datetime.combine(
                datetime.now(timezone.utc).date(), parsed_time, tzinfo=timezone.utc
            )
        except ValueError:
            continue

    return None


def _extract_datetime_from_mapping(
    data: dict[str, Any], fallback_year: int | None = None
) -> datetime | None:
    """Extract datetime from known keys within a mapping."""

    candidate_keys = (
        "datetime",
        "dateTime",
        "start",
        "start_time",
        "startTime",
        "start_datetime",
        "startDateTime",
        "starts_at",
        "start_at",
        "iso",
        "value",
    )

    for key in candidate_keys:
        if key in data and data[key]:
            parsed = _maybe_parse_datetime(data[key], fallback_year=fallback_year)
            if parsed:
                return parsed

    date_part = data.get("date") or data.get("start_date") or data.get("day")
    time_part = data.get("time") or data.get("start_time") or data.get("hour")

    if date_part and time_part:
        combined = f"{date_part}T{time_part}"
        parsed = _maybe_parse_datetime(combined, fallback_year=fallback_year)
        if parsed:
            return parsed

    if date_part:
        parsed = _maybe_parse_datetime(date_part, fallback_year=fallback_year)
        if parsed:
            return parsed

    return None


def _extract_display_strings(entry: Any) -> tuple[str | None, str | None]:
    """Derive human-readable date and time strings from a schedule entry."""

    if isinstance(entry, dict):
        date_candidate = entry.get("date") or entry.get("start_date") or entry.get("day")
        time_candidate = entry.get("time") or entry.get("start_time") or entry.get("hour")

        if not time_candidate:
            dt = _extract_datetime_from_mapping(entry)
            if dt:
                date_candidate = dt.strftime("%m/%d/%Y")
                time_candidate = dt.strftime("%H:%M")

        return (
            (str(date_candidate).strip() if date_candidate else None),
            (str(time_candidate).strip() if time_candidate else None),
        )

    if isinstance(entry, str):
        normalized = entry.replace("à", "-")
        time_match = TIME_RANGE_REGEX.search(normalized)
        date_match_iso = re.search(r"(\d{4}-\d{2}-\d{2})", normalized)
        date_match_text = re.search(
            r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{1,2}(?:,\s*\d{4})?)",
            normalized,
            re.IGNORECASE,
        )

        date_value = None

        if date_match_iso:
            date_value = date_match_iso.group(1)
        elif date_match_text:
            date_value = date_match_text.group(1)
        else:
            lowered = normalized.lower()
            range_match = DATE_RANGE_REGEX.search(lowered)
            if range_match:
                start_day, end_day, month_text = range_match.groups()
                month_key = month_text.strip().lower()
                month_abbrev = MONTH_TRANSLATION.get(month_key)
                if month_abbrev:
                    date_value = f"{month_abbrev} {start_day}-{end_day}"

        time_value = time_match.group(1) if time_match else None

        return date_value, time_value

    return None, None


def _find_earliest_datetime(
    schedule: Iterable[Any] | None, fallback_year: int | None
) -> datetime | None:
    """Iterate over schedule entries to determine the earliest event datetime."""

    earliest: datetime | None = None

    for entry in _iter_schedule_entries(schedule):
        dt: datetime | None = None
        if isinstance(entry, dict):
            dt = _extract_datetime_from_mapping(entry, fallback_year=fallback_year)
        elif isinstance(entry, str):
            candidate = _maybe_parse_datetime(entry, fallback_year=fallback_year)
            if candidate is None:
                # Try to parse common formats like "NOV 20", "Juli 20", "May 16"
                import re

                month_day_match = re.search(r"(\w+)\s+(\d+)", entry)
                if month_day_match:
                    month_str, day_str = month_day_match.groups()
                    try:
                        # Normalize month name
                        month_normalized = _normalize_month_names(month_str)
                        # Create a date with fallback year
                        from datetime import date

                        month_num = datetime.strptime(month_normalized, "%b").month
                        day_num = int(day_str)
                        temp_date = date(fallback_year, month_num, day_num)
                        candidate = datetime.combine(temp_date, datetime.min.time())
                        candidate = candidate.replace(tzinfo=timezone.utc)
                    except (ValueError, TypeError):
                        pass

                if candidate is None:
                    date_part, time_part = _extract_display_strings(entry)
                    if date_part:
                        combined = date_part
                        if time_part:
                            combined = f"{date_part} {time_part}"
                        candidate = _maybe_parse_datetime(combined, fallback_year=fallback_year)
            dt = candidate
        if dt and (earliest is None or dt < earliest):
            earliest = dt

    return earliest


def derive_schedule(
    schedule: Iterable[Any] | None, event_datetime: datetime | None = None
) -> TimelineSchedule:
    """
    Build schedule labels for the timeline.

    SIMPLIFIED (MAK-27): Now uses structured event_datetime from database instead of parsing.

    @type schedule: Optional[Iterable[Any]]
    @param schedule: Event schedule entries from database (for display only)

    @type event_datetime: Optional[datetime]
    @param event_datetime: Structured event datetime from database (MAK-27)

    @rtype: TimelineSchedule
    @return: Structured schedule metadata
    """

    # MAK-27: Use structured event_datetime if available (99% of cases)
    if event_datetime:
        date_label, date_full = _format_date_label(event_datetime)
        time_label = _format_time_label(event_datetime)

        return {
            "date_label": date_label,
            "time_label": time_label,
            "date_full": date_full,
            "sort_key": event_datetime,
            "parsed_datetime": event_datetime,
        }

    # Fallback: Legacy parsing for old data without event_datetime
    selected = _pick_schedule_entry(schedule)
    parsed: datetime | None = None

    if isinstance(selected, str):
        parsed = _maybe_parse_datetime(selected, fallback_year=datetime.now(timezone.utc).year)

    if parsed:
        date_label, date_full = _format_date_label(parsed)
        time_label = _format_time_label(parsed)
        sort_key = parsed
    else:
        # No datetime available - use placeholder
        date_label = "Date TBA"
        date_full = "Date to be announced"
        time_label = ""
        sort_key = datetime.min.replace(tzinfo=timezone.utc)

        logger.warning(f"No event_datetime available and failed to parse schedule: {schedule}")

    return {
        "date_label": date_label,
        "time_label": time_label,
        "date_full": date_full,
        "sort_key": sort_key,
        "parsed_datetime": parsed,
    }


def _normalise_phrase(text: str | None) -> str | None:
    """Normalise descriptive strings by trimming whitespace."""

    if not text:
        return None
    cleaned = text.strip()
    return cleaned or None


def _build_social_links(data: dict[str, Any] | None) -> list[TimelineSocialLink]:
    """Convert raw social media dict into label/url pairs."""

    if not isinstance(data, dict):
        return []

    mapping = {
        "website": "WEB",
        "instagram": "INSTAGRAM",
        "facebook": "FACEBOOK",
        "youtube": "YOUTUBE",
        "spotify": "SPOTIFY",
    }

    links: list[TimelineSocialLink] = []
    for key, label in mapping.items():
        value = data.get(key)
        url = value.get("url") or value.get("href") if isinstance(value, dict) else value
        if url:
            links.append({"label": label, "url": str(url)})

    return links


def _build_performer(payload: dict[str, Any]) -> TimelinePerformer:
    """Construct performer information for the panel."""

    social_links = _build_social_links(payload.get("social_media"))
    spotify = payload.get("spotify") or {}
    spotify_url = None
    spotify_embed = None
    genres: list[str] = []

    if isinstance(spotify, dict):
        spotify_url = spotify.get("url")
        # Only generate embed URL if there are top_tracks
        top_tracks = spotify.get("top_tracks", [])
        if isinstance(top_tracks, list) and len(top_tracks) > 0 and spotify_url:
            spotify_embed = spotify_url.replace("open.spotify.com", "open.spotify.com/embed")
        raw_genres = spotify.get("genres") or []
        if isinstance(raw_genres, list):
            genres = [str(item) for item in raw_genres if item]

    return {
        "name": payload.get("name", "Unknown Performer"),
        "entity_type": payload.get("entity_type", "Performer"),
        "description": _normalise_phrase(payload.get("description")),
        "social_links": social_links,
        "spotify_url": spotify_url,
        "spotify_embed_url": spotify_embed,
        "genres": genres[:6],
    }


def _build_venue(payload: dict[str, Any] | None) -> TimelineVenue | None:
    """Construct venue information for the panel."""

    if not isinstance(payload, dict):
        return None

    info = payload.get("google_places") if isinstance(payload, dict) else None
    if isinstance(info, dict):
        address = info.get("address")
        phone = info.get("phone")
        website = info.get("website")
        rating = info.get("rating")
        rating_count = info.get("user_rating_count")
        map_url = info.get("map_url") or info.get("url")
    else:
        address = phone = website = map_url = None
        rating = rating_count = None

    return {
        "name": payload.get("name", "Venue"),
        "address": address,
        "phone": phone,
        "website": website,
        "rating": rating,
        "rating_count": rating_count,
        "description": _normalise_phrase(payload.get("description")),
        "google_map_url": map_url,
    }


def _split_tags(value: str | None) -> list[str]:
    """Split poster descriptors into highlightable tags."""

    if not value:
        return []

    cleaned = value.replace("/", ",").replace("|", ",").replace(";", ",")
    primary_tokens = [token.strip() for token in cleaned.split(",") if token.strip()]

    if len(primary_tokens) > 1:
        return primary_tokens

    fallback = value.replace("/", " ").replace(",", " ").replace("|", " ").replace(";", " ")
    return [token.strip() for token in fallback.split() if token.strip()]


def _normalise_schedule(schedule: Any) -> list[str]:
    """Normalise schedule list for display."""

    lines: list[str] = []
    if isinstance(schedule, list):
        for item in schedule:
            if item:
                lines.append(str(item))
    elif isinstance(schedule, str):
        try:
            parsed = json.loads(schedule)
            if isinstance(parsed, list):
                lines.extend(str(item) for item in parsed if item)
            else:
                lines.append(schedule)
        except json.JSONDecodeError:
            lines.append(schedule)
    return lines


def derive_type_fields(target_audience: str | None, overall_theme: str | None) -> tuple[str, str]:
    """
    Produce the type code and label for the departure board.

    @type target_audience: Optional[str]
    @param target_audience: Poster target audience text

    @type overall_theme: Optional[str]
    @param overall_theme: Poster theme used as fallback

    @rtype: Tuple[str, str]
    @return: Tuple of (type_code, type_label)
    """

    source = _normalise_phrase(target_audience) or _normalise_phrase(overall_theme) or "General"

    tokens = [token for token in source.replace("/", " ").replace(",", " ").split() if token]
    if tokens:
        candidate = "".join(token[0] for token in tokens[:3]).upper()
        if len(candidate) < MIN_CANDIDATE_LENGTH:
            candidate = tokens[0][:3].upper().ljust(3, "X")
    else:
        candidate = "GEN"

    type_label = tokens[0] if tokens else source

    return candidate or "GEN", type_label


def format_price(pricing: Any) -> str:
    """
    Render pricing JSON into a human-friendly string.

    @type pricing: Any
    @param pricing: Raw pricing payload from database

    @rtype: str
    @return: Display string representing the price
    """

    if pricing is None:
        return "Free"

    if isinstance(pricing, str):
        cleaned = pricing.strip()
        return cleaned or "Free"

    if isinstance(pricing, dict):
        pairs = [f"{key}: {value}" for key, value in pricing.items() if value]
        return ", ".join(pairs) if pairs else "Free"

    if isinstance(pricing, (list, tuple)):
        entries = [str(item) for item in pricing if item]
        return ", ".join(entries) if entries else "Free"

    logger.debug("Unexpected pricing payload encountered: %r", pricing)
    return str(pricing)


def build_timeline_event(
    raw_event: dict[str, Any], now: datetime | None = None
) -> tuple[TimelineRow, TimelinePanelData]:
    """
    Convert a raw database event into table row and panel payloads.

    UPDATED (MAK-27): Now uses event_datetime and tag arrays from database.

    @type raw_event: Dict[str, Any]
    @param raw_event: Event dictionary returned by `Database.get_timeline_events`

    @type now: Optional[datetime]
    @param now: Reference time for deterministic tests

    @rtype: Tuple[TimelineRow, TimelinePanelData]
    @return: Row and panel representations sharing identifiers
    """

    _reference_now = now or datetime.now(timezone.utc)

    # MAK-27: Use structured event_datetime from database
    event_datetime = raw_event.get("event_datetime")
    schedule = derive_schedule(raw_event.get("schedule"), event_datetime=event_datetime)

    type_code, type_label = derive_type_fields(
        raw_event.get("target_audience"), raw_event.get("overall_theme")
    )

    title = _normalise_phrase(raw_event.get("title")) or "Untitled Event"
    location = _normalise_phrase(raw_event.get("location")) or "Location TBA"

    description = _normalise_phrase(raw_event.get("description"))
    if not description:
        description = _normalise_phrase(raw_event.get("atmosphere")) or "Details to be announced."

    performer_payloads: list[TimelinePerformer] = []
    venue_payload: TimelineVenue | None = None
    venue_city: str | None = None

    entities_raw = raw_event.get("entities")
    if isinstance(entities_raw, list):
        for entity in entities_raw:
            if not isinstance(entity, dict):
                continue
            entity_type = entity.get("entity_type", "").lower()
            if entity_type == "venue" and venue_payload is None:
                venue_payload = _build_venue(entity)
                # Extract city from venue's Google Places data for slug generation
                google_places = entity.get("google_places")
                if google_places:
                    venue_city = extract_city_from_google_places(google_places)
            else:
                performer_payloads.append(_build_performer(entity))
    else:
        raw_performers = raw_event.get("performers")
        if isinstance(raw_performers, list):
            for name in raw_performers:
                performer_payloads.append(
                    {
                        "name": str(name),
                        "entity_type": "Performer",
                        "social_links": [],
                        "genres": [],
                    }
                )

    earliest_dt = schedule.get("parsed_datetime")
    sort_key = earliest_dt or schedule["sort_key"]

    # Generate URL - prefer slug format when venue city is available
    poster_id = raw_event.get("poster_id")
    if venue_city and title:
        city_slug = create_slug(venue_city)
        event_slug = create_slug(title)
        event_url = f"/events/{city_slug}/{event_slug}/"
    else:
        # Fallback to UUID-based URL if no city available
        event_url = f"/event/{poster_id}"

    row: TimelineRow = {
        "id": poster_id,
        "date": schedule["date_label"],
        "time": schedule["time_label"],
        "title": title,
        "location": location,
        "url": event_url,
        "sort_key": sort_key,
    }

    # MAK-27: Use tag arrays from database instead of splitting text
    atmosphere_tags = raw_event.get("atmosphere_tags") or []
    audience_tags = raw_event.get("audience_tags") or []

    # Backward compatibility: if no tag arrays, split legacy text fields
    if not atmosphere_tags:
        atmosphere_tags = _split_tags(raw_event.get("atmosphere"))
    if not audience_tags:
        audience_tags = _split_tags(raw_event.get("target_audience"))

    seen_genres: set[str] = set()
    genre_tags: list[str] = []
    for performer in performer_payloads:
        for genre in performer.get("genres", []):
            normalised = genre.strip()
            if not normalised:
                continue
            lowered = normalised.lower()
            if lowered in seen_genres:
                continue
            seen_genres.add(lowered)
            genre_tags.append(normalised)

    panel: TimelinePanelData = {
        "id": poster_id,
        "title": title,
        "description": description,
        "time": schedule["time_label"],
        "date_full": schedule["date_full"],
        "location": location,
        "price": format_price(raw_event.get("pricing")),
        "type_code": type_code,
        "type_label": type_label,
        "poster_url": raw_event.get("poster_url"),
        "poster_text": _normalise_phrase(raw_event.get("poster_text")),
        "overall_theme": _normalise_phrase(raw_event.get("overall_theme")),
        "atmosphere_tags": atmosphere_tags,
        "genre_tags": genre_tags,
        "audience_tags": audience_tags,
        "schedule_lines": _normalise_schedule(raw_event.get("schedule")),
        "performers": performer_payloads,
        "venue": venue_payload,
        "event_id": str(raw_event.get("event_id")) if raw_event.get("event_id") else poster_id,
        "detail_url": event_url,
    }

    return row, panel


def choose_default_event(rows: Sequence[TimelineRow], now: datetime | None = None) -> str | None:
    """
    Select the identifier for the default hover panel entry.

    @type rows: Sequence[TimelineRow]
    @param rows: Timeline rows containing sort keys (sorted newest to oldest)

    @type now: Optional[datetime]
    @param now: Reference time for deterministic tests

    @rtype: Optional[str]
    @return: Event identifier or None if the sequence is empty
    """

    if not rows:
        return None

    reference_now = now or datetime.now(timezone.utc)

    # Since rows are sorted newest to oldest, find the first upcoming event
    for row in rows:
        if row["sort_key"] >= reference_now:
            return row["id"]

    # If no upcoming events, return the most recent past event (first in list)
    return rows[0]["id"]
