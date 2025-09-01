"""Poster upload business logic handler.

This module contains the business logic for processing poster uploads,
separated from the HTTP layer for better testability and reusability.

@module: poster_handler
@requires: de_onderbuik_v3.ai.graphs.ingestion
"""

import logging
import base64
from typing import Dict, Any, Callable
from de_onderbuik_v3.ai.graphs.ingestion import IngestionGraph

logger = logging.getLogger(__name__)


class PosterUploadHandler:
    """Handler for poster upload business logic.
    
    @type PosterUploadHandler: class
    """
    
    def __init__(self, ingestion_graph: IngestionGraph = None):
        """Initialize the handler.
        
        @param ingestion_graph: Optional ingestion graph instance
        @type ingestion_graph: IngestionGraph
        """
        self.ingestion_graph = ingestion_graph or IngestionGraph()
    
    async def process(self, data: Dict[str, Any], update_progress: Callable) -> Dict[str, Any]:
        """Process poster upload with proper separation of concerns.
        
        @param data: Upload data containing image content and metadata
        @type data: Dict[str, Any]
        @param update_progress: Progress callback function
        @type update_progress: Callable
        @return: Processing result with context and metadata
        @rtype: Dict[str, Any]
        """
        logger.info("🎯 Starting poster upload processing")
        logger.debug(f"Input data keys: {list(data.keys()) if data else 'None'}")
        
        try:
            await update_progress(10)
            
            # Get image data from the 'content' field
            image_data = data.get('content')
            if not image_data:
                logger.error("❌ No image data provided in job data")
                logger.debug(f"Available data fields: {list(data.keys()) if data else 'None'}")
                return {
                    "error": "No image data provided",
                    "context": None,
                    "metadata": {}
                }
            
            logger.info(f"📷 Processing image data (size: {len(str(image_data)) if image_data else 0} bytes)")
            await update_progress(30)
            
            # Decode base64 image if needed
            if isinstance(image_data, str):
                # Remove data URL prefix if present
                if image_data.startswith('data:'):
                    image_data = image_data.split(',')[1]
                image_bytes = base64.b64decode(image_data)
            else:
                image_bytes = image_data
            
            await update_progress(50)
            
            # Process through ingestion graph
            logger.info("🔄 Processing image through ingestion graph...")
            result = await self.ingestion_graph.process(
                image_bytes=image_bytes,
                source_type="poster",
                user_id=data.get('user_id')
            )
            
            logger.info(f"✅ Ingestion complete: success={result.success}")
            logger.debug(f"Extracted context: {result.narrative_context[:200] if result.narrative_context else 'None'}...")
            
            await update_progress(80)
            
            # Format response
            response = {
                "context": result.narrative_context,
                "metadata": result.extracted_metadata or {},
                "processing_time_ms": result.processing_time_ms,
                "context_id": result.context_document_id,
                "is_duplicate": result.is_duplicate,
                "similarity_score": result.similarity_score
            }
            
            logger.info(f"📦 Response prepared with context_id: {response.get('context_id')}")
            
            # Add enrichment job info if created
            if result.enrichment_job_id:
                response["enrichment_job_id"] = result.enrichment_job_id
            
            await update_progress(100)
            return response
            
        except Exception as e:
            logger.error(f"Error processing poster upload: {str(e)}")
            return {
                "error": str(e),
                "context": None,
                "metadata": {}
            }


# Factory function for dependency injection
def get_poster_upload_handler() -> PosterUploadHandler:
    """Factory function to create poster upload handler.
    
    @return: Poster upload handler instance
    @rtype: PosterUploadHandler
    """
    return PosterUploadHandler()


# Standalone function for backward compatibility with job system
async def process_poster_upload(data: Dict[str, Any], update_progress: Callable) -> Dict[str, Any]:
    """Standalone function for poster upload processing.
    
    This function provides backward compatibility with the existing job system
    while delegating to the proper service handler.
    
    @param data: Upload data
    @type data: Dict[str, Any]
    @param update_progress: Progress callback
    @type update_progress: Callable
    @return: Processing result
    @rtype: Dict[str, Any]
    """
    handler = get_poster_upload_handler()
    return await handler.process(data, update_progress)
