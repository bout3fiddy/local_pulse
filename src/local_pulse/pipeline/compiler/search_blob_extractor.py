"""Backward-compatibility shim - re-exports from search_blob package.

All classes and functions have been moved to
``local_pulse.pipeline.compiler.search_blob``.  This module re-exports them
so existing ``from local_pulse.pipeline.compiler.search_blob_extractor import …``
statements continue to work.
"""

from local_pulse.pipeline.compiler.search_blob import (  # noqa: F401
    CityExtractor,
    MarkdownFieldExtractor,
    ParticipantExtractor,
    RecurrenceDetector,
    SearchBlob,
    SearchBlobBuilder,
    SearchBlobRegex,
    VenueExtractor,
    VenueInfo,
    build_search_blob_from_payload,
    extract_search_blob,
)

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
