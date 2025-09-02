"""
Deduplication nodes for the ingestion graph.

This module contains nodes responsible for detecting duplicate content
using perceptual hashes and semantic similarity.
"""

import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
import numpy as np

from ...deduplication.hash_generator import ImageHashGenerator as HashGenerator
from ....core.interfaces.storage import StorageInterface
from ..states.ingestion_state import IngestionState

logger = logging.getLogger(__name__)


class DeduplicationNodes:
    """
    Deduplication nodes for duplicate detection.
    
    These nodes handle duplicate detection using multiple strategies
    including perceptual hashing and semantic similarity.
    """
    
    def __init__(
        self,
        hash_generator: HashGenerator,
        storage: Optional[StorageInterface] = None,
        similarity_threshold: float = 0.95
    ):
        """
        Initialize deduplication nodes.
        
        @param hash_generator: Hash generator for similarity comparison
        @type hash_generator: HashGenerator
        @param storage: Storage interface for checking existing content
        @type storage: Optional[StorageInterface]
        @param similarity_threshold: Threshold for duplicate detection (0-1)
        @type similarity_threshold: float
        """
        self.hash_generator = hash_generator
        self.storage = storage
        self.similarity_threshold = similarity_threshold
        logger.info(f"Initialized DeduplicationNodes with threshold={similarity_threshold}")
    
    async def dedup_node(self, state: IngestionState) -> IngestionState:
        """
        Check for duplicate content using multiple strategies.
        
        This node performs multi-level deduplication:
        1. Exact hash matching
        2. Perceptual hash similarity
        3. Semantic embedding similarity
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state with deduplication results
        @rtype: IngestionState
        """
        logger.info("Starting deduplication check")
        state["updated_at"] = datetime.now()
        
        try:
            # Initialize deduplication results
            state["is_duplicate"] = False
            state["existing_context_id"] = None
            state["similarity_score"] = None
            
            if not state.get("image_hash"):
                logger.warning("No image hash available, skipping deduplication")
                return state
            
            # Check for exact hash match
            if self.storage:
                logger.info(f"Checking for duplicates with hash: {state['image_hash']}")
                
                # Query storage for existing hashes
                existing = await self._find_existing_by_hash(state["image_hash"])
                
                if existing:
                    logger.info(f"Found exact hash match: {existing['id']}")
                    state["is_duplicate"] = True
                    state["existing_context_id"] = existing["id"]
                    state["similarity_score"] = 1.0
                    return state
            
            # Check perceptual similarity if we have embeddings
            if state.get("embeddings") and self.storage:
                logger.info("Checking semantic similarity")
                similar = await self._find_similar_by_embedding(
                    state["embeddings"],
                    threshold=self.similarity_threshold
                )
                
                if similar:
                    logger.info(f"Found similar content: {similar['id']} (score={similar['score']})")
                    state["is_duplicate"] = True
                    state["existing_context_id"] = similar["id"]
                    state["similarity_score"] = similar["score"]
                    return state
            
            logger.info("No duplicates found")
            
        except Exception as e:
            error_msg = f"Deduplication check failed: {str(e)}"
            logger.error(error_msg)
            
            if not state.get("errors"):
                state["errors"] = []
            
            state["errors"].append({
                "node": "deduplication",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })
            
            # Continue without deduplication on error
            state["is_duplicate"] = False
        
        return state
    
    async def _find_existing_by_hash(self, image_hash: str) -> Optional[Dict[str, Any]]:
        """
        Find existing content by perceptual hash.
        
        @param image_hash: Perceptual hash to search for
        @type image_hash: str
        @return: Existing document if found
        @rtype: Optional[Dict[str, Any]]
        """
        if not self.storage:
            return None
        
        try:
            # Query storage for exact hash match
            # This would typically query Firestore or another backend
            # For now, return None as placeholder
            logger.debug(f"Querying for hash: {image_hash}")
            return None
        except Exception as e:
            logger.error(f"Hash lookup failed: {e}")
            return None
    
    async def _find_similar_by_embedding(
        self,
        embeddings: List[float],
        threshold: float
    ) -> Optional[Dict[str, Any]]:
        """
        Find similar content by embedding similarity.
        
        @param embeddings: Embedding vector to compare
        @type embeddings: List[float]
        @param threshold: Similarity threshold
        @type threshold: float
        @return: Most similar document if above threshold
        @rtype: Optional[Dict[str, Any]]
        """
        if not self.storage:
            return None
        
        try:
            # Query vector storage for similar embeddings
            # This would typically query Pinecone or another vector DB
            # For now, return None as placeholder
            logger.debug(f"Searching for similar embeddings (threshold={threshold})")
            return None
        except Exception as e:
            logger.error(f"Embedding similarity search failed: {e}")
            return None
    
    def _calculate_cosine_similarity(
        self,
        vec1: List[float],
        vec2: List[float]
    ) -> float:
        """
        Calculate cosine similarity between two vectors.
        
        @param vec1: First vector
        @type vec1: List[float]
        @param vec2: Second vector
        @type vec2: List[float]
        @return: Cosine similarity score (0-1)
        @rtype: float
        """
        vec1_np = np.array(vec1)
        vec2_np = np.array(vec2)
        
        dot_product = np.dot(vec1_np, vec2_np)
        norm1 = np.linalg.norm(vec1_np)
        norm2 = np.linalg.norm(vec2_np)
        
        if norm1 == 0 or norm2 == 0:
            return 0.0
        
        return float(dot_product / (norm1 * norm2))
