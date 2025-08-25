"""
DEPRECATED: This module has been restructured for better architecture.

New locations:
- TavilyClient -> de_onderbuik.clients.api.tavily_api
- EnhancedTavilyClient -> de_onderbuik.search.services.enhanced_search_service.EnhancedSearchService  
- IntelligentQueryBuilder -> de_onderbuik.search.services.intelligent_query_builder
- Domain types -> de_onderbuik.search.core.domain_types
- Builders -> de_onderbuik.search.core.builders

This file provides backwards compatibility imports.
"""

# Backwards compatibility imports
from de_onderbuik.clients.api.tavily_api import TavilyClient, TavilySearchResult
from de_onderbuik.search.services.enhanced_search_service import EnhancedSearchService as EnhancedTavilyClient
from de_onderbuik.search.services.intelligent_query_builder import IntelligentQueryBuilder

__all__ = [
    'TavilyClient', 
    'TavilySearchResult',
    'EnhancedTavilyClient',
    'IntelligentQueryBuilder'
]
