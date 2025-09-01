"""
Abstract embedding interface for De Onderbuik v3

This module defines the abstract base class for embedding generation,
enabling consistent interfaces across different embedding providers.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from abc import ABC, abstractmethod
from typing import List


class EmbeddingInterface(ABC):
    """
    Abstract base class for embedding generation.
    
    This interface defines the contract that all embedding implementations
    must follow, ensuring consistency across different providers.
    """
    
    @abstractmethod
    async def generate_embedding(self, text: str) -> List[float]:
        """
        Generate an embedding for a single text.
        
        @param text: The text to embed
        @type text: str
        @return: The embedding vector
        @rtype: List[float]
        @raises: EmbeddingError if generation fails
        """
        pass
    
    @abstractmethod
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
        pass
    
    @abstractmethod
    async def get_dimensions(self) -> int:
        """
        Get the dimensionality of embeddings produced by this provider.
        
        @return: Number of dimensions in embedding vectors
        @rtype: int
        """
        pass
    
    @abstractmethod
    async def health_check(self) -> bool:
        """
        Check if the embedding service is healthy and accessible.
        
        @return: True if healthy, False otherwise
        @rtype: bool
        """
        pass


class EmbeddingError(Exception):
    """
    Base exception for embedding-related errors.
    
    This exception should be raised by embedding implementations
    when operations fail.
    """
    
    def __init__(self, message: str, cause: Exception = None):
        """
        Initialize embedding error.
        
        @param message: Error message
        @type message: str
        @param cause: The underlying exception that caused this error
        @type cause: Exception
        """
        super().__init__(message)
        self.cause = cause
