"""
OpenRouter embedding service implementation for De Onderbuik v3.

This module provides real embedding generation using OpenRouter's API,
supporting OpenAI's text-embedding models with proper L2 normalization.

@module: openrouter_service
@author: De Onderbuik v3 Team
@requires: aiohttp, numpy
"""

import logging
import math
import asyncio
from typing import List, Optional
import aiohttp
import json

from de_onderbuik_v3.core.interfaces.embedding import EmbeddingInterface, EmbeddingError
from de_onderbuik_v3.core.config.settings import Settings, get_settings
from de_onderbuik_v3.ai.config.models import get_model_config_for_task

logger = logging.getLogger(__name__)


class OpenRouterEmbeddingService(EmbeddingInterface):
    """
    OpenRouter-based embedding service implementation.
    
    Uses OpenRouter API to generate high-quality embeddings with
    OpenAI's text-embedding-3-small model (768 dimensions).
    """
    
    def __init__(self, settings: Optional[Settings] = None):
        """
        Initialize OpenRouter embedding service.
        
        @param settings: Application settings
        @type settings: Optional[Settings]
        """
        self.settings = settings or get_settings()
        self.api_key = self.settings.openrouter_api_key.get_secret_value()
        
        # Get embedding model configuration
        self.model_config = get_model_config_for_task("embeddings")
        self.model_name = self.model_config["model"]
        
        # OpenRouter API endpoint
        self.base_url = "https://openrouter.ai/api/v1"
        self.embeddings_url = f"{self.base_url}/embeddings"
        
        # Model dimensions (text-embedding-3-small uses 768)
        self.dimensions = 768
        
        logger.info(
            f"📊 Initialized OpenRouter embedding service with model: {self.model_name}"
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
            
            async with aiohttp.ClientSession() as session:
                headers = {
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://github.com/de-onderbuik/v3",
                    "X-Title": "De Onderbuik v3"
                }
                
                payload = {
                    "model": self.model_name,
                    "input": text
                }
                
                logger.debug(f"Requesting embedding for {len(text)} chars")
                
                async with session.post(
                    self.embeddings_url,
                    json=payload,
                    headers=headers
                ) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        raise EmbeddingError(
                            f"OpenRouter API error (status {response.status}): {error_text}"
                        )
                    
                    data = await response.json()
                    
                    # Extract embedding from response
                    if "data" not in data or len(data["data"]) == 0:
                        raise EmbeddingError(f"Invalid response format: {data}")
                    
                    embedding = data["data"][0]["embedding"]
                    
                    # Ensure L2 normalization
                    embedding = self._normalize_embedding(embedding)
                    
                    # Log cost if available
                    if "usage" in data:
                        tokens = data["usage"].get("total_tokens", 0)
                        # Calculate cost (text-embedding-3-small: $0.02 per 1M tokens)
                        cost = (tokens / 1_000_000) * 0.02
                        logger.info(
                            f"💰 Generated embedding: {tokens} tokens, cost: ${cost:.6f}"
                        )
                    
                    logger.debug(f"Generated {len(embedding)}-dimensional embedding")
                    return embedding
                    
        except aiohttp.ClientError as e:
            logger.error(f"Network error generating embedding: {e}")
            raise EmbeddingError(f"Network error: {str(e)}", cause=e)
        except Exception as e:
            logger.error(f"Failed to generate embedding: {e}")
            raise EmbeddingError(f"Embedding generation failed: {str(e)}", cause=e)
    
    async def generate_embeddings_batch(
        self,
        texts: List[str],
        batch_size: int = 100
    ) -> List[List[float]]:
        """
        Generate embeddings for multiple texts in batches.
        
        @param texts: List of texts to embed
        @type texts: List[str]
        @param batch_size: Number of texts to process per batch
        @type batch_size: int
        @return: List of embedding vectors
        @rtype: List[List[float]]
        @raises: EmbeddingError if generation fails
        """
        try:
            embeddings = []
            
            # Process in batches to avoid rate limits
            for i in range(0, len(texts), batch_size):
                batch = texts[i:i+batch_size]
                logger.info(f"Processing batch {i//batch_size + 1} ({len(batch)} texts)")
                
                # OpenRouter supports batch embedding in a single call
                async with aiohttp.ClientSession() as session:
                    headers = {
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "https://github.com/de-onderbuik/v3",
                        "X-Title": "De Onderbuik v3"
                    }
                    
                    # Truncate texts if needed
                    truncated_batch = [
                        text[:8000] if len(text) > 8000 else text
                        for text in batch
                    ]
                    
                    payload = {
                        "model": self.model_name,
                        "input": truncated_batch
                    }
                    
                    async with session.post(
                        self.embeddings_url,
                        json=payload,
                        headers=headers
                    ) as response:
                        if response.status != 200:
                            error_text = await response.text()
                            raise EmbeddingError(
                                f"OpenRouter API error (status {response.status}): {error_text}"
                            )
                        
                        data = await response.json()
                        
                        # Extract embeddings
                        if "data" not in data:
                            raise EmbeddingError(f"Invalid batch response: {data}")
                        
                        batch_embeddings = [
                            self._normalize_embedding(item["embedding"])
                            for item in sorted(data["data"], key=lambda x: x["index"])
                        ]
                        
                        embeddings.extend(batch_embeddings)
                        
                        # Log batch cost
                        if "usage" in data:
                            tokens = data["usage"].get("total_tokens", 0)
                            cost = (tokens / 1_000_000) * 0.02
                            logger.info(
                                f"💰 Batch embedding: {tokens} tokens, cost: ${cost:.6f}"
                            )
                
                # Small delay between batches to avoid rate limits
                if i + batch_size < len(texts):
                    await asyncio.sleep(0.1)
            
            logger.info(f"✅ Generated {len(embeddings)} embeddings total")
            return embeddings
            
        except Exception as e:
            logger.error(f"Batch embedding failed: {e}")
            raise EmbeddingError(f"Batch embedding failed: {str(e)}", cause=e)
    
    async def get_dimensions(self) -> int:
        """
        Get the dimensionality of embeddings produced by this provider.
        
        @return: Number of dimensions (768 for text-embedding-3-small)
        @rtype: int
        """
        return self.dimensions
    
    async def health_check(self) -> bool:
        """
        Check if the embedding service is healthy and accessible.
        
        @return: True if healthy, False otherwise
        @rtype: bool
        """
        try:
            # Try to generate a simple embedding
            test_text = "Health check"
            embedding = await self.generate_embedding(test_text)
            
            # Verify dimensions and normalization
            if len(embedding) != self.dimensions:
                logger.error(f"Health check failed: wrong dimensions {len(embedding)}")
                return False
            
            norm = math.sqrt(sum(x * x for x in embedding))
            if abs(norm - 1.0) > 0.01:
                logger.error(f"Health check failed: improper normalization {norm}")
                return False
            
            logger.info("✅ Embedding service health check passed")
            return True
            
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return False
    
    def _normalize_embedding(self, embedding: List[float]) -> List[float]:
        """
        Ensure embedding is L2 normalized.
        
        @param embedding: Raw embedding vector
        @type embedding: List[float]
        @return: L2 normalized embedding
        @rtype: List[float]
        """
        # Calculate L2 norm
        norm = math.sqrt(sum(x * x for x in embedding))
        
        # Normalize if needed
        if abs(norm - 1.0) > 0.0001:
            logger.debug(f"Normalizing embedding (original norm: {norm})")
            embedding = [x / norm for x in embedding]
        
        return embedding
