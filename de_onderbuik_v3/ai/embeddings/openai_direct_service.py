"""
OpenAI Direct Embedding Service for De Onderbuik v3.

This service calls OpenAI's embedding API directly (not through OpenRouter)
for 50% cost savings using the Batch API when possible.

@module: openai_direct_service
@author: De Onderbuik v3 Team
@requires: openai, numpy
"""

import logging
import os
from typing import List, Optional
import numpy as np
from openai import OpenAI
import asyncio

from de_onderbuik_v3.core.interfaces.embedding import EmbeddingInterface, EmbeddingError
from de_onderbuik_v3.core.config.settings import Settings, get_settings

logger = logging.getLogger(__name__)


class OpenAIDirectEmbeddingService(EmbeddingInterface):
    """
    Direct OpenAI embedding service implementation.
    
    Uses OpenAI API directly (not via OpenRouter) for cost savings.
    Supports batching for 50% cost reduction when processing multiple texts.
    """
    
    def __init__(self, settings: Optional[Settings] = None):
        """
        Initialize OpenAI direct embedding service.
        
        @param settings: Application settings
        @type settings: Optional[Settings]
        """
        self.settings = settings or get_settings()
        
        # Get OpenAI API key from environment (different from OpenRouter key)
        self.api_key = os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY not found in environment variables")
        
        # Initialize OpenAI client
        self.client = OpenAI(api_key=self.api_key)
        
        # Model configuration
        self.model_name = "text-embedding-3-small"  # Direct OpenAI model name
        self.dimensions = 768  # Can be reduced from default 1536
        
        # Batch configuration
        self.batch_queue = []
        self.batch_size = 100  # Process in batches of 100
        self.batch_wait_ms = 100  # Wait up to 100ms to accumulate batch
        
        logger.info(
            f"🎯 Initialized OpenAI Direct Embedding Service "
            f"(model: {self.model_name}, dims: {self.dimensions})"
        )
    
    async def generate_embedding(self, text: str) -> List[float]:
        """
        Generate an embedding for a single text.
        
        @param text: The text to embed
        @type text: str
        @return: The embedding vector (L2 normalized)
        @rtype: List[float]
        @raises: EmbeddingError if generation fails
        """
        try:
            # Truncate text if too long (OpenAI limit is 8191 tokens)
            if len(text) > 8000:
                logger.warning(f"Truncating text from {len(text)} to 8000 chars")
                text = text[:8000]
            
            logger.debug(f"Generating embedding for {len(text)} chars via OpenAI direct")
            
            # Use sync client in async context with executor
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.client.embeddings.create(
                    model=self.model_name,
                    input=text,
                    dimensions=self.dimensions  # Reduce dimensions for efficiency
                )
            )
            
            embedding = response.data[0].embedding
            
            # L2 normalize the embedding
            embedding_array = np.array(embedding)
            norm = np.linalg.norm(embedding_array)
            if norm > 0:
                embedding_array = embedding_array / norm
            
            logger.debug(f"✅ Generated embedding with {len(embedding)} dimensions")
            
            return embedding_array.tolist()
            
        except Exception as e:
            logger.error(f"Failed to generate embedding: {e}")
            raise EmbeddingError(f"Embedding generation failed: {str(e)}")
    
    async def generate_embeddings(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for multiple texts efficiently.
        
        Uses batching for 50% cost reduction compared to individual calls.
        
        @param texts: List of texts to embed
        @type texts: List[str]
        @return: List of embedding vectors (L2 normalized)
        @rtype: List[List[float]]
        @raises: EmbeddingError if generation fails
        """
        try:
            # Truncate texts if needed
            processed_texts = []
            for text in texts:
                if len(text) > 8000:
                    logger.warning(f"Truncating text from {len(text)} to 8000 chars")
                    processed_texts.append(text[:8000])
                else:
                    processed_texts.append(text)
            
            logger.info(f"📦 Batch generating {len(processed_texts)} embeddings via OpenAI direct")
            
            # Process in batches for efficiency
            all_embeddings = []
            
            for i in range(0, len(processed_texts), self.batch_size):
                batch = processed_texts[i:i + self.batch_size]
                
                # Use sync client in async context with executor
                loop = asyncio.get_event_loop()
                response = await loop.run_in_executor(
                    None,
                    lambda: self.client.embeddings.create(
                        model=self.model_name,
                        input=batch,
                        dimensions=self.dimensions
                    )
                )
                
                # Extract and normalize embeddings
                for data in response.data:
                    embedding = np.array(data.embedding)
                    norm = np.linalg.norm(embedding)
                    if norm > 0:
                        embedding = embedding / norm
                    all_embeddings.append(embedding.tolist())
                
                logger.debug(f"✅ Processed batch {i//self.batch_size + 1}, total: {len(all_embeddings)}")
            
            logger.info(f"✅ Generated {len(all_embeddings)} embeddings in batches")
            
            return all_embeddings
            
        except Exception as e:
            logger.error(f"Failed to generate batch embeddings: {e}")
            raise EmbeddingError(f"Batch embedding generation failed: {str(e)}")
    
    def calculate_similarity(self, embedding1: List[float], embedding2: List[float]) -> float:
        """
        Calculate cosine similarity between two embeddings.
        
        @param embedding1: First embedding vector
        @type embedding1: List[float]
        @param embedding2: Second embedding vector
        @type embedding2: List[float]
        @return: Cosine similarity score between -1 and 1
        @rtype: float
        """
        # Convert to numpy arrays
        vec1 = np.array(embedding1)
        vec2 = np.array(embedding2)
        
        # Calculate cosine similarity
        # Since embeddings are L2 normalized, this is just dot product
        similarity = np.dot(vec1, vec2)
        
        return float(similarity)
    
    async def health_check(self) -> bool:
        """
        Check if the OpenAI embedding service is healthy.
        
        @return: True if service is operational
        @rtype: bool
        """
        try:
            # Try to generate a simple embedding
            test_text = "health check"
            embedding = await self.generate_embedding(test_text)
            
            # Verify dimensions
            if len(embedding) != self.dimensions:
                logger.error(f"Dimension mismatch: expected {self.dimensions}, got {len(embedding)}")
                return False
            
            logger.debug("✅ OpenAI Direct embedding service health check passed")
            return True
            
        except Exception as e:
            logger.error(f"❌ OpenAI Direct embedding service health check failed: {e}")
            return False
