"""Tests for model service extractors."""

from unittest.mock import MagicMock

import numpy as np
import pytest

from apps.model_service.extractors.mobilenet_extractor import (
    EmbeddingExtractor,
    ImagePreprocessor,
    MobileNetExtractor,
    ModelLoader,
)

MODEL_NAME = "mobilenet_v3_large"
INVALID_MODEL = "unsupported"
IMAGE_PATH = " "
IMAGE_BYTES = b""
SIMILARITY_INPUT = np.array([1.0, 0.0], dtype=np.float32)
SIMILARITY_OTHER = np.array([0.5, 0.5], dtype=np.float32)
EXPECTED_SIMILARITY = 0.5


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


def test_model_loader_rejects_invalid_model() -> None:
    loader = ModelLoader(model_name=INVALID_MODEL)

    with pytest.raises(ValueError, match="Unsupported model"):
        loader.load()


def test_embedding_extractor_rejects_empty_sources() -> None:
    extractor = EmbeddingExtractor(ModelLoader(model_name=MODEL_NAME), ImagePreprocessor())

    with pytest.raises(ValueError, match="Image path cannot be empty"):
        extractor._load_image(IMAGE_PATH)

    with pytest.raises(ValueError, match="Image bytes cannot be empty"):
        extractor._load_image(IMAGE_BYTES)


def test_mobile_net_extractor_stats_when_empty() -> None:
    extractor = MobileNetExtractor()

    stats = extractor.get_extraction_stats()

    assert stats["message"] == "No extractions performed yet"


def test_compute_similarity_returns_float() -> None:
    result = MobileNetExtractor.compute_similarity(SIMILARITY_INPUT, SIMILARITY_OTHER)

    assert result == EXPECTED_SIMILARITY
