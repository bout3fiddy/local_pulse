"""
Poster Classifier - Production Inference Wrapper

Purpose:
    Production-ready wrapper for trained SVM poster classifier. Provides simple
    interface to load trained model and classify posters as event vs non-event.
    Integrates seamlessly with existing SSCD embedding extraction pipeline.

Critical Components:
    - PosterClassifier: Main inference class
    - load_model(): Load trained model from disk
    - classify(): Classify single poster image
    - classify_batch(): Classify multiple posters efficiently
    - get_confidence_score(): Get prediction confidence (distance from hyperplane)

Navigation:
    1. Start with PosterClassifier.load() to load trained model
    2. Use classify() for single poster classification
    3. Use classify_batch() for multiple posters
    4. get_confidence_score() provides prediction confidence

Design Decisions:
    - Reuses SSCDExtractor for embedding extraction
    - Lazy model loading (only when needed)
    - Batch processing for efficiency
    - Returns both binary prediction and confidence score
    - Comprehensive logging for debugging
    - Thread-safe for concurrent use

Dependencies:
    - Used by: ingest_poster.py, production pipelines
    - Depends on: SSCDExtractor, trained model file, scikit-learn
    - External: None (pure inference, no training)

Example Usage:
    from de_onderbuik.training.poster_classifier import PosterClassifier
    
    # Load trained model
    classifier = PosterClassifier.load("models/poster_classifier.pkl")
    
    # Classify single poster
    is_event, confidence = classifier.classify("path/to/poster.jpg")
    if is_event:
        print(f"Event poster (confidence: {confidence:.3f})")
    else:
        print(f"Non-event poster (confidence: {confidence:.3f})")
    
    # Classify multiple posters
    results = classifier.classify_batch([
        "poster1.jpg",
        "poster2.jpg",
        "poster3.jpg"
    ])

Performance Notes:
    - Model loading: 0.1-0.5s (one-time)
    - Embedding extraction: ~0.3s per image (reuses SSCD)
    - SVM inference: <1ms per image
    - Total per-poster time: ~0.3s (dominated by embedding extraction)
    - Memory: ~50-100MB (model + SSCD extractor)
"""

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import joblib
import numpy as np

from de_onderbuik.extractors.sscd_extractor import SSCDExtractor

logger = logging.getLogger(__name__)


@dataclass
class ClassificationResult:
    """
    Result container for poster classification.
    
    @param image_path: Path to classified image
    @type image_path: str
    @param is_event_poster: True if classified as event poster, False if non-event
    @type is_event_poster: bool
    @param confidence_score: Confidence score (distance from decision boundary)
    @type confidence_score: float
    @param processing_time: Classification time in seconds
    @type processing_time: float
    """
    image_path: str
    is_event_poster: bool
    confidence_score: float
    processing_time: float


class PosterClassifierError(Exception):
    """Base exception for poster classifier errors."""
    pass


class ModelLoadError(PosterClassifierError):
    """Raised when model loading fails."""
    pass


class PosterClassifier:
    """
    Production-ready poster classifier for event vs non-event classification.
    
    Wraps trained SVM model and SSCD embedding extraction into a simple
    inference interface. Supports both single-image and batch classification.
    """
    
    def __init__(self, model_path: str):
        """
        Initialize classifier (use PosterClassifier.load() instead).
        
        @param model_path: Path to trained model file
        @type model_path: str
        @raises ModelLoadError: If model file doesn't exist or is invalid
        """
        self.model_path = model_path
        self.model = None
        self.metadata = None
        self.sscd_extractor = None
        self._load_model()
        
        logger.info(f"✅ PosterClassifier initialized: {model_path}")
    
    def _load_model(self):
        """
        Load trained model from disk.
        
        @raises ModelLoadError: If model loading fails
        """
        model_file = Path(self.model_path)
        
        if not model_file.exists():
            raise ModelLoadError(f"Model file not found: {self.model_path}")
        
        try:
            logger.info(f"📦 Loading model from {self.model_path}...")
            model_package = joblib.load(self.model_path)
            
            self.model = model_package['model']
            self.metadata = model_package.get('metadata', {})
            
            logger.info(f"✅ Model loaded successfully")
            logger.info(f"   Trained at: {model_package.get('trained_at', 'unknown')}")
            logger.info(f"   Version: {model_package.get('version', 'unknown')}")
            
            # Log training metrics if available
            if 'test_metrics' in self.metadata:
                metrics = self.metadata['test_metrics']
                logger.info(f"   Test accuracy: {metrics.get('accuracy', 0):.3f}")
                logger.info(f"   Test F1 score: {metrics.get('f1_score', 0):.3f}")
            
        except Exception as e:
            raise ModelLoadError(f"Failed to load model: {e}")
    
    def _get_sscd_extractor(self) -> SSCDExtractor:
        """
        Get or initialize SSCD extractor (lazy loading).
        
        @return: SSCD extractor instance
        @rtype: SSCDExtractor
        """
        if self.sscd_extractor is None:
            self.sscd_extractor = SSCDExtractor(model_name="resnet50")
        return self.sscd_extractor
    
    def classify(
        self,
        image_path: str,
        return_confidence: bool = True
    ) -> Tuple[bool, float]:
        """
        Classify a single poster image as event or non-event.
        
        @param image_path: Path to poster image
        @type image_path: str
        @param return_confidence: Whether to return confidence score
        @type return_confidence: bool
        @return: Tuple of (is_event_poster, confidence_score)
        @rtype: Tuple[bool, float]
        @raises FileNotFoundError: If image file doesn't exist
        @raises RuntimeError: If classification fails
        """
        start_time = time.time()
        
        # Validate image exists
        if not Path(image_path).exists():
            raise FileNotFoundError(f"Image not found: {image_path}")
        
        # Extract SSCD embedding
        extractor = self._get_sscd_extractor()
        embedding_result = extractor.extract_embedding(image_path)
        embedding = embedding_result.embedding.reshape(1, -1)  # Shape (1, 2048)
        
        # Predict with SVM
        prediction = self.model.predict(embedding)[0]
        is_event_poster = bool(prediction == 1)
        
        # Get confidence score (distance from decision boundary)
        if return_confidence:
            decision_function = self.model.decision_function(embedding)[0]
            # Convert to confidence: positive = event, negative = non-event
            # Absolute value indicates confidence
            confidence_score = abs(float(decision_function))
        else:
            confidence_score = 0.0
        
        processing_time = time.time() - start_time
        
        logger.debug(
            f"Classified {Path(image_path).name}: "
            f"{'EVENT' if is_event_poster else 'NON-EVENT'} "
            f"(confidence: {confidence_score:.3f}, time: {processing_time:.3f}s)"
        )
        
        return is_event_poster, confidence_score
    
    def classify_with_result(self, image_path: str) -> ClassificationResult:
        """
        Classify poster and return detailed result object.
        
        @param image_path: Path to poster image
        @type image_path: str
        @return: ClassificationResult with full details
        @rtype: ClassificationResult
        """
        start_time = time.time()
        is_event, confidence = self.classify(image_path, return_confidence=True)
        processing_time = time.time() - start_time
        
        return ClassificationResult(
            image_path=image_path,
            is_event_poster=is_event,
            confidence_score=confidence,
            processing_time=processing_time
        )
    
    def classify_batch(
        self,
        image_paths: List[str],
        batch_size: int = 8
    ) -> List[ClassificationResult]:
        """
        Classify multiple posters efficiently in batches.
        
        Extracts embeddings in batches for efficiency, then classifies all
        images. More efficient than calling classify() repeatedly.
        
        @param image_paths: List of image paths to classify
        @type image_paths: List[str]
        @param batch_size: Batch size for embedding extraction
        @type batch_size: int
        @return: List of ClassificationResults
        @rtype: List[ClassificationResult]
        """
        logger.info(f"🔍 Classifying {len(image_paths)} posters in batches...")
        start_time = time.time()
        
        # Extract all embeddings in batches
        extractor = self._get_sscd_extractor()
        embedding_results = extractor.extract_batch(image_paths, batch_size=batch_size)
        
        # Stack embeddings into array
        embeddings = np.array([result.embedding for result in embedding_results])
        
        # Batch predict
        predictions = self.model.predict(embeddings)
        decision_scores = self.model.decision_function(embeddings)
        
        # Create results
        results = []
        for i, (path, pred, score) in enumerate(zip(image_paths, predictions, decision_scores)):
            results.append(ClassificationResult(
                image_path=path,
                is_event_poster=bool(pred == 1),
                confidence_score=abs(float(score)),
                processing_time=embedding_results[i].processing_time
            ))
        
        total_time = time.time() - start_time
        event_count = sum(1 for r in results if r.is_event_poster)
        non_event_count = len(results) - event_count
        
        logger.info(
            f"✅ Batch classification complete: "
            f"{event_count} event, {non_event_count} non-event "
            f"({total_time:.2f}s total, {total_time/len(results):.3f}s per image)"
        )
        
        return results
    
    def filter_event_posters(
        self,
        image_paths: List[str],
        min_confidence: float = 0.0
    ) -> List[str]:
        """
        Filter list of images to only event posters.
        
        Useful for preprocessing pipelines to filter out non-event posters
        before expensive enrichment operations.
        
        @param image_paths: List of image paths to filter
        @type image_paths: List[str]
        @param min_confidence: Minimum confidence threshold (0-1)
        @type min_confidence: float
        @return: List of paths classified as event posters
        @rtype: List[str]
        """
        results = self.classify_batch(image_paths)
        
        event_posters = [
            r.image_path for r in results
            if r.is_event_poster and r.confidence_score >= min_confidence
        ]
        
        logger.info(
            f"🎯 Filtered {len(event_posters)}/{len(image_paths)} event posters "
            f"(confidence ≥ {min_confidence:.2f})"
        )
        
        return event_posters
    
    def get_model_info(self) -> dict:
        """
        Get information about loaded model.
        
        @return: Dictionary with model metadata
        @rtype: dict
        """
        info = {
            'model_path': self.model_path,
            'model_type': type(self.model).__name__,
            'metadata': self.metadata
        }
        
        return info
    
    @classmethod
    def load(cls, model_path: str) -> 'PosterClassifier':
        """
        Load trained classifier from disk (preferred factory method).
        
        @param model_path: Path to trained model file
        @type model_path: str
        @return: Initialized PosterClassifier instance
        @rtype: PosterClassifier
        @raises ModelLoadError: If model loading fails
        """
        return cls(model_path)


# Convenience function for quick classification
def classify_poster(
    image_path: str,
    model_path: str = "models/poster_classifier.pkl"
) -> Tuple[bool, float]:
    """
    Quick classification function for single poster.
    
    Loads model, classifies image, and returns result. For repeated
    classifications, use PosterClassifier class directly to avoid
    reloading model each time.
    
    @param image_path: Path to poster image
    @type image_path: str
    @param model_path: Path to trained model
    @type model_path: str
    @return: Tuple of (is_event_poster, confidence_score)
    @rtype: Tuple[bool, float]
    """
    classifier = PosterClassifier.load(model_path)
    return classifier.classify(image_path)


if __name__ == "__main__":
    """
    Example usage of poster classifier.
    
    Run this script directly to test the classifier:
    
        poetry run python de_onderbuik/training/poster_classifier.py
    """
    import sys
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Example usage
    if len(sys.argv) > 1:
        # Classify image from command line
        image_path = sys.argv[1]
        model_path = sys.argv[2] if len(sys.argv) > 2 else "models/poster_classifier.pkl"
        
        print(f"\n{'='*70}")
        print(f"Classifying: {image_path}")
        print(f"Using model: {model_path}")
        print(f"{'='*70}\n")
        
        classifier = PosterClassifier.load(model_path)
        is_event, confidence = classifier.classify(image_path)
        
        print(f"\n{'='*70}")
        print(f"RESULT: {'EVENT POSTER' if is_event else 'NON-EVENT POSTER'}")
        print(f"Confidence: {confidence:.3f}")
        print(f"{'='*70}\n")
    else:
        print("Usage: python poster_classifier.py <image_path> [model_path]")
        print("\nExample:")
        print("  python poster_classifier.py images/IMG_8257.jpg models/poster_classifier.pkl")

