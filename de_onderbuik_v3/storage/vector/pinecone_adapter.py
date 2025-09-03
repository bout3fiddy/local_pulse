"""
Pinecone adapter for vector storage

This module implements the StorageInterface for Pinecone vector database,
providing vector storage and semantic search capabilities as specified in Phase 1.

Key Features:
- 768-dimensional vector storage
- Cosine similarity search
- Metadata filtering
- Batch operations
- Automatic retry logic
- Connection pooling

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import asyncio
from typing import List, Optional

from pinecone import Pinecone
import structlog

from ...core.config.settings import Settings
from ...core.interfaces import StorageError, StorageInterface
from ...core.models import ContextDocument, SearchFilterModel


logger = structlog.get_logger(__name__)


class PineconeAdapter(StorageInterface):
    """
    Pinecone implementation of the StorageInterface.
    
    This adapter provides vector storage and semantic search capabilities
    using Pinecone as the backend, with automatic retry logic and
    connection management.
    """
    
    def __init__(self, settings: Settings):
        """
        Initialize Pinecone adapter with settings.
        
        @param settings: Application settings containing Pinecone configuration
        @type settings: Settings
        """
        self.settings = settings
        self.pc = Pinecone(api_key=settings.pinecone_api_key.get_secret_value())
        self.index = self.pc.Index(settings.pinecone_index_name)
        self.namespace = settings.pinecone_namespace or None  # None uses default namespace
        self.logger = logger.bind(
            service="pinecone_adapter",
            index=settings.pinecone_index_name,
            namespace=self.namespace or "default"
        )
        
        # Retry configuration
        self.max_retries = 3
        self.retry_delay = 1.0  # seconds
    
    async def store(self, doc: ContextDocument) -> str:
        """
        Store a context document in Pinecone.
        
        @param doc: The document to store
        @type doc: ContextDocument
        @return: The ID of the stored document
        @rtype: str
        @raises: StorageError if storage fails
        """
        try:
            self.logger.info(
                "Storing document in Pinecone",
                doc_id=doc.id,
                content_length=len(doc.content)
            )
            
            # Convert to Pinecone format
            vector_data = doc.to_pinecone_format()
            
            # Perform upsert with retry logic
            for attempt in range(self.max_retries):
                try:
                    response = await asyncio.to_thread(
                        self.index.upsert,
                        vectors=[vector_data],
                        namespace=self.namespace
                    )
                    
                    if response.upserted_count == 1:
                        self.logger.info(
                            "Document stored successfully",
                            doc_id=doc.id,
                            attempt=attempt + 1
                        )
                        return doc.id
                    else:
                        raise StorageError(f"Failed to upsert document {doc.id}")
                        
                except Exception as e:
                    if attempt < self.max_retries - 1:
                        self.logger.warning(
                            "Upsert attempt failed, retrying",
                            attempt=attempt + 1,
                            error=str(e)
                        )
                        await asyncio.sleep(self.retry_delay * (attempt + 1))
                    else:
                        raise
            
        except Exception as e:
            self.logger.error(
                "Failed to store document",
                doc_id=doc.id,
                error=str(e),
                error_type=type(e).__name__
            )
            raise StorageError(f"Failed to store document {doc.id}", cause=e)
    
    async def retrieve(self, doc_id: str) -> Optional[ContextDocument]:
        """
        Retrieve a document by ID from Pinecone.
        
        Note: Pinecone doesn't support direct ID retrieval, so we use
        a dummy query with ID filter.
        
        @param doc_id: The ID of the document to retrieve
        @type doc_id: str
        @return: The document if found, None otherwise
        @rtype: Optional[ContextDocument]
        @raises: StorageError if retrieval fails
        """
        try:
            self.logger.info("Retrieving document from Pinecone", doc_id=doc_id)
            
            # Pinecone doesn't support direct fetch by ID in all configurations,
            # so we use a query with ID filter
            dummy_vector = [0.0] * self.settings.vector_dimensions
            
            response = await asyncio.to_thread(
                self.index.query,
                vector=dummy_vector,
                filter={"id": doc_id},
                top_k=1,
                include_metadata=True,
                namespace=self.namespace
            )
            
            if response.matches:
                match = response.matches[0]
                if match.id == doc_id:
                    # Note: We can't fully reconstruct ContextDocument from Pinecone
                    # as full content is stored in Firestore
                    self.logger.info("Document retrieved", doc_id=doc_id)
                    return None  # Would need Firestore integration for full retrieval
            
            self.logger.info("Document not found", doc_id=doc_id)
            return None
            
        except Exception as e:
            self.logger.error(
                "Failed to retrieve document",
                doc_id=doc_id,
                error=str(e)
            )
            raise StorageError(f"Failed to retrieve document {doc_id}", cause=e)
    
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
        @return: List of matching document IDs (full docs need Firestore)
        @rtype: List[ContextDocument]
        @raises: StorageError if search fails
        """
        try:
            self.logger.info(
                "Searching Pinecone",
                top_k=top_k,
                has_filters=filters is not None
            )
            
            # Convert filters to Pinecone format
            pinecone_filter = None
            if filters:
                pinecone_filter = filters.to_pinecone_filter()
            
            # Perform search
            response = await asyncio.to_thread(
                self.index.query,
                vector=embedding,
                filter=pinecone_filter,
                top_k=min(top_k, filters.max_results if filters else top_k),
                include_metadata=True,
                namespace=self.namespace
            )
            
            self.logger.info(
                "Search completed",
                num_results=len(response.matches)
            )
            
            # Convert Pinecone matches to ContextDocument objects with resilience
            docs = []
            for match in response.matches:
                try:
                    # Safely reconstruct ContextDocument from match metadata
                    # Following "Resilience by Design" - graceful degradation
                    doc = ContextDocument(
                        id=match.id,
                        content=match.metadata.get('content_preview', ''),  # Use preview from metadata
                        embeddings=match.values if hasattr(match, 'values') else [0.0] * self.settings.vector_dimensions,
                        source_type=match.metadata.get('doc_type', 'unknown'),
                        enrichment_count=match.metadata.get('enrichment_count', 0),
                        content_hash=match.metadata.get('content_hash', ''),
                        source_refs=[]  # Not stored in metadata, will be empty
                    )
                    # Add score as metadata
                    doc.metadata = {'score': match.score}
                    docs.append(doc)
                    
                except Exception as e:
                    # Graceful degradation - log and skip malformed results
                    # Following "Operational Clarity" - make failures visible
                    self.logger.warning(
                        f"⚠️ Skipping malformed Pinecone result",
                        match_id=match.id,
                        error=str(e),
                        metadata=match.metadata if hasattr(match, 'metadata') else None
                    )
                    continue
            
            if len(docs) < len(response.matches):
                self.logger.warning(
                    f"⚠️ Degraded results: {len(docs)}/{len(response.matches)} documents reconstructed"
                )
            
            return docs
            
        except Exception as e:
            self.logger.error(
                "Search failed",
                error=str(e),
                error_type=type(e).__name__
            )
            raise StorageError("Search operation failed", cause=e)
    
    async def update(self, doc_id: str, content: str) -> bool:
        """
        Update the content of an existing document.
        
        Note: Pinecone doesn't support partial updates, so this would
        require re-embedding and full upsert.
        
        @param doc_id: The ID of the document to update
        @type doc_id: str
        @param content: The new content
        @type content: str
        @return: True if update was successful
        @rtype: bool
        @raises: StorageError if update fails
        """
        self.logger.warning(
            "Update operation not fully implemented",
            doc_id=doc_id,
            reason="Requires re-embedding service"
        )
        # This would need embedding service to generate new embeddings
        # and then perform upsert
        return False
    
    async def delete(self, doc_id: str) -> bool:
        """
        Delete a document by ID from Pinecone.
        
        @param doc_id: The ID of the document to delete
        @type doc_id: str
        @return: True if deletion was successful
        @rtype: bool
        @raises: StorageError if deletion fails
        """
        try:
            self.logger.info("Deleting document from Pinecone", doc_id=doc_id)
            
            await asyncio.to_thread(
                self.index.delete,
                ids=[doc_id],
                namespace=self.namespace
            )
            
            self.logger.info("Document deleted", doc_id=doc_id)
            return True
            
        except Exception as e:
            self.logger.error(
                "Failed to delete document",
                doc_id=doc_id,
                error=str(e)
            )
            raise StorageError(f"Failed to delete document {doc_id}", cause=e)
    
    async def bulk_upsert(self, docs: List[ContextDocument]) -> List[str]:
        """
        Perform bulk upsert operation on multiple documents.
        
        @param docs: List of documents to upsert
        @type docs: List[ContextDocument]
        @return: List of document IDs that were upserted
        @rtype: List[str]
        @raises: StorageError if bulk operation fails
        """
        try:
            self.logger.info("Performing bulk upsert", num_docs=len(docs))
            
            # Convert all documents to Pinecone format
            vectors = [doc.to_pinecone_format() for doc in docs]
            
            # Pinecone recommends batches of 100 vectors
            batch_size = 100
            upserted_ids = []
            
            for i in range(0, len(vectors), batch_size):
                batch = vectors[i:i + batch_size]
                
                response = await asyncio.to_thread(
                    self.index.upsert,
                    vectors=batch,
                    namespace=self.namespace
                )
                
                self.logger.info(
                    "Batch upserted",
                    batch_num=i // batch_size + 1,
                    upserted_count=response.upserted_count
                )
                
                # Extract IDs from batch
                upserted_ids.extend([v["id"] for v in batch])
            
            self.logger.info(
                "Bulk upsert completed",
                total_upserted=len(upserted_ids)
            )
            
            return upserted_ids
            
        except Exception as e:
            self.logger.error(
                "Bulk upsert failed",
                error=str(e),
                error_type=type(e).__name__
            )
            raise StorageError("Bulk upsert operation failed", cause=e)
    
    async def health_check(self) -> bool:
        """
        Check if Pinecone is healthy and accessible.
        
        @return: True if healthy, False otherwise
        @rtype: bool
        """
        try:
            stats = await asyncio.to_thread(
                self.index.describe_index_stats
            )
            
            self.logger.info(
                "Health check passed",
                total_vectors=stats.total_vector_count,
                dimensions=stats.dimension
            )
            
            return stats.dimension == self.settings.vector_dimensions
            
        except Exception as e:
            self.logger.error(
                "Health check failed",
                error=str(e)
            )
            return False
    
    async def get_stats(self) -> dict:
        """
        Get statistics about the Pinecone index.
        
        @return: Dictionary containing storage statistics
        @rtype: dict
        """
        try:
            stats = await asyncio.to_thread(
                self.index.describe_index_stats
            )
            
            return {
                "total_vectors": stats.total_vector_count,
                "dimensions": stats.dimension,
                "index_fullness": stats.index_fullness,
                "namespaces": len(stats.namespaces) if stats.namespaces else 0,
                "namespace_vectors": {
                    ns: info.vector_count
                    for ns, info in (stats.namespaces or {}).items()
                }
            }
            
        except Exception as e:
            self.logger.error(
                "Failed to get stats",
                error=str(e)
            )
            return {
                "error": str(e),
                "total_vectors": 0
            }
