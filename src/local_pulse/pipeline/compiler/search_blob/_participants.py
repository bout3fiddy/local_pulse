"""Participant and artist extraction from markdown content."""

import re

from ._regex import SearchBlobRegex


class ParticipantExtractor:
    """Extract participant and artist names from markdown."""

    LINEUP_SECTION_NAMES = ("lineup", "program", "participants")
    MIN_ENTITY_NAME_LENGTH = 2

    def __init__(self, *, regex: type[SearchBlobRegex] = SearchBlobRegex) -> None:
        self._regex = regex

    def extract_artists(self, content: str) -> list[str]:
        """Extract unique participant names from entity links (excluding venues)."""
        artists: list[str] = []
        seen: set[str] = set()

        for match in self._regex.ENTITY_PATTERN.finditer(content):
            artist_name = match.group(1).strip()
            entity_type = match.group(2).strip().lower()
            if entity_type == "venue":
                continue
            key = artist_name.lower()
            if key in seen:
                continue
            seen.add(key)
            artists.append(artist_name)

        return artists

    def extract_participants(self, content: str) -> list[str]:
        """Extract participants from lineup/program sections with fallbacks."""
        participants = self.extract_artists(content)
        section_content = self._extract_section_content(content)
        extra_names = self._extract_plain_names(section_content)
        return self._dedupe_names(participants + extra_names)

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
            next_section = self._regex.SECTION_HEADER_PATTERN.search(content[start:])
            if next_section:
                end = start + next_section.start()
            entity_idx = content.find(self._regex.ENTITY_SEPARATOR, start)
            if entity_idx != -1 and entity_idx < end:
                end = entity_idx
            return content[start:end].strip()
        return ""

    def _extract_plain_names(self, section_content: str) -> list[str]:
        """Extract plain participant names from section text."""
        if not section_content:
            return []

        cleaned = self._regex.ENTITY_PATTERN.sub(r"\1", section_content)
        cleaned = self._regex.LEADING_MARKDOWN_PREFIX_PATTERN.sub("", cleaned)
        cleaned = self._regex.FEATURING_PREFIX_PATTERN.sub("", cleaned)
        cleaned = cleaned.replace("\n", ", ")

        names: list[str] = []
        for token in self._regex.NAME_SPLIT_PATTERN.split(cleaned):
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
