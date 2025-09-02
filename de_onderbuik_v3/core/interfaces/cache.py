"""
Abstract cache interface for De Onderbuik v3

This module defines the abstract base class for caching operations,
enabling consistent interfaces across different cache providers.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from abc import ABC, abstractmethod
from typing import Any, Optional


class CacheInterface(ABC):
    """
    Abstract base class for caching operations.
    
    This interface defines the contract that all cache implementations
    must follow, ensuring consistency across different providers.
    """
    
    @abstractmethod
    async def get(self, key: str) -> Optional[Any]:
        """
        Retrieve a value from cache.
        
        @param key: The cache key
        @type key: str
        @return: The cached value if found, None otherwise
        @rtype: Optional[Any]
        @raises: CacheError if retrieval fails
        """
        pass
    
    @abstractmethod
    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None
    ) -> bool:
        """
        Store a value in cache.
        
        @param key: The cache key
        @type key: str
        @param value: The value to cache
        @type value: Any
        @param ttl: Time to live in seconds (None = no expiration)
        @type ttl: Optional[int]
        @return: True if successful
        @rtype: bool
        @raises: CacheError if storage fails
        """
        pass
    
    @abstractmethod
    async def delete(self, key: str) -> bool:
        """
        Delete a value from cache.
        
        @param key: The cache key
        @type key: str
        @return: True if deletion was successful
        @rtype: bool
        @raises: CacheError if deletion fails
        """
        pass
    
    @abstractmethod
    async def exists(self, key: str) -> bool:
        """
        Check if a key exists in cache.
        
        @param key: The cache key
        @type key: str
        @return: True if key exists
        @rtype: bool
        @raises: CacheError if check fails
        """
        pass
    
    @abstractmethod
    async def clear(self) -> bool:
        """
        Clear all cached values.
        
        @return: True if successful
        @rtype: bool
        @raises: CacheError if clearing fails
        """
        pass
    
    @abstractmethod
    async def health_check(self) -> bool:
        """
        Check if the cache backend is healthy and accessible.
        
        @return: True if healthy, False otherwise
        @rtype: bool
        """
        pass


class CacheError(Exception):
    """
    Base exception for cache-related errors.
    
    This exception should be raised by cache implementations
    when operations fail.
    """
    
    def __init__(self, message: str, cause: Exception = None):
        """
        Initialize cache error.
        
        @param message: Error message
        @type message: str
        @param cause: The underlying exception that caused this error
        @type cause: Exception
        """
        super().__init__(message)
        self.cause = cause
