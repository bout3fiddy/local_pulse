"""
SSCD Embedding Extractor for Poster Deduplication

Purpose:
    Extracts high-quality visual embeddings using ResNet50 (SSCD-like approach).
    These embeddings enable accurate duplicate detection even when posters are
    photographed from different angles, lighting, and distances.

Critical Components:
    - SSCDExtractor: Main class for embedding extraction
    - EmbeddingResult: Container for embedding and metadata
    - Cosine similarity calculation for duplicate detection
    - Model caching and reuse for efficiency

Navigation:
    - extract_embedding(): Main entry point for single image
    - extract_batch(): Batch processing for efficiency
    - compute_similarity(): Compare two embeddings
    - are_similar(): Duplicate detection with threshold

Design Decisions:
    - Uses ResNet50 pre-trained on ImageNet (SSCD-like backbone)
    - 2048-dimensional embeddings (ResNet50 final layer)
    - L2 normalization for cosine similarity
    - GPU support (MPS/CUDA) with CPU fallback
    - Lazy model loading for fast imports
    - Comprehensive logging for debugging
"""

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
import torch
import torchvision.models as models
import torchvision.transforms as transforms
from PIL import Image

logger = logging.getLogger(__name__)


@dataclass
class EmbeddingResult:
    """
    Container for SSCD embedding extraction result.
    
    @param embedding: 2048-dimensional normalized feature vector
    @param processing_time: Extraction time in seconds
    @param model_name: Model identifier
    @param image_path: Source image path
    """
    embedding: np.ndarray
    processing_time: float
    model_name: str
    image_path: str


class SSCDExtractor:
    """
    SSCD-like embedding extractor using ResNet50.
    
    Provides robust visual similarity detection for poster deduplication
    by extracting semantic feature representations that are invariant to
    photographic variations (angle, lighting, distance, quality).
    """
    
    def __init__(self, model_name: str = "resnet50", device: Optional[str] = None):
        """
        Initialize SSCD extractor.
        
        @param model_name: Model to use ('resnet50' recommended)
        @param device: 'cuda', 'mps', or 'cpu' (auto-detected if None)
        """
        self.model_name = model_name
        self._model = None
        self._transform = None
        self._device = device
        
        # Statistics tracking
        self.stats = {
            'total_extractions': 0,
            'total_processing_time': 0.0,
            'device_used': None
        }
        
        logger.info(f"SSCDExtractor initialized (model: {model_name})")
    
    def _initialize_model(self):
        """
        Lazy initialization of model and transforms.
        
        This allows fast imports without loading the model until needed.
        """
        if self._model is not None:
            return
        
        logger.info("🔧 Loading SSCD model...")
        
        # Auto-detect device if not specified
        if self._device is None:
            if torch.cuda.is_available():
                self._device = 'cuda'
                logger.info("   🚀 Using CUDA GPU")
            elif torch.backends.mps.is_available():
                self._device = 'mps'
                logger.info("   🍎 Using Apple Silicon GPU (MPS)")
            else:
                self._device = 'cpu'
                logger.info("   💻 Using CPU")
        
        self.stats['device_used'] = self._device
        
        # Load ResNet50 and remove classification layer
        if self.model_name == "resnet50":
            base_model = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V1)
            self._model = torch.nn.Sequential(*list(base_model.children())[:-1])
        else:
            raise ValueError(f"Unsupported model: {self.model_name}")
        
        self._model.to(self._device)
        self._model.eval()
        
        # Image preprocessing pipeline
        self._transform = transforms.Compose([
            transforms.Resize(256),
            transforms.CenterCrop(224),
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225]
            )
        ])
        
        logger.info(f"✅ Model loaded: {self.model_name} on {self._device}")
    
    def extract_embedding(self, image_path: str) -> EmbeddingResult:
        """
        Extract embedding from a single image.
        
        @param image_path: Path to image file
        @return: EmbeddingResult with normalized embedding
        """
        self._initialize_model()
        
        start_time = time.time()
        
        try:
            # Load and preprocess image
            img = Image.open(image_path).convert('RGB')
            img_tensor = self._transform(img).unsqueeze(0).to(self._device)
            
            # Extract features
            with torch.no_grad():
                features = self._model(img_tensor)
                embedding = features.squeeze().cpu().numpy()
            
            # L2 normalization for cosine similarity
            embedding = embedding / np.linalg.norm(embedding)
            
            processing_time = time.time() - start_time
            
            # Update stats
            self.stats['total_extractions'] += 1
            self.stats['total_processing_time'] += processing_time
            
            logger.debug(f"Extracted embedding: {Path(image_path).name} ({processing_time:.3f}s)")
            
            return EmbeddingResult(
                embedding=embedding,
                processing_time=processing_time,
                model_name=self.model_name,
                image_path=image_path
            )
            
        except Exception as e:
            logger.error(f"Failed to extract embedding from {image_path}: {e}")
            raise
    
    def extract_batch(self, image_paths: List[str], batch_size: int = 8) -> List[EmbeddingResult]:
        """
        Extract embeddings from multiple images in batches.
        
        Batch processing is more efficient than processing one-by-one,
        especially on GPU.
        
        @param image_paths: List of image file paths
        @param batch_size: Number of images to process simultaneously
        @return: List of EmbeddingResults
        """
        self._initialize_model()
        
        results = []
        
        logger.info(f"🔍 Extracting embeddings for {len(image_paths)} images (batch_size={batch_size})")
        
        for i in range(0, len(image_paths), batch_size):
            batch_paths = image_paths[i:i + batch_size]
            batch_start = time.time()
            
            try:
                # Load and preprocess batch
                batch_tensors = []
                valid_paths = []
                
                for path in batch_paths:
                    try:
                        img = Image.open(path).convert('RGB')
                        img_tensor = self._transform(img)
                        batch_tensors.append(img_tensor)
                        valid_paths.append(path)
                    except Exception as e:
                        logger.warning(f"Failed to load {path}: {e}")
                
                if not batch_tensors:
                    continue
                
                # Stack into batch and move to device
                batch = torch.stack(batch_tensors).to(self._device)
                
                # Extract features for batch
                with torch.no_grad():
                    features = self._model(batch)
                    embeddings = features.squeeze().cpu().numpy()
                
                # Handle single image case (no batch dimension)
                if len(valid_paths) == 1:
                    embeddings = embeddings.reshape(1, -1)
                
                # Normalize each embedding
                for j, (path, embedding) in enumerate(zip(valid_paths, embeddings)):
                    embedding = embedding / np.linalg.norm(embedding)
                    
                    results.append(EmbeddingResult(
                        embedding=embedding,
                        processing_time=(time.time() - batch_start) / len(valid_paths),
                        model_name=self.model_name,
                        image_path=path
                    ))
                
                self.stats['total_extractions'] += len(valid_paths)
                
            except Exception as e:
                logger.error(f"Batch processing failed: {e}")
        
        logger.info(f"✅ Extracted {len(results)} embeddings")
        return results
    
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
    
    @staticmethod
    def are_similar(
        embedding1: np.ndarray,
        embedding2: np.ndarray,
        threshold: float = 0.80
    ) -> Tuple[bool, float]:
        """
        Check if two embeddings represent similar images.
        
        @param embedding1: First embedding
        @param embedding2: Second embedding
        @param threshold: Similarity threshold (0.78-0.85 recommended)
        @return: Tuple of (is_similar, similarity_score)
        """
        similarity = SSCDExtractor.compute_similarity(embedding1, embedding2)
        is_similar = similarity >= threshold
        
        return is_similar, similarity
    
    def get_extraction_stats(self) -> dict:
        """
        Get performance statistics.
        
        @return: Dictionary with extraction statistics
        """
        total = self.stats['total_extractions']
        
        if total == 0:
            return {"message": "No extractions performed yet"}
        
        avg_time = self.stats['total_processing_time'] / total
        
        return {
            'total_extractions': total,
            'total_processing_time': round(self.stats['total_processing_time'], 2),
            'average_processing_time': round(avg_time, 3),
            'device_used': self.stats['device_used'],
            'model': self.model_name
        }
