"""Centralized regex registry shared by search blob parser components."""

import re


class SearchBlobRegex:
    """Centralized regex registry shared by parser components."""

    ENTITY_SEPARATOR = "## Entity:"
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
    NAME_SPLIT_PATTERN = re.compile(r"\s+(?:and|&)\s+|,")
    LEADING_COMMA_PATTERN = re.compile(r"^,\s*")
    LEADING_MARKDOWN_PREFIX_PATTERN = re.compile(r"^[\s>*-]+", re.MULTILINE)
    FEATURING_PREFIX_PATTERN = re.compile(r"(?i)\bfeaturing\b[:\s]*")
    MARKDOWN_LINK_PATTERN = re.compile(r"\[([^\]]+)\]\([^)]+\)")
    MARKDOWN_EMPHASIS_PATTERN = re.compile(r"\*{1,2}([^*]+)\*{1,2}")
    MARKDOWN_HEADER_PATTERN = re.compile(r"^#+\s*", re.MULTILINE)
    MARKDOWN_LIST_PATTERN = re.compile(r"^\s*[-*]\s+", re.MULTILINE)
    INLINE_URL_PATTERN = re.compile(r"https?://\S+")
    WHITESPACE_PATTERN = re.compile(r"\s+")
    RECURRING_WEEKDAY_PATTERN = re.compile(
        r"\bevery\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        re.IGNORECASE,
    )
    RECURRING_FREQUENCY_PATTERN = re.compile(r"\b(weekly|bi-weekly|monthly)\b", re.IGNORECASE)
