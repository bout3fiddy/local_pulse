"""
Abstract base class for all search providers.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List
from datetime import datetime


class BaseSearchProvider(ABC):
    """
    Abstract base class for all search providers.
    
    All search providers must implement this interface to ensure
    consistent behavior and standardized output format.
    """

    @abstractmethod
    async def search(self, query: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute a search and return standardized results.
        
        Args:
            query: Search query string
            context: Additional context for the search
            
        Returns:
            Standardized dictionary containing:
            - search_results: List of search result entries with title, url, content, snippet
            - retrieved_at: ISO timestamp
            - provider: Name of the provider used
        """
        pass

    @abstractmethod
    def get_provider_name(self) -> str:
        """Return the name of this search provider."""
        pass

    def _add_timestamp(self, results: Dict[str, Any]) -> Dict[str, Any]:
        """Add timestamp to results."""
        results['retrieved_at'] = datetime.now().isoformat()
        results['provider'] = self.get_provider_name()
        return results