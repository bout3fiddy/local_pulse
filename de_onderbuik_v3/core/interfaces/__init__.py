"""
Core interfaces for De Onderbuik v3

This package provides abstract base classes that define the contracts
for various services in the application, enabling provider swapping
and consistent interfaces.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from .cache import CacheError, CacheInterface
from .embedding import EmbeddingError, EmbeddingInterface
from .storage import StorageError, StorageInterface

__all__ = [
    # Storage interface
    "StorageInterface",
    "StorageError",
    # Embedding interface
    "EmbeddingInterface",
    "EmbeddingError",
    # Cache interface
    "CacheInterface",
    "CacheError",
]
