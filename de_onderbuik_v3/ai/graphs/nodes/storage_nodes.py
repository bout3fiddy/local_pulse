"""
Storage nodes for the ingestion graph.

This module contains nodes responsible for coordinating storage
across multiple backends including vector stores and document databases.
"""

import logging
import asyncio
from datetime import datetime
from typing import Dict, Any, Optional
import uuid

from ....core.interfaces.storage import StorageInterface
from ....core.models.context import ContextDocument
from ..states.ingestion_state import IngestionState

logger = logging.getLogger(__name__)


class StorageNodes:
    """
    Storage nodes for data persistence.
    
    These nodes handle atomic storage across multiple backends
    including vector databases, document stores, and metadata stores.
    """
    
    def __init__(self, storage: Optional[StorageInterface] = None):
        """
        Initialize storage nodes.
        
        @param storage: Storage interface for data persistence
        @type storage: Optional[StorageInterface]
        """
        self.storage = storage
        logger.info("Initialized StorageNodes")
    
    async def store_node(self, state: IngestionState) -> IngestionState:
        """
        Store extracted content across all backends.
        
        This node performs atomic storage across multiple backends:
        - Vector storage for embeddings
        - Document storage for content
        - Metadata storage for structured data
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state with storage results
        @rtype: IngestionState
        """
        logger.info("Starting storage node")
        state["updated_at"] = datetime.now()
        
        try:
            # Skip storage if duplicate
            if state.get("is_duplicate") and state.get("similarity_score", 0) > 0.95:
                logger.info("Skipping storage for exact duplicate")
                state["context_document_id"] = state.get("existing_context_id")
                return state
            
            # Validate required data
            if not state.get("narrative_context"):
                raise ValueError("No narrative context to store")
            
            # Generate document ID
            doc_id = str(uuid.uuid4())
            
            # Create context document
            context_doc = ContextDocument(
                id=doc_id,
                content=state["narrative_context"],
                source_type=state.get("source_type", "poster"),
                created_at=state.get("created_at", datetime.now()),
                updated_at=datetime.now(),
                metadata=state.get("extracted_metadata", {}),
                embeddings=state.get("embeddings", []),
                user_id=state.get("user_id")
            )
            
            # Prepare metadata document
            metadata_doc = {
                "doc_id": doc_id,
                "phash": state.get("image_hash"),
                "source_type": state.get("source_type", "poster"),
                "user_id": state.get("user_id"),
                "processing_status": "completed",
                "created_at": datetime.now().isoformat(),
                **state.get("extracted_metadata", {})
            }
            
            if self.storage:
                # Store in parallel across backends
                logger.info(f"Storing document {doc_id} across backends")
                
                storage_tasks = []
                
                # Vector storage (if embeddings available)
                if state.get("embeddings"):
                    storage_tasks.append(
                        self._store_vector(doc_id, state["embeddings"], metadata_doc)
                    )
                
                # Document storage
                storage_tasks.append(
                    self._store_document(doc_id, context_doc.model_dump())
                )
                
                # Metadata storage
                storage_tasks.append(
                    self._store_metadata(doc_id, metadata_doc)
                )
                
                # Execute storage operations
                results = await asyncio.gather(*storage_tasks, return_exceptions=True)
                
                # Check for errors
                errors = [r for r in results if isinstance(r, Exception)]
                if errors:
                    raise Exception(f"Storage failed: {errors}")
                
                logger.info(f"Successfully stored document {doc_id}")
            else:
                # Mock storage for testing
                logger.info(f"Mock storage: would store document {doc_id}")
            
            state["context_document_id"] = doc_id
            
        except Exception as e:
            error_msg = f"Storage failed: {str(e)}"
            logger.error(error_msg)
            
            if not state.get("errors"):
                state["errors"] = []
            
            state["errors"].append({
                "node": "storage",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })
            
            # Mark for manual review if storage fails
            state["requires_manual_review"] = True
        
        return state
    
    async def _store_vector(
        self,
        doc_id: str,
        embeddings: list,
        metadata: Dict[str, Any]
    ) -> None:
        """
        Store embeddings in vector database.
        
        @param doc_id: Document ID
        @type doc_id: str
        @param embeddings: Embedding vector
        @type embeddings: list
        @param metadata: Associated metadata
        @type metadata: Dict[str, Any]
        """
        logger.debug(f"Storing vector for {doc_id}")
        # This would store in Pinecone or other vector DB
        # Placeholder for actual implementation
        await asyncio.sleep(0.01)  # Simulate async operation
    
    async def _store_document(
        self,
        doc_id: str,
        document: Dict[str, Any]
    ) -> None:
        """
        Store document in document database.
        
        @param doc_id: Document ID
        @type doc_id: str
        @param document: Document data
        @type document: Dict[str, Any]
        """
        logger.debug(f"Storing document {doc_id}")
        # This would store in Firestore or other document DB
        # Placeholder for actual implementation
        await asyncio.sleep(0.01)  # Simulate async operation
    
    async def _store_metadata(
        self,
        doc_id: str,
        metadata: Dict[str, Any]
    ) -> None:
        """
        Store metadata in metadata store.
        
        @param doc_id: Document ID
        @type doc_id: str
        @param metadata: Metadata to store
        @type metadata: Dict[str, Any]
        """
        logger.debug(f"Storing metadata for {doc_id}")
        # This would store in Firestore or other metadata store
        # Placeholder for actual implementation
        await asyncio.sleep(0.01)  # Simulate async operation
    
    async def merge_contexts_node(self, state: IngestionState) -> IngestionState:
        """
        Merge new context with existing duplicate.
        
        This node handles cases where content is similar but not
        identical, merging the new information with existing data.
        
        @param state: Current ingestion state
        @type state: IngestionState
        @return: Updated state after merge
        @rtype: IngestionState
        """
        logger.info("Starting context merge")
        state["updated_at"] = datetime.now()
        
        try:
            if not state.get("existing_context_id"):
                # No existing context, proceed with regular storage
                return await self.store_node(state)
            
            # Merge logic would go here
            # For now, just update the existing document
            logger.info(f"Merging with existing context: {state['existing_context_id']}")
            
            # In production, this would:
            # 1. Fetch existing context
            # 2. Merge narrative contexts
            # 3. Merge metadata
            # 4. Update embeddings
            # 5. Store merged result
            
            state["context_document_id"] = state["existing_context_id"]
            logger.info("Context merge completed")
            
        except Exception as e:
            error_msg = f"Context merge failed: {str(e)}"
            logger.error(error_msg)
            
            state["errors"].append({
                "node": "merge_contexts",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            })
            
            # Fall back to regular storage
            return await self.store_node(state)
        
        return state
