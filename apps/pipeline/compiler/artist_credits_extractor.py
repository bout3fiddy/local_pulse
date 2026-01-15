"""Extract artist credits from Pulse Script markdown."""

from __future__ import annotations

import re
from dataclasses import dataclass

from apps.frontend.services.slug_service import create_slug
from apps.shared.constants import MAX_ARTIST_CREDITS_PER_POSTER


@dataclass(frozen=True)
class ArtistCreditEntry:
    name: str
    slug: str
    role: str | None = None


SECTION_HEADER_PATTERN = re.compile(r"^##\s+.+$", re.MULTILINE)
ARTWORK_HEADER_PATTERN = re.compile(r"^##\s*(Artwork|Credits)\b.*$", re.IGNORECASE | re.MULTILINE)
CREDIT_LINE_PATTERN = re.compile(r"^\s*-\s*(?:\*\*(?P<role>[^*]+?)\*\*:?\s*)?(?P<names>.+?)\s*$")
NAME_SPLIT_PATTERN = re.compile(r"\s+(?:and|&)\s+|,")
LINK_PATTERN = re.compile(r"\[([^\]]+)\]\([^)]+\)")
MARKDOWN_DECORATION_PATTERN = re.compile(r"[*_`]+")


def extract_artist_credits_from_pulse_script(
    pulse_script: str,
) -> list[ArtistCreditEntry] | None:
    """
    Extract artist credits from the Pulse Script.

    @param pulse_script: Sanitized Pulse Script markdown.
    @return: Parsed artist credits, or None if no artwork section found.
    """
    section = _extract_artwork_section(pulse_script)
    if section is None:
        return None

    credits = _parse_artwork_section(section)
    return credits[:MAX_ARTIST_CREDITS_PER_POSTER]


def _extract_artwork_section(pulse_script: str) -> str | None:
    if not pulse_script:
        return None

    match = ARTWORK_HEADER_PATTERN.search(pulse_script)
    if not match:
        return None

    start = match.end()
    next_header = SECTION_HEADER_PATTERN.search(pulse_script, start)
    end = next_header.start() if next_header else len(pulse_script)
    return pulse_script[start:end].strip()


def _parse_artwork_section(section: str) -> list[ArtistCreditEntry]:
    if not section:
        return []

    credits: list[ArtistCreditEntry] = []
    seen: set[tuple[str, str | None]] = set()

    for line in section.splitlines():
        line = line.strip()
        if not line:
            continue
        if not line.startswith("-"):
            continue

        match = CREDIT_LINE_PATTERN.match(line)
        if not match:
            continue

        role = _clean_role(match.group("role")) if match.group("role") else None
        names_text = match.group("names")
        for name in _split_names(names_text):
            cleaned_name = _clean_text(name)
            if not cleaned_name:
                continue

            slug = create_slug(cleaned_name)
            if not slug:
                continue

            resolved_role = role or "Artwork"
            key = (slug, resolved_role)
            if key in seen:
                continue

            seen.add(key)
            credits.append(
                ArtistCreditEntry(
                    name=cleaned_name,
                    slug=slug,
                    role=resolved_role,
                )
            )

            if len(credits) >= MAX_ARTIST_CREDITS_PER_POSTER:
                return credits

    return credits


def _split_names(names_text: str) -> list[str]:
    cleaned = _strip_markdown(names_text)
    tokens = NAME_SPLIT_PATTERN.split(cleaned)
    return [token.strip() for token in tokens if token and token.strip()]


def _strip_markdown(value: str) -> str:
    text = LINK_PATTERN.sub(r"\1", value)
    text = MARKDOWN_DECORATION_PATTERN.sub("", text)
    return text


def _clean_text(value: str | None) -> str:
    if not value:
        return ""
    return _strip_markdown(value).strip()


def _clean_role(value: str | None) -> str:
    return _clean_text(value).rstrip(":")


__all__ = ["ArtistCreditEntry", "extract_artist_credits_from_pulse_script"]
