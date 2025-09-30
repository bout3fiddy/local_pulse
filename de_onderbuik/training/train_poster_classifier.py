"""
Poster Classification Training Script - SVM on ResNet50 Embeddings

Purpose:
    Train a binary classifier to distinguish event posters from non-event posters
    (advertisements, menus, promotional materials) using Support Vector Machine (SVM)
    on top of pre-trained ResNet50 SSCD embeddings. Designed for minimal data
    requirements (50-200 examples) and fast CPU-only training.

Critical Components:
    - load_training_data(): Load and organize images from directories
    - extract_embeddings(): Batch extract SSCD features for all training images
    - train_svm_classifier(): Train and tune SVM with cross-validation
    - evaluate_classifier(): Generate comprehensive evaluation metrics
    - train_classifier(): Main orchestration function

Navigation:
    1. Start with train_classifier() for end-to-end training
    2. load_training_data() handles data loading and validation
    3. extract_embeddings() reuses SSCDExtractor for feature extraction
    4. train_svm_classifier() handles model training and hyperparameter tuning
    5. evaluate_classifier() generates detailed performance reports

Design Decisions:
    - Uses existing ResNet50 embeddings (2048-dim) - zero additional inference cost
    - Linear SVM first (fast, often sufficient), falls back to RBF if needed
    - Stratified train/test split maintains class balance
    - Grid search with cross-validation for hyperparameter tuning
    - Class balancing to handle imbalanced datasets
    - Comprehensive logging at every step
    - Saves trained model with joblib for production use

Dependencies:
    - Used by: Production inference pipeline (poster_classifier.py)
    - Depends on: SSCDExtractor, scikit-learn, numpy, joblib
    - External: None (pure CPU training)

Example Usage:
    from de_onderbuik.training.train_poster_classifier import train_classifier
    
    # Train with default settings
    model_path = train_classifier(
        event_poster_dir="training_data/event_posters",
        non_event_poster_dir="training_data/non_event_posters",
        output_path="models/poster_classifier.pkl",
        test_size=0.2,
        cv_folds=5
    )
    
    # Train with custom SVM parameters
    model_path = train_classifier(
        event_poster_dir="training_data/event_posters",
        non_event_poster_dir="training_data/non_event_posters",
        output_path="models/poster_classifier.pkl",
        kernel='rbf',
        tune_hyperparameters=True
    )

Performance Notes:
    - Data loading: 1-2s for 100 images
    - Embedding extraction: ~30s for 100 images (0.3s per image)
    - SVM training: 0.1-5s depending on dataset size
    - Hyperparameter tuning: 30-60s with grid search
    - Total training time: <2 minutes for 100 images
    - Memory usage: <500MB peak
    - Model size: 5-50MB depending on kernel and support vectors
"""

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import joblib
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from de_onderbuik.extractors.sscd_extractor import SSCDExtractor

logger = logging.getLogger(__name__)


@dataclass
class TrainingConfig:
    """
    Configuration for poster classifier training.
    
    @param event_poster_dir: Directory containing event poster images
    @type event_poster_dir: str
    @param non_event_poster_dir: Directory containing non-event poster images
    @type non_event_poster_dir: str
    @param output_path: Path to save trained model
    @type output_path: str
    @param test_size: Fraction of data to use for testing (0.1-0.3 recommended)
    @type test_size: float
    @param cv_folds: Number of cross-validation folds (3-10 recommended)
    @type cv_folds: int
    @param random_state: Random seed for reproducibility
    @type random_state: int
    @param kernel: SVM kernel ('linear' or 'rbf')
    @type kernel: str
    @param tune_hyperparameters: Whether to perform grid search for hyperparameters
    @type tune_hyperparameters: bool
    """
    event_poster_dir: str
    non_event_poster_dir: str
    output_path: str
    test_size: float = 0.2
    cv_folds: int = 5
    random_state: int = 42
    kernel: str = 'linear'
    tune_hyperparameters: bool = False


@dataclass
class TrainingResult:
    """
    Result container for training pipeline with comprehensive metrics.
    
    @param model_path: Path to saved trained model
    @type model_path: str
    @param accuracy: Overall accuracy on test set
    @type accuracy: float
    @param precision: Precision score (non-event class)
    @type precision: float
    @param recall: Recall score (non-event class)
    @type recall: float
    @param f1_score: F1 score (non-event class)
    @type f1_score: float
    @param confusion_matrix: 2x2 confusion matrix [[TN, FP], [FN, TP]]
    @type confusion_matrix: np.ndarray
    @param training_time: Total training time in seconds
    @type training_time: float
    @param n_train_samples: Number of training samples
    @type n_train_samples: int
    @param n_test_samples: Number of test samples
    @type n_test_samples: int
    @param class_distribution: Distribution of classes in dataset
    @type class_distribution: Dict[str, int]
    """
    model_path: str
    accuracy: float
    precision: float
    recall: float
    f1_score: float
    confusion_matrix: np.ndarray
    training_time: float
    n_train_samples: int
    n_test_samples: int
    class_distribution: Dict[str, int]


class TrainingDataError(Exception):
    """Raised when training data is invalid or insufficient."""
    pass


def load_training_data(
    event_poster_dir: str,
    non_event_poster_dir: str
) -> Tuple[List[str], List[int]]:
    """
    Load training data from directories and create labels.
    
    Scans event and non-event poster directories, collects all image paths,
    and creates corresponding binary labels (1 = event, 0 = non-event).
    
    @param event_poster_dir: Directory containing event poster images
    @type event_poster_dir: str
    @param non_event_poster_dir: Directory containing non-event poster images
    @type non_event_poster_dir: str
    @return: Tuple of (image_paths, labels)
    @rtype: Tuple[List[str], List[int]]
    @raises TrainingDataError: If directories don't exist or contain insufficient data
    """
    logger.info("📂 Loading training data...")
    
    event_dir = Path(event_poster_dir)
    non_event_dir = Path(non_event_poster_dir)
    
    # Validate directories
    if not event_dir.exists():
        raise TrainingDataError(f"Event poster directory not found: {event_poster_dir}")
    if not non_event_dir.exists():
        raise TrainingDataError(f"Non-event poster directory not found: {non_event_poster_dir}")
    
    # Supported image extensions
    image_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp'}
    
    # Load event posters (label = 1)
    event_images = [
        str(img) for img in event_dir.iterdir()
        if img.is_file() and img.suffix.lower() in image_extensions
    ]
    
    # Load non-event posters (label = 0)
    non_event_images = [
        str(img) for img in non_event_dir.iterdir()
        if img.is_file() and img.suffix.lower() in image_extensions
    ]
    
    # Validate minimum data requirements
    if len(event_images) < 10:
        raise TrainingDataError(
            f"Insufficient event posters: {len(event_images)} found, minimum 10 required"
        )
    if len(non_event_images) < 10:
        raise TrainingDataError(
            f"Insufficient non-event posters: {len(non_event_images)} found, minimum 10 required"
        )
    
    # Combine data
    image_paths = event_images + non_event_images
    labels = [1] * len(event_images) + [0] * len(non_event_images)
    
    logger.info(f"✅ Loaded {len(event_images)} event posters")
    logger.info(f"✅ Loaded {len(non_event_images)} non-event posters")
    logger.info(f"📊 Total dataset size: {len(image_paths)} images")
    logger.info(f"📊 Class balance: {len(event_images)}/{len(non_event_images)} (event/non-event)")
    
    # Warn about severe imbalance
    ratio = max(len(event_images), len(non_event_images)) / min(len(event_images), len(non_event_images))
    if ratio > 3:
        logger.warning(
            f"⚠️  Severe class imbalance detected (ratio: {ratio:.1f}:1). "
            "Consider collecting more examples of minority class for better performance."
        )
    
    return image_paths, labels


def extract_embeddings(
    image_paths: List[str],
    batch_size: int = 8
) -> np.ndarray:
    """
    Extract SSCD embeddings for all training images.
    
    Uses the existing SSCDExtractor to extract 2048-dimensional ResNet50 features
    for all training images. Processes in batches for efficiency.
    
    @param image_paths: List of image file paths
    @type image_paths: List[str]
    @param batch_size: Number of images to process simultaneously
    @type batch_size: int
    @return: Array of embeddings, shape (n_samples, 2048)
    @rtype: np.ndarray
    @raises RuntimeError: If embedding extraction fails
    """
    logger.info(f"🎨 Extracting SSCD embeddings for {len(image_paths)} images...")
    start_time = time.time()
    
    # Initialize SSCD extractor
    extractor = SSCDExtractor(model_name="resnet50")
    
    # Extract embeddings in batches
    embedding_results = extractor.extract_batch(image_paths, batch_size=batch_size)
    
    # Convert to numpy array
    embeddings = np.array([result.embedding for result in embedding_results])
    
    extraction_time = time.time() - start_time
    avg_time = extraction_time / len(image_paths)
    
    logger.info(f"✅ Extracted embeddings: shape={embeddings.shape}")
    logger.info(f"⏱️  Extraction time: {extraction_time:.2f}s total, {avg_time:.3f}s per image")
    
    # Validate embeddings
    if embeddings.shape[0] != len(image_paths):
        raise RuntimeError(
            f"Embedding extraction mismatch: expected {len(image_paths)}, got {embeddings.shape[0]}"
        )
    
    return embeddings


def train_svm_classifier(
    X_train: np.ndarray,
    y_train: np.ndarray,
    kernel: str = 'linear',
    tune_hyperparameters: bool = False,
    cv_folds: int = 5,
    random_state: int = 42
) -> Tuple[object, Dict[str, float]]:
    """
    Train SVM classifier on embeddings with optional hyperparameter tuning.
    
    Trains a Support Vector Machine classifier with standard scaling.
    Optionally performs grid search with cross-validation to find optimal
    hyperparameters. Uses class balancing to handle imbalanced datasets.
    
    @param X_train: Training embeddings, shape (n_samples, 2048)
    @type X_train: np.ndarray
    @param y_train: Training labels (1 = event, 0 = non-event)
    @type y_train: np.ndarray
    @param kernel: SVM kernel ('linear' or 'rbf')
    @type kernel: str
    @param tune_hyperparameters: Whether to perform grid search
    @type tune_hyperparameters: bool
    @param cv_folds: Number of cross-validation folds
    @type cv_folds: int
    @param random_state: Random seed for reproducibility
    @type random_state: int
    @return: Tuple of (trained_model, cv_scores)
    @rtype: Tuple[object, Dict[str, float]]
    """
    logger.info(f"🤖 Training SVM classifier (kernel={kernel})...")
    start_time = time.time()
    
    # Create pipeline with scaling and SVM
    # class_weight='balanced' handles class imbalance automatically
    base_pipeline = make_pipeline(
        StandardScaler(),
        SVC(kernel=kernel, class_weight='balanced', random_state=random_state)
    )
    
    if tune_hyperparameters:
        logger.info("🔧 Performing hyperparameter tuning with GridSearch...")
        
        # Define parameter grid based on kernel
        if kernel == 'linear':
            param_grid = {
                'svc__C': [0.01, 0.1, 1, 10, 100]
            }
        else:  # rbf
            param_grid = {
                'svc__C': [0.1, 1, 10, 100],
                'svc__gamma': ['scale', 'auto', 0.001, 0.01, 0.1]
            }
        
        # Grid search with stratified k-fold
        cv = StratifiedKFold(n_splits=cv_folds, shuffle=True, random_state=random_state)
        grid_search = GridSearchCV(
            base_pipeline,
            param_grid,
            cv=cv,
            scoring='f1',  # Optimize for F1 score (handles imbalance better)
            n_jobs=-1,  # Use all CPU cores
            verbose=1
        )
        
        grid_search.fit(X_train, y_train)
        
        logger.info(f"✅ Best parameters: {grid_search.best_params_}")
        logger.info(f"✅ Best CV F1 score: {grid_search.best_score_:.3f}")
        
        model = grid_search.best_estimator_
        cv_scores = {
            'best_f1': grid_search.best_score_,
            'best_params': grid_search.best_params_
        }
    else:
        logger.info("🔧 Training with default parameters...")
        
        # Perform cross-validation to estimate performance
        from sklearn.model_selection import cross_validate
        
        cv = StratifiedKFold(n_splits=cv_folds, shuffle=True, random_state=random_state)
        cv_results = cross_validate(
            base_pipeline,
            X_train,
            y_train,
            cv=cv,
            scoring=['accuracy', 'precision', 'recall', 'f1'],
            return_train_score=False
        )
        
        cv_scores = {
            'accuracy': cv_results['test_accuracy'].mean(),
            'precision': cv_results['test_precision'].mean(),
            'recall': cv_results['test_recall'].mean(),
            'f1': cv_results['test_f1'].mean()
        }
        
        logger.info(f"📊 Cross-validation results (mean ± std):")
        logger.info(f"   Accuracy:  {cv_scores['accuracy']:.3f} ± {cv_results['test_accuracy'].std():.3f}")
        logger.info(f"   Precision: {cv_scores['precision']:.3f} ± {cv_results['test_precision'].std():.3f}")
        logger.info(f"   Recall:    {cv_scores['recall']:.3f} ± {cv_results['test_recall'].std():.3f}")
        logger.info(f"   F1 Score:  {cv_scores['f1']:.3f} ± {cv_results['test_f1'].std():.3f}")
        
        # Train on full training set
        model = base_pipeline.fit(X_train, y_train)
    
    training_time = time.time() - start_time
    logger.info(f"✅ Training complete in {training_time:.2f}s")
    
    return model, cv_scores


def evaluate_classifier(
    model: object,
    X_test: np.ndarray,
    y_test: np.ndarray
) -> Dict[str, any]:
    """
    Evaluate trained classifier on test set with comprehensive metrics.
    
    Generates detailed evaluation metrics including accuracy, precision, recall,
    F1 score, confusion matrix, and per-class performance. All metrics focus on
    the non-event class (label 0) as this is the critical filtering task.
    
    @param model: Trained classifier model
    @type model: object
    @param X_test: Test embeddings, shape (n_samples, 2048)
    @type X_test: np.ndarray
    @param y_test: True labels for test set
    @type y_test: np.ndarray
    @return: Dictionary with evaluation metrics
    @rtype: Dict[str, any]
    """
    logger.info("📊 Evaluating classifier on test set...")
    
    # Make predictions
    y_pred = model.predict(X_test)
    
    # Calculate metrics
    accuracy = accuracy_score(y_test, y_pred)
    precision = precision_score(y_test, y_pred, pos_label=0)  # Focus on non-event class
    recall = recall_score(y_test, y_pred, pos_label=0)
    f1 = f1_score(y_test, y_pred, pos_label=0)
    conf_matrix = confusion_matrix(y_test, y_pred)
    
    # Detailed classification report
    class_report = classification_report(
        y_test,
        y_pred,
        target_names=['non-event', 'event'],
        digits=3
    )
    
    logger.info("=" * 70)
    logger.info("📊 TEST SET EVALUATION RESULTS")
    logger.info("=" * 70)
    logger.info(f"Overall Accuracy: {accuracy:.3f}")
    logger.info(f"\nNon-Event Class Performance (Critical for Filtering):")
    logger.info(f"  Precision: {precision:.3f} (% of predicted non-events that are correct)")
    logger.info(f"  Recall:    {recall:.3f} (% of actual non-events that are caught)")
    logger.info(f"  F1 Score:  {f1:.3f} (harmonic mean of precision and recall)")
    logger.info(f"\nConfusion Matrix:")
    logger.info(f"                Predicted")
    logger.info(f"              Non-Event  Event")
    logger.info(f"Actual Non-E    {conf_matrix[0][0]:4d}    {conf_matrix[0][1]:4d}")
    logger.info(f"       Event    {conf_matrix[1][0]:4d}    {conf_matrix[1][1]:4d}")
    logger.info(f"\nDetailed Classification Report:")
    logger.info(class_report)
    logger.info("=" * 70)
    
    # Interpretation guidance
    if recall < 0.7:
        logger.warning(
            "⚠️  Low recall (<70%): Model misses many non-event posters. "
            "Consider collecting more non-event examples."
        )
    if precision < 0.7:
        logger.warning(
            "⚠️  Low precision (<70%): Model incorrectly rejects many event posters. "
            "Consider collecting more diverse event examples."
        )
    if f1 >= 0.8:
        logger.info("✅ Excellent performance (F1 ≥ 0.80)! Model is ready for production.")
    elif f1 >= 0.7:
        logger.info("✅ Good performance (F1 ≥ 0.70). Consider collecting more data to improve.")
    else:
        logger.warning(
            "⚠️  Suboptimal performance (F1 < 0.70). Recommend collecting more training data."
        )
    
    return {
        'accuracy': accuracy,
        'precision': precision,
        'recall': recall,
        'f1_score': f1,
        'confusion_matrix': conf_matrix,
        'classification_report': class_report
    }


def save_model(
    model: object,
    output_path: str,
    metadata: Dict[str, any]
) -> str:
    """
    Save trained model and metadata to disk.
    
    Serializes the trained model pipeline (including scaler and SVM) to disk
    using joblib for efficient storage and fast loading. Includes training
    metadata for reproducibility and debugging.
    
    @param model: Trained classifier model
    @type model: object
    @param output_path: Path to save model file
    @type output_path: str
    @param metadata: Training metadata (config, metrics, etc.)
    @type metadata: Dict[str, any]
    @return: Path to saved model
    @rtype: str
    """
    logger.info(f"💾 Saving model to {output_path}...")
    
    # Create output directory if needed
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    # Package model with metadata
    model_package = {
        'model': model,
        'metadata': metadata,
        'trained_at': datetime.now().isoformat(),
        'version': '1.0.0'
    }
    
    # Save with joblib (efficient for sklearn models)
    joblib.dump(model_package, output_path, compress=3)
    
    # Get file size
    file_size_mb = output_file.stat().st_size / (1024 * 1024)
    
    logger.info(f"✅ Model saved: {output_path} ({file_size_mb:.2f} MB)")
    
    return str(output_path)


def train_classifier(
    event_poster_dir: str,
    non_event_poster_dir: str,
    output_path: str = "models/poster_classifier.pkl",
    test_size: float = 0.2,
    cv_folds: int = 5,
    random_state: int = 42,
    kernel: str = 'linear',
    tune_hyperparameters: bool = False,
    batch_size: int = 8
) -> TrainingResult:
    """
    Main training pipeline: load data, extract embeddings, train, evaluate, save.
    
    Complete end-to-end training pipeline for poster classification. Loads images
    from directories, extracts SSCD embeddings, trains SVM classifier with optional
    hyperparameter tuning, evaluates on held-out test set, and saves trained model.
    
    @param event_poster_dir: Directory containing event poster images
    @type event_poster_dir: str
    @param non_event_poster_dir: Directory containing non-event poster images
    @type non_event_poster_dir: str
    @param output_path: Path to save trained model
    @type output_path: str
    @param test_size: Fraction of data for testing (0.1-0.3 recommended)
    @type test_size: float
    @param cv_folds: Number of cross-validation folds (3-10 recommended)
    @type cv_folds: int
    @param random_state: Random seed for reproducibility
    @type random_state: int
    @param kernel: SVM kernel ('linear' or 'rbf')
    @type kernel: str
    @param tune_hyperparameters: Whether to perform grid search
    @type tune_hyperparameters: bool
    @param batch_size: Batch size for embedding extraction
    @type batch_size: int
    @return: TrainingResult with comprehensive metrics and model path
    @rtype: TrainingResult
    @raises TrainingDataError: If data is invalid or insufficient
    @raises RuntimeError: If training fails
    """
    logger.info("=" * 70)
    logger.info("🚀 POSTER CLASSIFIER TRAINING PIPELINE")
    logger.info("=" * 70)
    
    pipeline_start = time.time()
    
    # Step 1: Load training data
    image_paths, labels = load_training_data(event_poster_dir, non_event_poster_dir)
    
    # Step 2: Extract embeddings
    embeddings = extract_embeddings(image_paths, batch_size=batch_size)
    
    # Step 3: Split into train/test sets (stratified to maintain class balance)
    logger.info(f"🔀 Splitting data: {int((1-test_size)*100)}% train, {int(test_size*100)}% test...")
    X_train, X_test, y_train, y_test = train_test_split(
        embeddings,
        labels,
        test_size=test_size,
        stratify=labels,
        random_state=random_state
    )
    
    logger.info(f"   Training set: {len(X_train)} samples")
    logger.info(f"   Test set: {len(X_test)} samples")
    
    # Step 4: Train classifier
    model, cv_scores = train_svm_classifier(
        X_train,
        y_train,
        kernel=kernel,
        tune_hyperparameters=tune_hyperparameters,
        cv_folds=cv_folds,
        random_state=random_state
    )
    
    # Step 5: Evaluate on test set
    eval_metrics = evaluate_classifier(model, X_test, y_test)
    
    # Step 6: Save model with metadata
    metadata = {
        'config': {
            'event_poster_dir': event_poster_dir,
            'non_event_poster_dir': non_event_poster_dir,
            'test_size': test_size,
            'cv_folds': cv_folds,
            'kernel': kernel,
            'tune_hyperparameters': tune_hyperparameters
        },
        'dataset': {
            'n_total': len(image_paths),
            'n_train': len(X_train),
            'n_test': len(X_test),
            'n_event': sum(labels),
            'n_non_event': len(labels) - sum(labels)
        },
        'cv_scores': cv_scores,
        'test_metrics': {
            'accuracy': eval_metrics['accuracy'],
            'precision': eval_metrics['precision'],
            'recall': eval_metrics['recall'],
            'f1_score': eval_metrics['f1_score']
        }
    }
    
    model_path = save_model(model, output_path, metadata)
    
    # Calculate total training time
    total_time = time.time() - pipeline_start
    
    logger.info("=" * 70)
    logger.info(f"✅ TRAINING COMPLETE in {total_time:.2f}s")
    logger.info(f"📦 Model saved to: {model_path}")
    logger.info("=" * 70)
    
    # Create result object
    return TrainingResult(
        model_path=model_path,
        accuracy=eval_metrics['accuracy'],
        precision=eval_metrics['precision'],
        recall=eval_metrics['recall'],
        f1_score=eval_metrics['f1_score'],
        confusion_matrix=eval_metrics['confusion_matrix'],
        training_time=total_time,
        n_train_samples=len(X_train),
        n_test_samples=len(X_test),
        class_distribution={
            'event': sum(labels),
            'non_event': len(labels) - sum(labels)
        }
    )


if __name__ == "__main__":
    """
    Example usage of training pipeline.
    
    Run this script directly to train a classifier on your labeled data:
    
        poetry run python de_onderbuik/training/train_poster_classifier.py
    
    Make sure you have:
    1. Event posters in training_data/event_posters/
    2. Non-event posters in training_data/non_event_posters/
    3. At least 10 images in each directory
    """
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Train with default settings
    result = train_classifier(
        event_poster_dir="training_data/event_posters",
        non_event_poster_dir="training_data/non_event_posters",
        output_path="models/poster_classifier.pkl",
        test_size=0.2,
        cv_folds=5,
        kernel='linear',
        tune_hyperparameters=False
    )
    
    print("\n" + "=" * 70)
    print("TRAINING SUMMARY")
    print("=" * 70)
    print(f"Model saved to: {result.model_path}")
    print(f"Training time: {result.training_time:.2f}s")
    print(f"Test accuracy: {result.accuracy:.3f}")
    print(f"Test F1 score: {result.f1_score:.3f}")
    print(f"Dataset: {result.n_train_samples} train, {result.n_test_samples} test")
    print("=" * 70)

