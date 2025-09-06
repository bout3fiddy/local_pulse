"""
Search module - Event search implementations.

Exports:
    - FirestoreSearchEngine: Structured search using Firestore
    - HybridSearchEngine: Combined structured + semantic search
    - UnifiedSearchEngine: ChromaDB native hybrid search
    - QueryBuilder: Intelligent query construction
    - ResultRanker: Multi-factor result ranking
"""

from .firestore_search import FirestoreSearchEngine
from .hybrid_engine import HybridSearchEngine
from .unified_search import UnifiedSearchEngine
from .models import SearchRequest, SearchResponse, SearchResult, SearchFilters, SearchIntent
from .query_builder import QueryBuilder
from .result_ranker import ResultRanker
from .search_analytics import SearchAnalytics

__all__ = [
    'FirestoreSearchEngine',
    'HybridSearchEngine',
    'UnifiedSearchEngine',
    'SearchRequest',
    'SearchResponse', 
    'SearchResult',
    'SearchFilters',
    'SearchIntent',
    'QueryBuilder',
    'ResultRanker',
    'SearchAnalytics'
]
