"""
Graph factory for dependency injection.

This module provides factory functions for creating and managing
the ingestion graph and related dependencies.
"""

import logging
from functools import lru_cache
from typing import Optional

from ....ai.graphs import IngestionGraph
from ....ai.extractors.hybrid_extractor import HybridExtractor
from ....core.config.settings import Settings
from ....core.interfaces.storage import StorageInterface
from ....core.interfaces.embedding import EmbeddingInterface
from ....workers import QueueManager

logger = logging.getLogger(__name__)

# Singleton instances
_ingestion_graph: Optional[IngestionGraph] = None
_settings: Optional[Settings] = None


@lru_cache()
def get_settings() -> Settings:
    """
    Get application settings (singleton).
    
    @return: Application settings
    @rtype: Settings
    """
    global _settings
    if _settings is None:
        _settings = Settings()
        logger.info("Initialized application settings")
    return _settings


def get_ingestion_graph() -> IngestionGraph:
    """
    Get or create the ingestion graph instance.
    
    This function returns a singleton instance of the ingestion graph,
    creating it on first call and reusing it for subsequent calls.
    
    @return: Ingestion graph instance
    @rtype: IngestionGraph
    """
    global _ingestion_graph
    
    if _ingestion_graph is None:
        logger.info("Creating ingestion graph instance")
        
        settings = get_settings()
        
        # Create components
        extractor = HybridExtractor(settings)
        queue_manager = QueueManager()
        
        # Initialize embedding service with OpenRouter (OpenAI text-embedding-3-small)
        from de_onderbuik_v3.ai.embeddings import OpenRouterEmbeddingService
        embedding_service = OpenRouterEmbeddingService(settings)
        logger.info("📊 Initialized OpenRouter embedding service (OpenAI text-embedding-3-small, 768 dims)")
        
        # Note: Storage would be initialized here for production
        # For now, using None to allow testing without full Pinecone infrastructure
        storage = None  # Would be: PineconeAdapter(settings)
        
        # Create graph
        _ingestion_graph = IngestionGraph(
            settings=settings,
            extractor=extractor,
            storage=storage,
            embedding_service=embedding_service,
            queue_manager=queue_manager
        )
        
        logger.info("Ingestion graph created successfully")
    
    return _ingestion_graph


def reset_graph() -> None:
    """
    Reset the ingestion graph instance.
    
    This function is primarily used for testing to ensure
    a fresh graph instance.
    """
    global _ingestion_graph
    _ingestion_graph = None
    logger.info("Ingestion graph reset")


async def startup_event() -> None:
    """
    Application startup event handler.
    
    Initializes the ingestion graph and starts background workers.
    """
    logger.info("Starting up application")
    
    # Initialize graph
    graph = get_ingestion_graph()
    
    # Start background workers (disabled for now)
    # await graph.queue_manager.start_workers(num_workers=3)
    
    logger.info("Application startup complete")


async def shutdown_event() -> None:
    """
    Application shutdown event handler.
    
    Stops background workers and cleans up resources.
    """
    logger.info("Shutting down application")
    
    if _ingestion_graph:
        # Stop background workers
        await _ingestion_graph.queue_manager.stop_workers()
    
    # Reset singleton
    reset_graph()
    
    logger.info("Application shutdown complete")
