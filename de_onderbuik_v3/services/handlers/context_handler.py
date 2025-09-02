"""Context enrichment business logic handler.

This module contains the business logic for processing context enrichment,
separated from the HTTP layer for better testability and reusability.

@module: context_handler
"""

import logging
import asyncio
from typing import Dict, Any, Callable

logger = logging.getLogger(__name__)


class ContextEnrichmentHandler:
    """Handler for context enrichment business logic.
    
    @type ContextEnrichmentHandler: class
    """
    
    def __init__(self):
        """Initialize the handler."""
        pass
    
    async def process(self, data: Dict[str, Any], update_progress: Callable) -> Dict[str, Any]:
        """Process context enrichment with proper separation of concerns.
        
        @param data: Context data containing context_id and enrichment parameters
        @type data: Dict[str, Any]
        @param update_progress: Progress callback function
        @type update_progress: Callable
        @return: Enriched context data
        @rtype: Dict[str, Any]
        """
        # Simulate enrichment process with progress updates
        for progress in [20, 40, 60, 80]:
            await update_progress(progress)
            await asyncio.sleep(0.5)
        
        # Mock enriched data - in real implementation, this would:
        # 1. Fetch context data from storage
        # 2. Call enrichment APIs (venue details, artist info, etc.)
        # 3. Store enriched data back to storage
        # 4. Return structured enrichment results
        result = {
            "context_id": data.get("context_id"),
            "enriched_data": {
                "venue_details": {
                    "capacity": 200,
                    "location": "City Center",
                    "rating": 4.5
                },
                "artist_info": {
                    "genre": "Jazz",
                    "popularity": "Underground"
                }
            }
        }
        
        await update_progress(100)
        return result


# Factory function for dependency injection
def get_context_enrichment_handler() -> ContextEnrichmentHandler:
    """Factory function to create context enrichment handler.
    
    @return: Context enrichment handler instance
    @rtype: ContextEnrichmentHandler
    """
    return ContextEnrichmentHandler()


# Standalone function for backward compatibility with job system
async def process_context_enrichment(data: Dict[str, Any], update_progress: Callable) -> Dict[str, Any]:
    """Standalone function for context enrichment processing.
    
    This function provides backward compatibility with the existing job system
    while delegating to the proper service handler.
    
    @param data: Context data
    @type data: Dict[str, Any]
    @param update_progress: Progress callback
    @type update_progress: Callable
    @return: Enriched context
    @rtype: Dict[str, Any]
    """
    handler = get_context_enrichment_handler()
    return await handler.process(data, update_progress)
