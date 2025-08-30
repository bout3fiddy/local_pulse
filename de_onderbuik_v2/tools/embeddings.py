"""
Embedding generation for semantic search.
"""

from sentence_transformers import SentenceTransformer
from typing import List, Dict, Any, Optional
import hashlib


# Global model instance (lazy loaded)
EMBEDDING_MODEL = None


def get_embedding_model():
    """Lazy load embedding model."""
    global EMBEDDING_MODEL
    if EMBEDDING_MODEL is None:
        EMBEDDING_MODEL = SentenceTransformer('all-MiniLM-L6-v2')
    return EMBEDDING_MODEL


async def generate_embedding(text: str) -> List[float]:
    """Generate embedding for text.

    Uses local model to avoid API costs.
    Could also use Vertex AI Embeddings API.
    """
    model = get_embedding_model()
    embedding = model.encode(text).tolist()
    return embedding


def generate_event_embeddings(event_data: dict) -> Dict[str, List[float]]:
    """Generate multiple embeddings for an event."""
    model = get_embedding_model()
    
    embeddings = {}
    
    # Event description embedding
    event_text = f"{event_data.get('event_name', '')} {event_data.get('event_description', '')}"
    if event_text.strip():
        embeddings['event_description'] = model.encode(event_text).tolist()
    
    # Venue context embedding
    venue_text = ""
    if 'venue' in event_data:
        venue = event_data['venue']
        venue_text = f"{venue.get('name', '')} {venue.get('type', '')} in {venue.get('address', '')}"
    if venue_text.strip():
        embeddings['venue_context'] = model.encode(venue_text).tolist()
    
    # Entity context embedding
    if 'entities' in event_data and event_data['entities']:
        entity_text = ' '.join([f"{e.get('name', '')} ({e.get('type', '')})" for e in event_data['entities']])
        if entity_text.strip():
            embeddings['entity_context'] = model.encode(entity_text).tolist()
    
    return embeddings


def normalize_entity_name(name: str, entity_type: str = None) -> str:
    """Create canonical name for entity deduplication."""
    # Lowercase, remove special chars, sort words
    cleaned = name.lower().strip()
    cleaned = ''.join(c for c in cleaned if c.isalnum() or c.isspace())
    words = sorted(cleaned.split())
    canonical = ' '.join(words)
    
    # Add type suffix for uniqueness
    if entity_type:
        canonical = f"{canonical}_{entity_type.lower()}"
    
    return canonical


def create_embedding_cache_key(text: str) -> str:
    """Create cache key for embeddings to avoid recomputation."""
    return hashlib.md5(text.encode('utf-8')).hexdigest()


class EmbeddingCache:
    """Simple in-memory cache for embeddings."""
    
    def __init__(self, max_size: int = 1000):
        self.cache: Dict[str, List[float]] = {}
        self.max_size = max_size
        self.access_order: List[str] = []
    
    def get(self, text: str) -> Optional[List[float]]:
        """Get cached embedding."""
        key = create_embedding_cache_key(text)
        if key in self.cache:
            # Move to end (most recently used)
            self.access_order.remove(key)
            self.access_order.append(key)
            return self.cache[key]
        return None
    
    def put(self, text: str, embedding: List[float]):
        """Cache embedding with LRU eviction."""
        key = create_embedding_cache_key(text)
        
        # Evict oldest if at capacity
        if len(self.cache) >= self.max_size and key not in self.cache:
            oldest_key = self.access_order.pop(0)
            del self.cache[oldest_key]
        
        self.cache[key] = embedding
        if key not in self.access_order:
            self.access_order.append(key)


# Global embedding cache
embedding_cache = EmbeddingCache()


async def generate_embedding_with_cache(text: str) -> List[float]:
    """Generate embedding with caching."""
    # Check cache first
    cached = embedding_cache.get(text)
    if cached:
        return cached
    
    # Generate new embedding
    embedding = await generate_embedding(text)
    
    # Cache for future use
    embedding_cache.put(text, embedding)
    
    return embedding
