"""Tests for model service extractors."""

from unittest.mock import MagicMock

import numpy as np
import pytest

from apps.model_service.extractors.mobilenet_extractor import MobileNetExtractor


def test_extract_embedding_returns_expected_dim() -> None:
    extractor = MobileNetExtractor()
    dummy_embedding = np.array([0.1, 0.2, 0.3], dtype=np.float32)
    extractor._extractor = MagicMock()
    extractor._extractor.extract.return_value = dummy_embedding
    extractor._loader._device = "cpu"

    result = extractor.extract_embedding(b"image-bytes")

    assert result.embedding.shape[0] == 3
    assert result.embedding is dummy_embedding
    assert result.model_name == extractor.model_name
    assert extractor.stats["total_extractions"] == 1


def test_extract_embedding_rejects_invalid_bytes() -> None:
    extractor = MobileNetExtractor()
    extractor._extractor = MagicMock()
    extractor._extractor.extract.side_effect = ValueError("Image bytes cannot be empty")
    extractor._loader._device = "cpu"

    with pytest.raises(ValueError, match="Image bytes cannot be empty"):
        extractor.extract_embedding(b"")
