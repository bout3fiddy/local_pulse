"""
Poster Classification Training Module

Purpose:
    Training infrastructure for binary classification of event vs non-event posters
    using SVM on top of pre-trained ResNet50 (SSCD) embeddings. Provides complete
    pipeline from data loading to model evaluation and serialization.

Critical Components:
    - train_poster_classifier.py: Main training script with data loading and evaluation
    - poster_classifier.py: Production-ready inference wrapper for trained models

Design Philosophy:
    - Reuses existing SSCD embeddings (no additional inference cost)
    - Lightweight SVM training (<1 minute on CPU)
    - Comprehensive evaluation metrics (precision, recall, F1, confusion matrix)
    - Handles class imbalance with balanced weighting
    - Extensive logging for debugging and monitoring

Dependencies:
    - SSCDExtractor from de_onderbuik.extractors.sscd_extractor
    - scikit-learn for SVM training and evaluation
    - numpy for array operations
    - joblib for model serialization

Usage:
    from de_onderbuik.training.train_poster_classifier import train_classifier
    
    model_path = train_classifier(
        event_poster_dir="training_data/event_posters",
        non_event_poster_dir="training_data/non_event_posters",
        output_path="models/poster_classifier.pkl"
    )
"""

__version__ = "1.0.0"

