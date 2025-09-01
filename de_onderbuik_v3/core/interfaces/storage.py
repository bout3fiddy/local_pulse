"""
Abstract storage interface for De Onderbuik v3

This module defines the abstract base classes for storage operations,
enabling provider swapping and consistent interfaces across different
storage backends as specified in Phase 1.

Key Features:
- Abstract base class for storage operations
- Consistent interface across providers
- Support for bulk operations
- Built-in retry and health check requirements

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from abc import ABC, abstractmethod
from typing import List, Optional

from ..models import ContextDocument, SearchFilterModel


class StorageInterface(ABC):
    """
    Abstract base class for storage operations.
    
    This interface defines the contract that all storage implementations
    must follow, ensuring consistency across different providers and
    enabling easy swapping between implementations.
    """
    
    @abstractmethod
    async def store(self, doc: ContextDocument) -> str:
        """
        Store a context document.
        
        @param doc: The document to store
        @type doc: ContextDocument
        @return: The ID of the stored document
        @rtype: str
        @raises: StorageError if storage fails
        """
        pass
    
    @abstractmethod
    async def retrieve(self, doc_id: str) -> Optional[ContextDocument]:
        """
        Retrieve a document by ID.
        
        @param doc_id: The ID of the document to retrieve
        @type doc_id: str
        @return: The document if found, None otherwise
        @rtype: Optional[ContextDocument]
        @raises: StorageError if retrieval fails
        """
        pass
    
    @abstractmethod
    async def search(
        self,
        embedding: List[float],
        top_k: int = 10,
        filters: Optional[SearchFilterModel] = None
    ) -> List[ContextDocument]:
        """
        Search for documents using embedding similarity.
        
        @param embedding: The query embedding vector
        @type embedding: List[float]
        @param top_k: Maximum number of results to return
        @type top_k: int
        @param filters: Optional filters to apply
        @type filters: Optional[SearchFilterModel]
        @return: List of matching documents
        @rtype: List[ContextDocument]
        @raises: StorageError if search fails
        """
        pass
    
    @abstractmethod
    async def update(self, doc_id: str, content: str) -> bool:
        """
        Update the content of an existing document.
        
        @param doc_id: The ID of the document to update
        @type doc_id: str
        @param content: The new content
        @type content: str
        @return: True if update was successful
        @rtype: bool
        @raises: StorageError if update fails
        """
        pass
    
    @abstractmethod
    async def delete(self, doc_id: str) -> bool:
        """
        Delete a document by ID.
        
        @param doc_id: The ID of the document to delete
        @type doc_id: str
        @return: True if deletion was successful
        @rtype: bool
        @raises: StorageError if deletion fails
        """
        pass
    
    @abstractmethod
    async def bulk_upsert(self, docs: List[ContextDocument]) -> List[str]:
        """
        Perform bulk upsert operation on multiple documents.
        
        @param docs: List of documents to upsert
        @type docs: List[ContextDocument]
        @return: List of document IDs that were upserted
        @rtype: List[str]
        @raises: StorageError if bulk operation fails
        """
        pass
    
    @abstractmethod
    async def health_check(self) -> bool:
        """
        Check if the storage backend is healthy and accessible.
        
        @return: True if healthy, False otherwise
        @rtype: bool
        """
        pass
    
    @abstractmethod
    async def get_stats(self) -> dict:
        """
        Get statistics about the storage backend.
        
        @return: Dictionary containing storage statistics
        @rtype: dict
        """
        pass


class StorageError(Exception):
    """
    Base exception for storage-related errors.
    
    This exception should be raised by storage implementations
    when operations fail, providing consistent error handling
    across different backends.
    """
    
    def __init__(self, message: str, cause: Optional[Exception] = None):
        """
        Initialize storage error.
        
        @param message: Error message
        @type message: str
        @param cause: The underlying exception that caused this error
        @type cause: Optional[Exception]
        """
        super().__init__(message)
        self.cause = cause
