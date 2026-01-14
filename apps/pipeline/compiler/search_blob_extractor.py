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
    - DateParser: Handles all date parsing and normalization (SRP)
    - MarkdownFieldExtractor: Extracts structured fields from markdown (SRP)
    - SearchBlobBuilder: Orchestrates extraction and builds final blob (SRP)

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
        "participants": ["Artist 1", "Artist 2"],
        "tags": ["jazz", "fusion", "intimate"],
        "genre_tags": ["jazz", "fusion"],
        "vibe_tags": ["intimate"],
        "style_tags": [],
        "mood_tags": [],
        "type_tags": ["concert"],
        "event_type": "concert",
        "is_recurring": false,
        "recurrence_pattern": null,
        "is_multi_day": false,
        "ticketing_url": "https://...",
        "full_text": "Full searchable text..."
    }
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from apps.pipeline.parsing.date_parser import (
    parse_date_to_iso,
)
from apps.pipeline.parsing.date_parser import (
    parse_multi_day_dates as shared_parse_multi_day_dates,
)
from apps.shared.locale_data import (
    ALL_STREET_INDICATORS,
    get_country_names_set,
    get_weekday_number,
    normalize_recurrence_keyword,
)

logger = logging.getLogger(__name__)

DateToISOCallable = Callable[[str, str | None], str | None]
MultiDayDatesCallable = Callable[[str], list[str]]


class DateParser:
    """
    Adapter for shared date parsing utilities.

    Wraps the shared date_parser module functions to maintain backwards
    compatibility with the class-based interface used by SearchBlobBuilder.
    """

    def __init__(self, region: str | None = None) -> None:
        self._region = region

    def parse_to_iso(self, date_str: str, time_str: str | None = None) -> str | None:
        """Delegate to shared parse_date_to_iso."""
        return parse_date_to_iso(date_str, time_str, region=self._region)

    def parse_multi_day_dates(self, date_str: str) -> list[str]:
        """Delegate to shared parse_multi_day_dates."""
        return shared_parse_multi_day_dates(date_str, region=self._region)


# =============================================================================
# MarkdownFieldExtractor - Single Responsibility: Extract fields from markdown
# =============================================================================


@dataclass
class VenueInfo:
    """Venue information extracted from markdown."""

    name: str | None = None
    address: str | None = None


class MarkdownFieldExtractor:
    """
    Extracts structured fields from Pulse Script markdown.

    Single Responsibility: Markdown parsing and field extraction.
    Open/Closed: New field types can be extracted via the generic extract_field method.
    """

    TAG_FIELD_MAP = {
        "genre_tags": "Genre",
        "vibe_tags": "Vibe",
        "style_tags": "Style",
        "mood_tags": "Mood",
        "type_tags": "Type",
    }
    TAG_FIELDS = tuple(TAG_FIELD_MAP.values())

    # Country names to filter from city extraction (internationalized)
    COUNTRY_NAMES = get_country_names_set()

    # Street indicators for city extraction (internationalized, all languages)
    STREET_INDICATORS = ALL_STREET_INDICATORS

    ENTITY_SEPARATOR = "=== ENTITY:"
    TITLE_PATTERN = re.compile(r"^#\s+(.+)$", re.MULTILINE)
    VENUE_PATTERN = re.compile(r"-\s+\*\*Venue:\*\*\s*(.+)$", re.MULTILINE | re.IGNORECASE)
    VENUE_LINK_PATTERN = re.compile(r"\[([^\]]+)\]\(@venue\)")
    ENTITY_PATTERN = re.compile(r"\[([^\]]+)\]\(@([a-zA-Z_]+)\)")
    URL_PATTERN = re.compile(
        r"-\s+\*\*Ticketing:\*\*\s*(https?://\S+)", re.MULTILINE | re.IGNORECASE
    )
    TICKETING_PATTERN = re.compile(
        r"-\s+\*\*(Ticketing|Tickets|Buy\s+Tickets|Ticket)\s*:?\*\*:?[\t ]*(https?://\S+)",
        re.MULTILINE | re.IGNORECASE,
    )
    POSTAL_PATTERN_NL = re.compile(r"^\d{4}\s*[A-Z]{2}\s+(.+)$")
    POSTAL_PATTERN_GENERIC = re.compile(r"^\d{4,5}\s+(.+)$")
    SECTION_HEADER_PATTERN = re.compile(r"^##\s+(.+)$", re.MULTILINE)
    LINEUP_SECTION_NAMES = ("lineup", "program", "participants")
    NAME_SPLIT_PATTERN = re.compile(r"\s+(?:and|&)\s+|,")
    MIN_ENTITY_NAME_LENGTH = 2

    def extract_main_content(self, pulse_script: str) -> str:
        """Extract main content, excluding entity sections."""
        if self.ENTITY_SEPARATOR in pulse_script:
            return pulse_script.split(self.ENTITY_SEPARATOR)[0].strip()
        return pulse_script.strip()

    def extract_title(self, content: str) -> str | None:
        """Extract title from H1 heading."""
        match = self.TITLE_PATTERN.search(content)
        return match.group(1).strip() if match else None

    def extract_field(self, content: str, field_name: str) -> str | None:
        """
        Extract a field value from markdown info block.

        Generic method - follows OCP by allowing any field extraction.

        @param content: Markdown content
        @param field_name: Field name (e.g., "Date", "Time", "Price")
        @return: Field value or None
        """
        pattern = rf"-\s+\*\*{re.escape(field_name)}:\*\*\s*(.+)$"
        match = re.search(pattern, content, re.MULTILINE | re.IGNORECASE)
        return match.group(1).strip() if match else None

    def extract_venue(self, content: str) -> VenueInfo:
        """Extract venue name and address."""
        match = self.VENUE_PATTERN.search(content)
        if not match:
            return VenueInfo()

        venue_line = match.group(1).strip()
        link_match = self.VENUE_LINK_PATTERN.search(venue_line)

        if link_match:
            venue_name = link_match.group(1).strip()
            address_part = venue_line[link_match.end() :].strip()
            address_part = re.sub(r"^,\s*", "", address_part)
            return VenueInfo(name=venue_name, address=address_part or None)

        # Fallback: split on comma
        parts = venue_line.split(",", 1)
        return VenueInfo(
            name=parts[0].strip(), address=parts[1].strip() if len(parts) > 1 else None
        )

    def extract_city_from_address(self, address: str | None) -> str | None:
        """Extract city name from address string."""
        if not address:
            return None

        parts = [p.strip() for p in address.split(",")]

        for part in reversed(parts):
            city = self._extract_city_from_part(part)
            if city:
                return city

        return None

    def _extract_city_from_part(self, part: str) -> str | None:
        """Try to extract city name from a single address part."""
        if not part or part.lower() in self.COUNTRY_NAMES:
            return None

        # Try Dutch postal format: "1234 AB Utrecht"
        match = self.POSTAL_PATTERN_NL.match(part)
        if match:
            city = match.group(1).strip()
            if city and len(city) > 1:
                return city

        # Try generic postal format: "12345 Berlin"
        match = self.POSTAL_PATTERN_GENERIC.match(part)
        if match:
            city = match.group(1).strip()
            if city and len(city) > 1:
                return city

        # Check if it's likely a city (not a street, not too short)
        words = part.lower().split()
        has_digits = any(any(c.isdigit() for c in word) for word in words)
        has_street_indicator = any(word in self.STREET_INDICATORS for word in words)
        min_city_name_length = 3

        if has_digits or has_street_indicator or len(part) < min_city_name_length:
            return None

        return part

    def extract_artists(self, content: str) -> list[str]:
        """Extract unique participant names from entity links (excluding venues)."""
        artists = []
        seen: set[str] = set()

        for match in self.ENTITY_PATTERN.finditer(content):
            artist_name = match.group(1).strip()
            entity_type = match.group(2).strip().lower()
            if entity_type == "venue":
                continue
            if artist_name.lower() not in seen:
                artists.append(artist_name)
                seen.add(artist_name.lower())

        return artists

    def extract_participants(self, content: str) -> list[str]:
        """Extract participants from lineup/program sections with fallbacks."""
        participants = self.extract_artists(content)
        section_content = self._extract_section_content(content)
        extra_names = self._extract_plain_names(section_content)
        return self._dedupe_names(participants + extra_names)

    def _split_tags(self, value: str | None) -> list[str]:
        """Split comma-separated tags into normalized, deduplicated list."""
        if not value:
            return []

        tags: list[str] = []
        seen: set[str] = set()
        for raw in value.split(","):
            tag = raw.strip().lower()
            if tag and tag not in seen:
                tags.append(tag)
                seen.add(tag)

        return tags

    def _extract_section_content(self, content: str) -> str:
        """Extract content from lineup/program/participants section."""
        for section_name in self.LINEUP_SECTION_NAMES:
            pattern = re.compile(
                rf"^##\s+{re.escape(section_name)}\s*$",
                re.IGNORECASE | re.MULTILINE,
            )
            match = pattern.search(content)
            if not match:
                continue
            start = match.end()
            end = len(content)
            next_section = self.SECTION_HEADER_PATTERN.search(content[start:])
            if next_section:
                end = start + next_section.start()
            entity_idx = content.find(self.ENTITY_SEPARATOR, start)
            if entity_idx != -1 and entity_idx < end:
                end = entity_idx
            return content[start:end].strip()
        return ""

    def _extract_plain_names(self, section_content: str) -> list[str]:
        """Extract plain participant names from section text."""
        if not section_content:
            return []

        cleaned = re.sub(self.ENTITY_PATTERN, r"\1", section_content)
        cleaned = re.sub(r"^[\s>*-]+", "", cleaned, flags=re.MULTILINE)
        cleaned = re.sub(r"(?i)\bfeaturing\b[:\s]*", "", cleaned)
        cleaned = cleaned.replace("\n", ", ")

        names: list[str] = []
        for token in self.NAME_SPLIT_PATTERN.split(cleaned):
            name = token.strip()
            if len(name) < self.MIN_ENTITY_NAME_LENGTH:
                continue
            names.append(name)
        return names

    def _dedupe_names(self, names: list[str]) -> list[str]:
        """Deduplicate names while preserving order."""
        seen: set[str] = set()
        deduped: list[str] = []
        for name in names:
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(name)
        return deduped

    def extract_tag_groups(self, content: str) -> dict[str, list[str]]:
        """Extract tag groups keyed by field name (Genre/Vibe/Style/Mood/Type)."""
        tag_groups: dict[str, list[str]] = {}

        for group_key, field_name in self.TAG_FIELD_MAP.items():
            value = self.extract_field(content, field_name)
            if group_key == "genre_tags" and not value:
                value = self.extract_field(content, "Genres")
            tag_groups[group_key] = self._split_tags(value)

        return tag_groups

    def flatten_tag_groups(self, tag_groups: dict[str, list[str]]) -> list[str]:
        """Flatten tag groups into a single deduplicated list."""
        tags: list[str] = []
        seen: set[str] = set()

        for group in tag_groups.values():
            for tag in group:
                if tag and tag not in seen:
                    tags.append(tag)
                    seen.add(tag)

        return tags

    def extract_tags(self, content: str) -> list[str]:
        """Extract tags from configured tag fields."""
        tag_groups = self.extract_tag_groups(content)
        return self.flatten_tag_groups(tag_groups)

    def extract_ticketing_url(self, content: str) -> str | None:
        """Extract ticketing URL."""
        match = self.TICKETING_PATTERN.search(content)
        if match:
            return match.group(2).strip()
        match = self.URL_PATTERN.search(content)
        return match.group(1).strip() if match else None

    def build_full_text(self, content: str) -> str:
        """Build full-text search blob by stripping markdown."""
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", content)  # Links
        text = re.sub(r"\*{1,2}([^*]+)\*{1,2}", r"\1", text)  # Bold/italic
        text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE)  # Headers
        text = re.sub(r"^\s*[-*]\s+", "", text, flags=re.MULTILINE)  # List items
        text = re.sub(r"https?://\S+", "", text)  # URLs
        text = re.sub(r"\s+", " ", text)  # Whitespace
        return text.strip()


# =============================================================================
# RecurrenceDetector - Single Responsibility: Detect recurring patterns
# =============================================================================


class RecurrenceDetector:
    """
    Detects recurring event patterns in content.

    Supports multiple languages for weekday names and recurrence keywords
    via the locale_data module.
    """

    # English pattern for quick matching (still useful for "every X" pattern)
    WEEKDAY_PATTERN = re.compile(
        r"\bevery\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.IGNORECASE
    )
    FREQUENCY_PATTERN = re.compile(r"\b(weekly|bi-weekly|monthly)\b", re.IGNORECASE)

    def detect(self, content: str) -> tuple[bool, str | None]:
        """
        Detect if content describes a recurring event.

        Supports multiple languages for weekday detection.

        @return: Tuple of (is_recurring, pattern_name)
        """
        # First try English "every X" pattern
        match = self.WEEKDAY_PATTERN.search(content)
        if match:
            return True, f"every_{match.group(1).lower()}"

        # Try frequency patterns
        match = self.FREQUENCY_PATTERN.search(content)
        if match:
            return True, match.group(1).lower()

        # Check for multilingual weekday names with recurrence keywords
        content_lower = content.lower()
        words = content_lower.split()

        # Look for recurrence keywords in any language
        for word_index, word in enumerate(words):
            normalized = normalize_recurrence_keyword(word)
            if normalized == "every":
                # Look for weekday name after "every" equivalent
                for following_word in words[word_index + 1 : word_index + 3]:
                    weekday_num = get_weekday_number(following_word)
                    if weekday_num is not None:
                        # Map number back to English weekday name for pattern storage
                        weekday_names = [
                            "monday",
                            "tuesday",
                            "wednesday",
                            "thursday",
                            "friday",
                            "saturday",
                            "sunday",
                        ]
                        return True, f"every_{weekday_names[weekday_num]}"
            elif normalized in ("weekly", "bi-weekly", "monthly"):
                return True, normalized

        return False, None


# =============================================================================
# SearchBlobBuilder - Orchestrates extraction (Facade pattern)
# =============================================================================


@dataclass
class SearchBlob:
    """Search blob data structure."""

    title: str | None = None
    date: str | None = None
    time: str | None = None
    price: str | None = None
    event_datetime: str | None = None
    event_datetimes: list[str] = field(default_factory=list)
    venue_name: str | None = None
    venue_address: str | None = None
    venue_city: str | None = None
    artists: list[str] = field(default_factory=list)
    participants: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    genre_tags: list[str] = field(default_factory=list)
    vibe_tags: list[str] = field(default_factory=list)
    style_tags: list[str] = field(default_factory=list)
    mood_tags: list[str] = field(default_factory=list)
    type_tags: list[str] = field(default_factory=list)
    event_type: str | None = None
    is_recurring: bool = False
    recurrence_pattern: str | None = None
    is_multi_day: bool = False
    ticketing_url: str | None = None
    full_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "title": self.title,
            "date": self.date,
            "time": self.time,
            "price": self.price,
            "event_datetime": self.event_datetime,
            "event_datetimes": self.event_datetimes,
            "venue_name": self.venue_name,
            "venue_address": self.venue_address,
            "venue_city": self.venue_city,
            "artists": self.artists,
            "participants": self.participants,
            "tags": self.tags,
            "genre_tags": self.genre_tags,
            "vibe_tags": self.vibe_tags,
            "style_tags": self.style_tags,
            "mood_tags": self.mood_tags,
            "type_tags": self.type_tags,
            "event_type": self.event_type,
            "is_recurring": self.is_recurring,
            "recurrence_pattern": self.recurrence_pattern,
            "is_multi_day": self.is_multi_day,
            "ticketing_url": self.ticketing_url,
            "full_text": self.full_text,
        }


@dataclass
class SearchBlobComponents:
    """Intermediate extraction components for SearchBlob assembly."""

    title: str | None
    date: str | None
    time: str | None
    price: str | None
    venue_info: VenueInfo
    venue_city: str | None
    artists: list[str]
    participants: list[str]
    tags: list[str]
    tag_groups: dict[str, list[str]]
    type_tags: list[str]
    event_type: str | None
    ticketing_url: str | None
    full_text: str


class SearchBlobBuilder:
    """
    Builds SearchBlob from Pulse Script markdown.

    Follows Single Responsibility: Orchestrates extraction components.
    Uses Dependency Injection: Accepts extractors as dependencies.
    """

    def __init__(
        self,
        field_extractor: MarkdownFieldExtractor | None = None,
        date_parser: DateParser | None = None,
        recurrence_detector: RecurrenceDetector | None = None,
        *,
        region: str | None = None,
        date_to_iso: DateToISOCallable | None = None,
        parse_multi_day_dates: MultiDayDatesCallable | None = None,
    ) -> None:
        """
        Initialize with optional dependency injection.

        @param field_extractor: Markdown field extractor
        @param date_parser: Date parser
        @param recurrence_detector: Recurrence pattern detector
        """
        self.field_extractor = field_extractor or MarkdownFieldExtractor()
        self.date_parser = date_parser
        if date_parser is not None:
            self._parse_to_iso = date_parser.parse_to_iso
            self._parse_multi_day_dates = date_parser.parse_multi_day_dates
        else:
            self._parse_to_iso = date_to_iso or (
                lambda date_str, time_str=None: parse_date_to_iso(date_str, time_str, region=region)
            )
            self._parse_multi_day_dates = parse_multi_day_dates or (
                lambda date_str: shared_parse_multi_day_dates(date_str, region=region)
            )
        self.recurrence_detector = recurrence_detector or RecurrenceDetector()

    def build(self, pulse_script: str) -> SearchBlob:
        """
        Build SearchBlob from Pulse Script.

        @param pulse_script: Compiled Pulse Script markdown
        @return: SearchBlob with extracted fields
        """
        if not pulse_script or not pulse_script.strip():
            logger.warning("Empty pulse script provided to build search blob")
            return SearchBlob()

        main_content = self.field_extractor.extract_main_content(pulse_script)

        components = self._extract_components(main_content)
        event_datetime, event_datetimes, is_multi_day = self._parse_dates(
            components.date,
            components.time,
        )
        is_recurring, recurrence_pattern = self.recurrence_detector.detect(main_content)

        blob = self._assemble_blob(
            components=components,
            event_datetime=event_datetime,
            event_datetimes=event_datetimes,
            is_multi_day=is_multi_day,
            is_recurring=is_recurring,
            recurrence_pattern=recurrence_pattern,
        )

        logger.info(
            f"📋 Extracted search_blob: title='{components.title}', "
            f"venue='{components.venue_info.name}', "
            f"city='{components.venue_city}', "
            f"artists={len(components.artists)}, tags={len(components.tags)}, "
            f"recurring={is_recurring}, multi_day={is_multi_day}"
        )

        return blob

    def _extract_components(self, main_content: str) -> SearchBlobComponents:
        # Extract basic fields
        title = self.field_extractor.extract_title(main_content)
        date = self.field_extractor.extract_field(main_content, "Date")
        time = self.field_extractor.extract_field(main_content, "Time")
        price = self.field_extractor.extract_field(main_content, "Price")
        if not price:
            for alt_field in ("Pricing", "Cost"):
                price = self.field_extractor.extract_field(main_content, alt_field)
                if price:
                    break

        venue_info = self.field_extractor.extract_venue(main_content)
        venue_city = self.field_extractor.extract_city_from_address(venue_info.address)

        artists = self.field_extractor.extract_artists(main_content)
        participants = self.field_extractor.extract_participants(main_content)
        if not artists and participants:
            artists = participants

        tag_groups = self.field_extractor.extract_tag_groups(main_content)
        tags = self.field_extractor.flatten_tag_groups(tag_groups)
        type_tags = tag_groups.get("type_tags", [])
        event_type_field = self.field_extractor.extract_field(main_content, "Event Type")
        type_tags, event_type = self._normalize_type_tags(event_type_field, type_tags)

        ticketing_url = self.field_extractor.extract_ticketing_url(main_content)
        full_text = self.field_extractor.build_full_text(main_content)

        return SearchBlobComponents(
            title=title,
            date=date,
            time=time,
            price=price,
            venue_info=venue_info,
            venue_city=venue_city,
            artists=artists,
            participants=participants,
            tags=tags,
            tag_groups=tag_groups,
            type_tags=type_tags,
            event_type=event_type,
            ticketing_url=ticketing_url,
            full_text=full_text,
        )

    def _normalize_type_tags(
        self,
        event_type_field: str | None,
        type_tags: list[str],
    ) -> tuple[list[str], str | None]:
        if event_type_field and event_type_field.lower() not in [t.lower() for t in type_tags]:
            type_tags = [event_type_field.lower(), *type_tags]
        event_type = event_type_field or (type_tags[0] if type_tags else None)
        return type_tags, event_type

    def _parse_dates(
        self,
        date: str | None,
        time: str | None,
    ) -> tuple[str | None, list[str], bool]:
        event_datetime = self._parse_to_iso(date, time) if date else None
        event_datetimes = self._parse_multi_day_dates(date) if date else []
        is_multi_day = len(event_datetimes) > 1
        return event_datetime, event_datetimes, is_multi_day

    def _assemble_blob(
        self,
        *,
        components: SearchBlobComponents,
        event_datetime: str | None,
        event_datetimes: list[str],
        is_multi_day: bool,
        is_recurring: bool,
        recurrence_pattern: str | None,
    ) -> SearchBlob:
        return SearchBlob(
            title=components.title,
            date=components.date,
            time=components.time,
            price=components.price,
            event_datetime=event_datetime,
            event_datetimes=event_datetimes,
            venue_name=components.venue_info.name,
            venue_address=components.venue_info.address,
            venue_city=components.venue_city,
            artists=components.artists,
            participants=components.participants or components.artists,
            tags=components.tags,
            genre_tags=components.tag_groups.get("genre_tags", []),
            vibe_tags=components.tag_groups.get("vibe_tags", []),
            style_tags=components.tag_groups.get("style_tags", []),
            mood_tags=components.tag_groups.get("mood_tags", []),
            type_tags=components.type_tags,
            event_type=components.event_type,
            is_recurring=is_recurring,
            recurrence_pattern=recurrence_pattern,
            is_multi_day=is_multi_day,
            ticketing_url=components.ticketing_url,
            full_text=components.full_text,
        )


# =============================================================================
# Public API - Backwards compatible function
# =============================================================================


def extract_search_blob(pulse_script: str, *, region: str | None = None) -> dict[str, Any]:
    """
    Extract searchable metadata from compiled Pulse Script.

    This is the main public API, maintained for backwards compatibility.

    @param pulse_script: Compiled Pulse Script markdown
    @param region: Optional region code to disambiguate date parsing
    @return: Dictionary with extracted search fields
    """
    builder = SearchBlobBuilder(region=region)
    blob = builder.build(pulse_script)
    return blob.to_dict()


# Export main function
__all__ = [
    "extract_search_blob",
    "SearchBlobBuilder",
    "SearchBlob",
    "MarkdownFieldExtractor",
    "DateParser",
    "RecurrenceDetector",
]
