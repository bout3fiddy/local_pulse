"""Tests for ingestion extractors package marker module."""

import local_pulse.ingestion.extractors as ingestion_extractors


def test_ingestion_extractors_exports_are_empty() -> None:
    assert ingestion_extractors.__all__ == []
