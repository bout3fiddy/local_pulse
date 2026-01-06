"""Tests for model service extractors."""

from io import BytesIO
from unittest.mock import MagicMock, patch

import numpy as np
import torch
import pytest

from apps.model_service.extractors.mobilenet_extractor import (
    EmbeddingExtractor,
    ImagePreprocessor,
    MobileNetExtractor,
    ModelLoader,
    DEFAULT_MODEL_NAME,
    DEFAULT_EMBEDDING_DIM,
)

MODEL_NAME = "mobilenet_v3_large"
INVALID_MODEL = "unsupported"
IMAGE_PATH = " "
IMAGE_BYTES = b""
SIMILARITY_INPUT = np.array([1.0, 0.0], dtype=np.float32)
SIMILARITY_OTHER = np.array([0.5, 0.5], dtype=np.float32)
EXPECTED_SIMILARITY = 0.5
CUDA_DEVICE = "cuda"
MPS_DEVICE = "mps"
CPU_DEVICE = "cpu"
EXPECTED_DIM = 2
EMBEDDING_VALUES = np.array([3.0, 4.0], dtype=np.float32)
NORMALIZED_VALUES = np.array([0.6, 0.8], dtype=np.float32)
IMAGE_CONTENT = b"image"
UNSUPPORTED_SOURCE = 123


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


def test_model_loader_load_initializes_model() -> None:
    loader = ModelLoader(model_name=MODEL_NAME)
    sentinel_model = MagicMock()

    def _initialize() -> None:
        loader._model = sentinel_model

    with patch.object(loader, "_initialize_model", side_effect=_initialize) as mock_init:
        result = loader.load()

    assert result is sentinel_model
    mock_init.assert_called_once()


def test_model_loader_selects_cuda_device() -> None:
    loader = ModelLoader(model_name=MODEL_NAME, device=None)

    with (
        patch("apps.model_service.extractors.mobilenet_extractor.torch.cuda.is_available", return_value=True),
        patch("apps.model_service.extractors.mobilenet_extractor.torch.backends.mps.is_available", return_value=False),
    ):
        assert loader.device == CUDA_DEVICE


def test_model_loader_selects_mps_device() -> None:
    loader = ModelLoader(model_name=MODEL_NAME, device=None)

    with (
        patch("apps.model_service.extractors.mobilenet_extractor.torch.cuda.is_available", return_value=False),
        patch("apps.model_service.extractors.mobilenet_extractor.torch.backends.mps.is_available", return_value=True),
    ):
        assert loader.device == MPS_DEVICE


def test_model_loader_selects_cpu_device() -> None:
    loader = ModelLoader(model_name=MODEL_NAME, device=None)

    with (
        patch("apps.model_service.extractors.mobilenet_extractor.torch.cuda.is_available", return_value=False),
        patch("apps.model_service.extractors.mobilenet_extractor.torch.backends.mps.is_available", return_value=False),
    ):
        assert loader.device == CPU_DEVICE


def test_model_loader_initializes_model_for_default_name() -> None:
    loader = ModelLoader(model_name=DEFAULT_MODEL_NAME, device=CPU_DEVICE)
    base_model = MagicMock()
    base_model.features = MagicMock()
    base_model.avgpool = MagicMock()
    sequential = MagicMock()

    with (
        patch(
            "apps.model_service.extractors.mobilenet_extractor.models.mobilenet_v3_large",
            return_value=base_model,
        ),
        patch(
            "apps.model_service.extractors.mobilenet_extractor.torch.nn.Sequential",
            return_value=sequential,
        ),
    ):
        loader._initialize_model()

    sequential.to.assert_called_once_with(CPU_DEVICE)
    sequential.eval.assert_called_once()


def test_image_preprocessor_runs_transform() -> None:
    preprocessor = ImagePreprocessor()
    tensor = MagicMock()
    tensor.unsqueeze.return_value = tensor
    tensor.to.return_value = tensor
    preprocessor._transform = MagicMock(return_value=tensor)

    result = preprocessor.preprocess(MagicMock(), CPU_DEVICE)

    assert result is tensor
    tensor.unsqueeze.assert_called_once()
    tensor.to.assert_called_once_with(CPU_DEVICE)


def test_embedding_extractor_returns_normalized_embedding() -> None:
    loader = MagicMock()
    loader.device = CPU_DEVICE
    loader.load.return_value = MagicMock(return_value=torch.tensor(EMBEDDING_VALUES))

    preprocessor = MagicMock()
    preprocessor.preprocess.return_value = torch.tensor(EMBEDDING_VALUES)

    extractor = EmbeddingExtractor(loader, preprocessor)
    extractor._load_image = MagicMock(return_value=MagicMock())

    result = extractor.extract("path")

    np.testing.assert_allclose(result, NORMALIZED_VALUES)


def test_embedding_extractor_loads_bytesio_and_rejects_unknown() -> None:
    extractor = EmbeddingExtractor(ModelLoader(model_name=MODEL_NAME), ImagePreprocessor())

    with pytest.raises(ValueError, match="Image buffer is empty"):
        extractor._load_image(BytesIO())

    with pytest.raises(ValueError, match="Unsupported image source type"):
        extractor._load_image(UNSUPPORTED_SOURCE)


def test_get_extraction_stats_returns_averages() -> None:
    extractor = MobileNetExtractor()
    extractor.stats["total_extractions"] = EXPECTED_DIM
    extractor.stats["total_processing_time"] = float(EXPECTED_DIM)
    extractor.stats["device_used"] = CPU_DEVICE

    stats = extractor.get_extraction_stats()

    assert stats["total_extractions"] == EXPECTED_DIM
    assert stats["embedding_dim"] == DEFAULT_EMBEDDING_DIM
