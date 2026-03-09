"""Markdown field extraction - thin facade over focused parser components."""

import re

from ._participants import ParticipantExtractor
from ._regex import SearchBlobRegex
from ._venue import CityExtractor, VenueExtractor, VenueInfo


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

    ENTITY_SEPARATOR = SearchBlobRegex.ENTITY_SEPARATOR
    TITLE_PATTERN = SearchBlobRegex.TITLE_PATTERN
    URL_PATTERN = SearchBlobRegex.URL_PATTERN
    TICKETING_PATTERN = SearchBlobRegex.TICKETING_PATTERN

    def __init__(
        self,
        *,
        venue_extractor: VenueExtractor | None = None,
        city_extractor: CityExtractor | None = None,
        participant_extractor: ParticipantExtractor | None = None,
        regex: type[SearchBlobRegex] = SearchBlobRegex,
    ) -> None:
        self._regex = regex
        self._venue_extractor = venue_extractor or VenueExtractor(regex=regex)
        self._city_extractor = city_extractor or CityExtractor(regex=regex)
        self._participant_extractor = participant_extractor or ParticipantExtractor(regex=regex)

    def extract_main_content(self, pulse_script: str) -> str:
        """Extract main content, excluding entity sections."""
        if self._regex.ENTITY_SEPARATOR in pulse_script:
            return pulse_script.split(self._regex.ENTITY_SEPARATOR)[0].strip()
        return pulse_script.strip()

    def extract_title(self, content: str) -> str | None:
        """Extract title from H1 heading."""
        match = self._regex.TITLE_PATTERN.search(content)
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
        return self._venue_extractor.extract(content)

    def extract_city_from_address(self, address: str | None) -> str | None:
        """Extract city name from address string."""
        return self._city_extractor.extract_city_from_address(address)

    def extract_artists(self, content: str) -> list[str]:
        """Extract unique participant names from entity links (excluding venues)."""
        return self._participant_extractor.extract_artists(content)

    def extract_participants(self, content: str) -> list[str]:
        """Extract participants from lineup/program sections with fallbacks."""
        return self._participant_extractor.extract_participants(content)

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
        match = self._regex.TICKETING_PATTERN.search(content)
        if match:
            return match.group(2).strip()
        match = self._regex.URL_PATTERN.search(content)
        return match.group(1).strip() if match else None

    def build_full_text(self, content: str) -> str:
        """Build full-text search blob by stripping markdown."""
        text = self._regex.MARKDOWN_LINK_PATTERN.sub(r"\1", content)
        text = self._regex.MARKDOWN_EMPHASIS_PATTERN.sub(r"\1", text)
        text = self._regex.MARKDOWN_HEADER_PATTERN.sub("", text)
        text = self._regex.MARKDOWN_LIST_PATTERN.sub("", text)
        text = self._regex.INLINE_URL_PATTERN.sub("", text)
        text = self._regex.WHITESPACE_PATTERN.sub(" ", text)
        return text.strip()
