"""Tests for enrichment protocol imports."""

from local_pulse.pipeline.enrichment.protocols import (
    ContentModeratorProtocol,
    PlacesExtractorProtocol,
    VisionProcessorProtocol,
    VisionStorageProtocol,
)


def test_protocols_imports_without_circular_error() -> None:
    """Protocol classes should import without triggering circular import errors."""
    assert ContentModeratorProtocol is not None
    assert PlacesExtractorProtocol is not None
    assert VisionProcessorProtocol is not None
    assert VisionStorageProtocol is not None
