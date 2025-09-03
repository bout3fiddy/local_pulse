"""
Search module - Event search implementations.

Exports:
    - FirestoreSearchEngine: Structured search using Firestore
    - HybridSearchEngine: Combined structured + semantic search
"""

from .firestore_search import FirestoreSearchEngine
from .hybrid_engine import HybridSearchEngine

__all__ = [
    'FirestoreSearchEngine',
    'HybridSearchEngine'
]
