"""Shared error types for image ingestion utilities."""


class ImageIngestionError(Exception):
    """Base exception for image ingestion related errors."""


class ImageLoadError(ImageIngestionError):
    """Raised when image loading fails."""


class ImageProcessingError(ImageIngestionError):
    """Raised when image processing fails."""
