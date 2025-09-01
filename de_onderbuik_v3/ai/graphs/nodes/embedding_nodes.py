"""
Embedding nodes for the ingestion graph.

This module contains nodes responsible for generating vector embeddings
from narrative context for semantic search and deduplication.
"""

import logging
from datetime import datetime
from typing import List, Optional
import hashlib

from ....core.interfaces.embedding import EmbeddingInterface
from ..states.ingestion_state import IngestionState

logger = logging.getLogger(__name__)


class EmbeddingNodes:
    """
    Embedding nodes for vector generation.
    
    These nodes handle the generation of vector embeddings from
    narrative context, enabling semantic search and similarity
    comparisons.
    """
    
    def __init__(self, embedding_service: Optional[EmbeddingInterface] = None):
        """
        Initialize embedding nodes.
        
        @param embedding_service: Service for generating embeddings
        @type embedding_service: Optional[EmbeddingInterface]
        """
        self.embedding_service = embedding_service
        logger.info("Initialized EmbeddingNodes")
    
    async def embedding_node(self, state: IngestionState) -> IngestionState:
        """
        Generate embeddings from narrative context.
        
        This node creates vector embeddings from the extracted
        narrative context for use in semantic search and
        deduplication.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state with embeddings
        @rtype: IngestionState
        """
        logger.info("Starting embedding generation")
        state["updated_at"] = datetime.now()
        
        try:
            # Check if we have narrative context
            if not state.get("narrative_context"):
                logger.warning("No narrative context available for embedding")
                state["embeddings"] = None
                return state
            
            # Generate embeddings
            if self.embedding_service:
                logger.info(f"Generating embeddings for {len(state['narrative_context'])} chars")
                embeddings = await self.embedding_service.generate_embedding(
                    state["narrative_context"]
                )
                state["embeddings"] = embeddings
                logger.info(f"Generated {len(embeddings)} dimensional embedding")
            else:
                # Fallback: generate mock embeddings for testing
                logger.info("Using mock embeddings (no embedding service configured)")
                state["embeddings"] = self._generate_mock_embedding(state["narrative_context"])
            
        except Exception as e:
            error_msg = f"Embedding generation failed: {str(e)}"
            logger.error(error_msg)
            
            if not state.get("errors"):
                state["errors"] = []
            
            state["errors"].append({
                "node": "embedding",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })
            
            # Continue without embeddings
            state["embeddings"] = None
        
        return state
    
    def _generate_mock_embedding(self, text: str) -> List[float]:
        """
        Generate mock embeddings for testing.
        
        This creates deterministic mock embeddings based on text hash
        for testing purposes when no embedding service is available.
        
        @param text: Text to generate embeddings for
        @type text: str
        @return: Mock embedding vector (L2 normalized)
        @rtype: List[float]
        """
        import math
        
        # Create deterministic mock embedding based on text hash
        text_hash = hashlib.sha256(text.encode()).hexdigest()
        
        # Generate 768-dimensional mock embedding (required by system)
        embedding = []
        for i in range(768):
            # Use hash chars to generate values between -1 and 1
            char_idx = i % len(text_hash)
            value = (ord(text_hash[char_idx]) - 128) / 128.0
            embedding.append(value)
        
        # L2 normalize the embedding (make norm = 1.0)
        norm = math.sqrt(sum(x * x for x in embedding))
        if norm > 0:
            embedding = [x / norm for x in embedding]
        else:
            # Handle edge case of zero vector
            embedding = [1.0 / math.sqrt(768)] * 768
        
        return embedding
    
    async def batch_embedding_node(self, state: IngestionState) -> IngestionState:
        """
        Generate embeddings for batch processing.
        
        This node is optimized for batch embedding generation when
        processing multiple documents simultaneously.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state with embeddings
        @rtype: IngestionState
        """
        logger.info("Starting batch embedding generation")
        
        # For single document, delegate to regular embedding node
        return await self.embedding_node(state)
