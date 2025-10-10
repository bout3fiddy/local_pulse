"""Compatibility wrapper for image ingestion utilities."""

from __future__ import annotations

from apps.de_onderbuik.scrapers.ingest_image import (  # noqa: F401
    DEFAULT_OCR_PROMPT,
    ImageIngestionError,
    ImageIngestor,
    ImageLoadError,
    ImageProcessingError,
    extract_text_from_image,
)

__all__ = [
    "ImageIngestor",
    "ImageIngestionError",
    "ImageLoadError",
    "ImageProcessingError",
    "extract_text_from_image",
    "DEFAULT_OCR_PROMPT",
]
