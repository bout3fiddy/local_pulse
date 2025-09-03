"""
Fast Path Classifier module for ultra-fast query routing.

This module provides pattern-based classification achieving <5ms decisions
without any LLM or external dependencies.
"""

from .fast_path import FastPathClassifier, QueryType, ClassificationResult

__all__ = ['FastPathClassifier', 'QueryType', 'ClassificationResult']
