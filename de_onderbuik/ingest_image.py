"""Compatibility wrapper for image ingestion utilities."""

from __future__ import annotations

from de_onderbuik.scrapers.ingest_image import (  # noqa: F401
    ImageIngestor,
    ImageIngestionError,
    ImageLoadError,
    ImageProcessingError,
    extract_text_from_image,
    DEFAULT_OCR_PROMPT,
)

__all__ = [
    "ImageIngestor",
    "ImageIngestionError",
    "ImageLoadError",
    "ImageProcessingError",
    "extract_text_from_image",
    "DEFAULT_OCR_PROMPT",
]
