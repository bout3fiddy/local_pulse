"""
SHA256-based cache key generation for De Onderbuik v3.

This module provides collision-resistant, hierarchical cache key generation
using SHA256 hashing as specified in Phase 6 caching requirements.

Key Features:
- SHA256-based hashing for collision resistance
- Hierarchical key structure with namespaces
- Versioned keys for cache invalidation
- Consistent parameter ordering
- 16-character hash truncation (64 bits of entropy)

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import hashlib
import json
from typing import Dict, Any, Optional

import structlog

logger = structlog.get_logger(__name__)


class CacheKeyGenerator:
    """
    Hierarchical, versioned cache key generator with collision-resistant hashing.
    
    This class generates consistent cache keys using SHA256 hashing with
    namespace separation and version control for distributed cache invalidation.
    """
    
    def __init__(self, version: str = "v1"):
        """
        Initialize cache key generator.
        
        @param version: Cache version for invalidation
        @type version: str
        """
        self.version = version
        self.namespace_separator = ":"
        self.logger = logger.bind(
            service="cache_key_generator",
            version=version
        )
    
    def generate_key(self,
                    namespace: str,
                    operation: str,
                    params: Dict[str, Any]) -> str:
        """
        Generate consistent cache keys with collision-resistant hashing.
        
        Uses SHA256 for better collision resistance than MD5, with consistent
        parameter ordering and hierarchical structure.
        
        @param namespace: Cache namespace (e.g., "embeddings", "search")
        @type namespace: str
        @param operation: Operation type (e.g., "results", "generate")
        @type operation: str
        @param params: Parameters to hash into the key
        @type params: Dict[str, Any]
        @return: Hierarchical cache key
        @rtype: str
        """
        try:
            # Sort params for consistency across different call orders
            sorted_params = sorted(params.items())
            
            # Use SHA256 for better collision resistance than MD5
            param_hash = hashlib.sha256(
                json.dumps(sorted_params, sort_keys=True).encode('utf-8')
            ).hexdigest()[:16]  # First 16 chars of SHA256 (64 bits entropy)
            
            # Hierarchical key structure
            key_parts = [
                self.version,
                namespace,
                operation,
                param_hash
            ]
            
            key = self.namespace_separator.join(key_parts)
            
            self.logger.debug(
                "Generated cache key",
                namespace=namespace,
                operation=operation,
                param_count=len(params),
                key_length=len(key),
                hash_preview=param_hash[:8]
            )
            
            return key
        except Exception as e:
            self.logger.error(
                "Failed to generate cache key",
                namespace=namespace,
                operation=operation,
                error=str(e)
            )
            # Fallback to simple key without hashing
            return f"{self.version}:{namespace}:{operation}:error"
    
    def generate_pattern(self, namespace: str = "*", operation: str = "*") -> str:
        """
        Generate key pattern for bulk operations using SCAN.
        
        @param namespace: Namespace pattern (* for all)
        @type namespace: str
        @param operation: Operation pattern (* for all)
        @type operation: str
        @return: Key pattern for SCAN operations
        @rtype: str
        """
        pattern_parts = [
            self.version,
            namespace,
            operation,
            "*"
        ]
        
        pattern = self.namespace_separator.join(pattern_parts)
        
        self.logger.debug(
            "Generated cache pattern",
            namespace=namespace,
            operation=operation,
            pattern=pattern
        )
        
        return pattern
    
    def embedding_key(self, text: str, model: str = "default") -> str:
        """
        Generate key for embedding cache.
        
        @param text: Text to embed
        @type text: str
        @param model: Embedding model name
        @type model: str
        @return: Embedding cache key
        @rtype: str
        """
        # Use SHA256 hash of the full text for collision resistance
        text_hash = hashlib.sha256(text.encode('utf-8')).hexdigest()[:16]
        
        key = f"{self.version}:embeddings:{model}:{text_hash}"
        
        self.logger.debug(
            "Generated embedding key",
            text_length=len(text),
            model=model,
            text_hash_preview=text_hash[:8]
        )
        
        return key
    
    def search_key(self, query: str, filters: Optional[Dict[str, Any]] = None) -> str:
        """
        Generate key for search result cache.
        
        @param query: Search query
        @type query: str
        @param filters: Search filters
        @type filters: Optional[Dict[str, Any]]
        @return: Search cache key
        @rtype: str
        """
        params = {
            "query": query,
            "filters": filters or {}
        }
        
        return self.generate_key(
            namespace="search",
            operation="results",
            params=params
        )
    
    def context_key(self, context_id: str) -> str:
        """
        Generate key for context document cache.
        
        @param context_id: Context document ID
        @type context_id: str
        @return: Context cache key
        @rtype: str
        """
        key = f"{self.version}:contexts:{context_id}"
        
        self.logger.debug(
            "Generated context key",
            context_id=context_id
        )
        
        return key
    
    def entity_key(self, entity_name: str, entity_type: str) -> str:
        """
        Generate key for entity enrichment cache.
        
        @param entity_name: Name of the entity
        @type entity_name: str
        @param entity_type: Type of entity (venue, artist, etc.)
        @type entity_type: str
        @return: Entity cache key
        @rtype: str
        """
        # Normalize name for consistent keys
        normalized_name = entity_name.lower().replace(" ", "_")
        
        key = f"{self.version}:entities:{entity_type}:{normalized_name}"
        
        self.logger.debug(
            "Generated entity key",
            entity_name=entity_name,
            entity_type=entity_type,
            normalized_name=normalized_name
        )
        
        return key
    
    def response_key(self, query: str, context_hash: str) -> str:
        """
        Generate key for LLM response cache.
        
        @param query: User query
        @type query: str
        @param context_hash: Hash of the context used
        @type context_hash: str
        @return: Response cache key
        @rtype: str
        """
        params = {
            "query": query,
            "context_hash": context_hash
        }
        
        return self.generate_key(
            namespace="responses",
            operation="generate",
            params=params
        )
    
    def conversation_key(self, session_id: str, turn: int) -> str:
        """
        Generate key for conversation turn cache.
        
        @param session_id: Session identifier
        @type session_id: str
        @param turn: Turn number in conversation
        @type turn: int
        @return: Conversation cache key
        @rtype: str
        """
        key = f"{self.version}:conversations:{session_id}:{turn}"
        
        self.logger.debug(
            "Generated conversation key",
            session_id=session_id,
            turn=turn
        )
        
        return key
    
    def enrichment_key(self, entity_name: str, entity_category: str) -> str:
        """
        Generate key for entity enrichment data.
        
        @param entity_name: Name of the entity
        @type entity_name: str
        @param entity_category: Category of the entity
        @type entity_category: str
        @return: Enrichment cache key
        @rtype: str
        """
        params = {
            "name": entity_name.lower().strip(),
            "category": entity_category.lower()
        }
        
        return self.generate_key(
            namespace="enrichments",
            operation="data",
            params=params
        )
    
    def extract_namespace(self, key: str) -> Optional[str]:
        """
        Extract namespace from a cache key.
        
        @param key: Cache key to parse
        @type key: str
        @return: Namespace if found
        @rtype: Optional[str]
        """
        try:
            parts = key.split(self.namespace_separator)
            if len(parts) >= 2:
                return parts[1]  # Second part is namespace
        except Exception as e:
            self.logger.warning(
                "Failed to extract namespace from key",
                key=key,
                error=str(e)
            )
        
        return None
    
    def extract_operation(self, key: str) -> Optional[str]:
        """
        Extract operation from a cache key.
        
        @param key: Cache key to parse
        @type key: str
        @return: Operation if found
        @rtype: Optional[str]
        """
        try:
            parts = key.split(self.namespace_separator)
            if len(parts) >= 3:
                return parts[2]  # Third part is operation
        except Exception as e:
            self.logger.warning(
                "Failed to extract operation from key",
                key=key,
                error=str(e)
            )
        
        return None
    
    def is_valid_key(self, key: str) -> bool:
        """
        Validate that a key follows the expected format.
        
        @param key: Key to validate
        @type key: str
        @return: True if key is valid
        @rtype: bool
        """
        try:
            parts = key.split(self.namespace_separator)
            
            # Should have at least version:namespace:operation:hash
            if len(parts) < 4:
                return False
            
            # First part should be version
            if not parts[0].startswith("v"):
                return False
            
            # All parts should be non-empty
            if any(not part for part in parts):
                return False
            
            return True
        except Exception:
            return False


# Global key generator instance
_key_generator: Optional[CacheKeyGenerator] = None


def get_key_generator() -> CacheKeyGenerator:
    """
    Get the global cache key generator instance.
    
    @return: Cache key generator instance
    @rtype: CacheKeyGenerator
    """
    global _key_generator
    
    if _key_generator is None:
        _key_generator = CacheKeyGenerator()
    
    return _key_generator
