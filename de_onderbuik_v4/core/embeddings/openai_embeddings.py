"""
PURPOSE: OpenAI embedding generation with resilience patterns
CRITICAL COMPONENTS: OpenAIEmbeddingService implementing EmbeddingService contract
NAVIGATION: Implements the abstract EmbeddingService with OpenAI's API
DESIGN DECISIONS: 
    - Circuit breaker protects against API failures
    - Cost tracking per request for monitoring
    - Automatic text truncation to prevent token limit errors
    - Uses OpenAI API (NOT OpenRouter) for text-embedding-3-small model
DEPENDENCIES: openai, circuit_breaker
EXTERNAL: Requires OPENAI_API_KEY environment variable (not OPENROUTER_API_KEY)
EXAMPLE USAGE:
    from de_onderbuik_v4.core.services.service_config import ServiceConfiguration
    config = ServiceConfiguration.load_from_env()
    service = OpenAIEmbeddingService(
        api_key=config.openai.api_key,  # Uses OPENAI_API_KEY from .env
        model=config.openai.embedding_model     # text-embedding-3-small
    )
    result = await service.generate("jazz concert tonight")
"""

import time
import logging
from typing import List, Optional, Dict, Any
import openai

from core.contracts.embeddings import (
    EmbeddingService, EmbeddingResult, EmbeddingProvider
)
from core.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig

logger = logging.getLogger(__name__)

class OpenAIEmbeddingService(EmbeddingService):
    """
    OpenAI embedding service with comprehensive resilience.
    
    TRADE-OFFS:
    - Uses text-embedding-3-small for cost/performance balance
    - Truncates at 8000 tokens vs error (data loss vs availability)
    - 10s timeout may miss slow responses (reliability vs latency)
    """
    
    def __init__(self, api_key: str, model: str = "text-embedding-3-small"):
        self.client = openai.AsyncOpenAI(api_key=api_key)
        self.model = model
        self.max_tokens = 8000
        self.dimensions = 768 if "small" in model else 1536
        
        # Pricing per 1M tokens (current pricing - update as needed)
        self.cost_per_million = 0.02 if "small" in model else 0.13
        
        # Circuit breaker for API protection
        self.circuit_breaker = CircuitBreaker(
            "openai_embeddings",
            CircuitBreakerConfig(
                failure_threshold=5,
                recovery_timeout=60,
                timeout=10.0
            )
        )
        
        # Performance tracking
        self.stats = {
            'requests_total': 0,
            'requests_successful': 0,
            'requests_failed': 0,
            'total_tokens': 0,
            'total_cost_usd': 0.0
        }
    
    async def generate(
        self,
        text: str,
        correlation_id: str = ""
    ) -> Optional[EmbeddingResult]:
        """Generate embeddings with resilience and cost tracking."""
        
        start_time = time.time()
        self.stats['requests_total'] += 1
        
        # Truncate if needed (rough estimate: 4 chars per token)
        if len(text) > self.max_tokens * 4:
            text = text[:self.max_tokens * 4]
            logger.warning(
                f"Text truncated to {self.max_tokens} tokens",
                extra={"correlation_id": correlation_id}
            )
        
        async def _generate():
            response = await self.client.embeddings.create(
                model=self.model,
                input=text
            )
            return response
        
        async def _fallback():
            logger.warning(
                "Embedding circuit breaker open",
                extra={"correlation_id": correlation_id}
            )
            return None
        
        try:
            response = await self.circuit_breaker.call(
                _generate,
                fallback=_fallback,
                correlation_id=correlation_id
            )
            
            if not response:
                self.stats['requests_failed'] += 1
                return None
            
            # Calculate cost (rough token estimate)
            tokens_used = len(text) // 4
            cost_usd = (tokens_used / 1_000_000) * self.cost_per_million
            
            # Update stats
            self.stats['requests_successful'] += 1
            self.stats['total_tokens'] += tokens_used
            self.stats['total_cost_usd'] += cost_usd
            
            latency_ms = (time.time() - start_time) * 1000
            
            return EmbeddingResult(
                embeddings=response.data[0].embedding,
                model=self.model,
                dimensions=self.dimensions,
                provider=EmbeddingProvider.OPENAI,
                tokens_used=tokens_used,
                cost_usd=cost_usd,
                latency_ms=latency_ms
            )
            
        except Exception as e:
            logger.error(
                f"Embedding generation failed: {e}",
                extra={"correlation_id": correlation_id}
            )
            self.stats['requests_failed'] += 1
            return None
    
    async def generate_batch(
        self,
        texts: List[str],
        correlation_id: str = ""
    ) -> List[Optional[EmbeddingResult]]:
        """Generate embeddings for multiple texts efficiently."""
        
        # OpenAI supports batch embedding
        # Process in chunks to avoid rate limits
        batch_size = 20
        results = []
        
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            
            try:
                response = await self.client.embeddings.create(
                    model=self.model,
                    input=batch
                )
                
                for j, embedding_data in enumerate(response.data):
                    text_idx = i + j
                    tokens_used = len(texts[text_idx]) // 4
                    cost_usd = (tokens_used / 1_000_000) * self.cost_per_million
                    
                    result = EmbeddingResult(
                        embeddings=embedding_data.embedding,
                        model=self.model,
                        dimensions=self.dimensions,
                        provider=EmbeddingProvider.OPENAI,
                        tokens_used=tokens_used,
                        cost_usd=cost_usd,
                        latency_ms=0  # Not tracked for batch
                    )
                    results.append(result)
                    
            except Exception as e:
                logger.error(f"Batch embedding failed: {e}")
                # Add None for failed items
                results.extend([None] * len(batch))
        
        return results
    
    async def health_check(self) -> Dict[str, Any]:
        """Check embedding service health."""
        
        try:
            # Test with minimal text
            result = await self.generate("health check", "health_check")
            
            return {
                "status": "healthy" if result else "degraded",
                "provider": "openai",
                "model": self.model,
                "circuit_breaker": self.circuit_breaker.get_stats(),
                "statistics": self.stats
            }
        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "statistics": self.stats
            }
