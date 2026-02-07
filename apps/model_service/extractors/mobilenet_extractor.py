"""MobileNetV3 embedding extraction for poster deduplication."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from io import BytesIO

import numpy as np
import torch
from PIL import Image
from torchvision import models, transforms

logger = logging.getLogger(__name__)

DEFAULT_MODEL_NAME = "mobilenet_v3_large"
DEFAULT_EMBEDDING_DIM = 960

ImageSource = str | bytes | BytesIO


@dataclass(frozen=True)
class EmbeddingResult:
    """Container for embedding extraction result."""

    embedding: np.ndarray
    processing_time: float
    model_name: str


class ModelLoader:
    """Lazy model loader for MobileNetV3."""

    def __init__(self, model_name: str, device: str | None = None) -> None:
        self._model_name = model_name
        self._device = device
        self._model: torch.nn.Module | None = None

    def load(self) -> torch.nn.Module:
        if self._model is None:
            self._initialize_model()
        return self._model

    @property
    def device(self) -> str:
        if self._device is None:
            self._device = self._select_device()
        return self._device

    def _select_device(self) -> str:
        if torch.cuda.is_available():
            logger.info("Using CUDA GPU")
            return "cuda"
        if torch.backends.mps.is_available():
            logger.info("Using Apple Silicon GPU (MPS)")
            return "mps"
        logger.info("Using CPU")
        return "cpu"

    def _initialize_model(self) -> None:
        logger.info("Loading MobileNetV3 Large model...")

        if self._model_name != DEFAULT_MODEL_NAME:
            raise ValueError(f"Unsupported model: {self._model_name}")

        base_model = models.mobilenet_v3_large(
            weights=models.MobileNet_V3_Large_Weights.IMAGENET1K_V1
        )
        self._model = torch.nn.Sequential(
            base_model.features,
            base_model.avgpool,
            torch.nn.Flatten(),
        )
        self._model.to(self.device)
        self._model.eval()
        logger.info("Model loaded: %s on %s", self._model_name, self.device)


class ImagePreprocessor:
    """Preprocess images for MobileNetV3."""

    def __init__(self) -> None:
        self._transform = transforms.Compose(
            [
                transforms.Resize(256),
                transforms.CenterCrop(224),
                transforms.ToTensor(),
                transforms.Normalize(
                    mean=[0.485, 0.456, 0.406],
                    std=[0.229, 0.224, 0.225],
                ),
            ]
        )

    def preprocess(self, image: Image.Image, device: str) -> torch.Tensor:
        return self._transform(image).unsqueeze(0).to(device)


class EmbeddingExtractor:
    """Extract normalized embeddings from images."""

    def __init__(self, model_loader: ModelLoader, preprocessor: ImagePreprocessor) -> None:
        self._model_loader = model_loader
        self._preprocessor = preprocessor

    def extract(self, image_source: ImageSource) -> np.ndarray:
        image = self._load_image(image_source)
        model = self._model_loader.load()
        tensor = self._preprocessor.preprocess(image, self._model_loader.device)

        with torch.no_grad():
            features = model(tensor)
            embedding = features.squeeze().cpu().numpy()

        return embedding / np.linalg.norm(embedding)

    def _load_image(self, image_source: ImageSource) -> Image.Image:
        if isinstance(image_source, str):
            if not image_source.strip():
                raise ValueError("Image path cannot be empty")
            return Image.open(image_source).convert("RGB")

        if isinstance(image_source, bytes):
            if not image_source:
                raise ValueError("Image bytes cannot be empty")
            return Image.open(BytesIO(image_source)).convert("RGB")

        if isinstance(image_source, BytesIO):
            if image_source.getbuffer().nbytes == 0:
                raise ValueError("Image buffer is empty")
            return Image.open(image_source).convert("RGB")

        raise ValueError(f"Unsupported image source type: {type(image_source)}")


class MobileNetExtractor:
    """MobileNetV3 Large embedding extractor."""

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME, device: str | None = None) -> None:
        self.model_name = model_name
        self._loader = ModelLoader(model_name=model_name, device=device)
        self._preprocessor = ImagePreprocessor()
        self._extractor = EmbeddingExtractor(self._loader, self._preprocessor)
        self.stats = {
            "total_extractions": 0,
            "total_processing_time": 0.0,
            "device_used": None,
        }
        logger.info("MobileNetExtractor initialized (model: %s)", model_name)

    def extract_embedding(self, image_source: ImageSource) -> EmbeddingResult:
        start_time = time.time()
        embedding = self._extractor.extract(image_source)
        processing_time = time.time() - start_time

        self.stats["total_extractions"] += 1
        self.stats["total_processing_time"] += processing_time
        self.stats["device_used"] = self._loader.device

        return EmbeddingResult(
            embedding=embedding,
            processing_time=processing_time,
            model_name=self.model_name,
        )

    def warmup(self) -> None:
        """Load model weights eagerly to avoid first-request cold latency."""
        self._loader.load()

    @staticmethod
    def compute_similarity(embedding1: np.ndarray, embedding2: np.ndarray) -> float:
        return float(np.dot(embedding1, embedding2))

    def get_extraction_stats(self) -> dict[str, object]:
        total = self.stats["total_extractions"]
        if total == 0:
            return {"message": "No extractions performed yet"}

        avg_time = self.stats["total_processing_time"] / total
        return {
            "total_extractions": total,
            "total_processing_time": round(self.stats["total_processing_time"], 2),
            "average_processing_time": round(avg_time, 3),
            "device_used": self.stats["device_used"],
            "model": self.model_name,
            "embedding_dim": DEFAULT_EMBEDDING_DIM,
        }
