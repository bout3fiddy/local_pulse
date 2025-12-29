"""
MobileNetV3 Large Embedding Extractor for Poster Deduplication

Purpose:
    Extracts visual embeddings using MobileNetV3 Large (960 dimensions).
    These embeddings enable accurate duplicate detection even when posters are
    photographed from different angles, lighting, and distances.

Design Decisions:
    - Uses MobileNetV3 Large pre-trained on ImageNet
    - 960-dimensional embeddings (fits Supabase pgvector limit of 2000)
    - L2 normalization for cosine similarity
    - GPU support (MPS/CUDA) with CPU fallback
    - Lazy model loading for fast imports
    - ~21MB model size (vs ~100MB for ResNet50)
"""

import logging
import time
from dataclasses import dataclass
from io import BytesIO

import numpy as np
import torch
from PIL import Image
from torchvision import models, transforms

logger = logging.getLogger(__name__)


@dataclass
class EmbeddingResult:
    """
    Container for embedding extraction result.

    @param embedding: 960-dimensional normalized feature vector
    @param processing_time: Extraction time in seconds
    @param model_name: Model identifier
    """

    embedding: np.ndarray
    processing_time: float
    model_name: str


class MobileNetExtractor:
    """
    MobileNetV3 Large embedding extractor.

    Provides robust visual similarity detection for poster deduplication
    by extracting semantic feature representations that are invariant to
    photographic variations (angle, lighting, distance, quality).
    """

    def __init__(self, model_name: str = "mobilenet_v3_large", device: str | None = None):
        """
        Initialize MobileNet extractor.

        @param model_name: Model to use (only 'mobilenet_v3_large' supported)
        @param device: 'cuda', 'mps', or 'cpu' (auto-detected if None)
        """
        self.model_name = model_name
        self._model = None
        self._transform = None
        self._device = device

        # Statistics tracking
        self.stats = {"total_extractions": 0, "total_processing_time": 0.0, "device_used": None}

        logger.info(f"MobileNetExtractor initialized (model: {model_name})")

    def _initialize_model(self):
        """
        Lazy initialization of model and transforms.

        This allows fast imports without loading the model until needed.
        """
        if self._model is not None:
            return

        logger.info("Loading MobileNetV3 Large model...")

        # Auto-detect device if not specified
        if self._device is None:
            if torch.cuda.is_available():
                self._device = "cuda"
                logger.info("   Using CUDA GPU")
            elif torch.backends.mps.is_available():
                self._device = "mps"
                logger.info("   Using Apple Silicon GPU (MPS)")
            else:
                self._device = "cpu"
                logger.info("   Using CPU")

        self.stats["device_used"] = self._device

        # Load MobileNetV3 Large
        if self.model_name == "mobilenet_v3_large":
            base_model = models.mobilenet_v3_large(
                weights=models.MobileNet_V3_Large_Weights.IMAGENET1K_V1
            )
            # Extract features without classification head
            # MobileNetV3 structure: features -> avgpool -> classifier
            self._model = torch.nn.Sequential(
                base_model.features,
                base_model.avgpool,
                torch.nn.Flatten(),
            )
        else:
            raise ValueError(f"Unsupported model: {self.model_name}")

        self._model.to(self._device)
        self._model.eval()

        # Image preprocessing pipeline (ImageNet normalization)
        self._transform = transforms.Compose(
            [
                transforms.Resize(256),
                transforms.CenterCrop(224),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
            ]
        )

        logger.info(f"Model loaded: {self.model_name} on {self._device} (960-dim embeddings)")

    def extract_embedding(self, image_source: str | bytes | BytesIO) -> EmbeddingResult:
        """
        Extract embedding from an image.

        @param image_source: Path to image file, bytes, or BytesIO object
        @return: EmbeddingResult with normalized 960-dim embedding
        """
        self._initialize_model()

        start_time = time.time()

        if isinstance(image_source, str) and not image_source.strip():
            raise ValueError("Image path cannot be empty")
        if isinstance(image_source, bytes) and not image_source:
            raise ValueError("Image bytes cannot be empty")
        if isinstance(image_source, BytesIO) and image_source.getbuffer().nbytes == 0:
            raise ValueError("Image buffer is empty")

        try:
            # Load image from various sources
            if isinstance(image_source, str):
                img = Image.open(image_source).convert("RGB")
            elif isinstance(image_source, bytes):
                img = Image.open(BytesIO(image_source)).convert("RGB")
            elif isinstance(image_source, BytesIO):
                img = Image.open(image_source).convert("RGB")
            else:
                raise ValueError(f"Unsupported image source type: {type(image_source)}")

            # Preprocess and extract
            img_tensor = self._transform(img).unsqueeze(0).to(self._device)

            with torch.no_grad():
                features = self._model(img_tensor)
                embedding = features.squeeze().cpu().numpy()

            # L2 normalization for cosine similarity
            embedding = embedding / np.linalg.norm(embedding)

            processing_time = time.time() - start_time

            # Update stats
            self.stats["total_extractions"] += 1
            self.stats["total_processing_time"] += processing_time

            logger.debug(f"Extracted embedding ({processing_time:.3f}s)")

            return EmbeddingResult(
                embedding=embedding,
                processing_time=processing_time,
                model_name=self.model_name,
            )

        except Exception as e:
            logger.error(f"Failed to extract embedding: {e}")
            raise

    @staticmethod
    def compute_similarity(embedding1: np.ndarray, embedding2: np.ndarray) -> float:
        """
        Compute cosine similarity between two normalized embeddings.

        Since embeddings are L2-normalized, cosine similarity = dot product.

        @param embedding1: First embedding (normalized)
        @param embedding2: Second embedding (normalized)
        @return: Similarity score (0-1, higher = more similar)
        """
        return float(np.dot(embedding1, embedding2))

    def get_extraction_stats(self) -> dict:
        """
        Get performance statistics.

        @return: Dictionary with extraction statistics
        """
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
            "embedding_dim": 960,
        }
