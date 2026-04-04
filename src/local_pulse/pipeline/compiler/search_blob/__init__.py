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
    - Shared date parser module handles all date parsing and normalization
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

from typing import Any

from ._builder import SearchBlobBuilder
from ._fields import MarkdownFieldExtractor
from ._models import SearchBlob
from ._participants import ParticipantExtractor
from ._recurrence import RecurrenceDetector
from ._regex import SearchBlobRegex
from ._venue import CityExtractor, VenueExtractor, VenueInfo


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


def build_search_blob_from_payload(
    payload: "IndexingPayload",  # noqa: F821 -- forward ref resolved at runtime
    *,
    pulse_script: str = "",
) -> dict[str, Any]:
    """Build a search blob dict directly from a structured ``IndexingPayload``.

    This is the preferred path: it avoids reparsing compiled markdown and
    instead uses the structured data that was already available from the
    organizer agent analysis and venue resolution stages.

    @param payload: Structured indexing payload from upstream stages
    @param pulse_script: Compiled Pulse Script (used only for full_text generation)
    @return: Dictionary with the same shape as ``extract_search_blob`` output
    """
    from local_pulse.pipeline.compiler.indexing_payload import IndexingPayload  # noqa: F811

    if not isinstance(payload, IndexingPayload):
        raise TypeError(f"Expected IndexingPayload, got {type(payload).__name__}")

    full_text = payload.full_text
    if not full_text and pulse_script:
        extractor = MarkdownFieldExtractor()
        main_content = extractor.extract_main_content(pulse_script)
        full_text = extractor.build_full_text(main_content)

    # Enrich full_text with structured fields so the FTS tsvector
    # (which derives from full_text) covers venue, artist, and genre terms.
    extras: list[str] = []
    for val in (payload.title, payload.venue_name, payload.venue_city, payload.event_type):
        if val and val.strip():
            extras.append(val.strip())
    for lst in (payload.artists, payload.genre_tags, payload.tags):
        extras.extend(s.strip() for s in lst if isinstance(s, str) and s.strip())
    if extras:
        suffix = " ".join(extras)
        full_text = f"{full_text} {suffix}" if full_text else suffix

    return SearchBlob(
        title=payload.title,
        date=payload.date,
        time=payload.time,
        price=payload.price,
        event_datetime=payload.event_datetime,
        event_datetimes=list(payload.event_datetimes),
        venue_name=payload.venue_name,
        venue_address=payload.venue_address,
        venue_city=payload.venue_city,
        artists=list(payload.artists),
        participants=list(payload.participants) or list(payload.artists),
        tags=list(payload.tags),
        genre_tags=list(payload.genre_tags),
        vibe_tags=list(payload.vibe_tags),
        style_tags=list(payload.style_tags),
        mood_tags=list(payload.mood_tags),
        type_tags=list(payload.type_tags),
        event_type=payload.event_type,
        is_recurring=payload.is_recurring,
        recurrence_pattern=payload.recurrence_pattern,
        is_multi_day=payload.is_multi_day,
        ticketing_url=payload.ticketing_url,
        full_text=full_text,
    ).to_dict()


__all__ = [
    "CityExtractor",
    "MarkdownFieldExtractor",
    "ParticipantExtractor",
    "RecurrenceDetector",
    "SearchBlob",
    "SearchBlobBuilder",
    "SearchBlobRegex",
    "VenueExtractor",
    "VenueInfo",
    "build_search_blob_from_payload",
    "extract_search_blob",
]
