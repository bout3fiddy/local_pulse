"""
Response streaming coordinator.

This module provides:
- Graph execution with streaming
- Response chunking and buffering
- Citation and suggestion streaming
- Stream lifecycle management
"""

import logging
import asyncio
import json
from typing import Optional, List, Dict, Any, AsyncGenerator
from datetime import datetime

from de_onderbuik_v3.ai.graphs.conversation import ConversationGraph, ConversationState
from de_onderbuik_v3.services.session_manager import SessionManager
from de_onderbuik_v3.services.citation_extractor import CitationExtractor
from de_onderbuik_v3.streaming.sse_handler import SSEEventType

logger = logging.getLogger(__name__)


class ResponseStreamer:
    """
    Coordinates streaming of conversation responses.
    
    This streamer:
    - Executes conversation graph with streaming
    - Manages response chunking
    - Streams citations and suggestions
    - Handles stream lifecycle
    """
    
    def __init__(self):
        """Initialize response streamer with required services."""
        self.conversation_graph = ConversationGraph()
        self.session_manager = SessionManager()
        self.citation_extractor = CitationExtractor()
        
        # Streaming configuration
        self.chunk_size = 50  # Characters per chunk
        self.chunk_delay = 0.01  # Delay between chunks (seconds)
        
        logger.info("🌊 Initialized ResponseStreamer")
    
    async def stream_conversation(self,
                                 query: str,
                                 session_id: str,
                                 user_id: Optional[str] = None) -> AsyncGenerator[Dict, None]:
        """
        Stream conversation response with all components.
        
        Args:
            query: User's query
            session_id: Session identifier
            user_id: Optional user identifier
            
        Yields:
            Stream events (content, citations, suggestions)
            
        Architecture:
            1. Execute graph up to response generation
            2. Stream response chunks as they're generated
            3. Complete graph execution for citations/suggestions
            4. Stream final metadata elements
        """
        start_time = datetime.now()
        logger.info(f"🌊 Starting streaming conversation for session {session_id}")
        
        try:
            # Load session context
            session = await self.session_manager.load_session(session_id, user_id)
            conversation_history = session.messages
            
            # Initialize conversation state
            initial_state = ConversationState(
                query=query,
                session_id=session_id,
                user_id=user_id,
                conversation_history=conversation_history,
                search_results=[],
                assembled_context="",
                query_type="",
                extracted_filters={},
                search_strategy="",
                response="",
                response_chunks=[],
                citations=[],
                follow_up_suggestions=[],
                processing_time_ms=0,
                tokens_used=0,
                error=None
            )
            
            # Execute graph with streaming hooks
            async for event in self._stream_graph_execution(initial_state):
                yield event
            
            # Update session with conversation
            if initial_state.get("response") and not initial_state.get("error"):
                await self.session_manager.update_session(
                    session_id=session_id,
                    query=query,
                    response=initial_state["response"],
                    context_used=initial_state.get("assembled_context", ""),
                    metadata={
                        "citations": len(initial_state.get("citations", [])),
                        "tokens_used": initial_state.get("tokens_used", 0)
                    }
                )
            
            # Send completion event
            elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            yield {
                "type": SSEEventType.DONE,
                "data": {
                    "status": "completed",
                    "elapsed_ms": elapsed_ms
                }
            }
            
            logger.info(f"✅ Streaming completed in {elapsed_ms}ms")
            
        except Exception as e:
            logger.error(f"❌ Streaming failed: {e}")
            yield {
                "type": SSEEventType.ERROR,
                "data": {"error": str(e)}
            }
    
    async def _stream_graph_execution(self, state: ConversationState) -> AsyncGenerator[Dict, None]:
        """
        Execute graph with streaming support at response generation.
        
        Args:
            state: Initial conversation state
            
        Yields:
            Stream events during execution
        """
        graph = self.conversation_graph.graph
        
        # Track which nodes have been processed
        processed_nodes = set()
        
        # Execute graph step by step
        async for node_name, node_state in graph.astream(state):
            logger.debug(f"🔄 Processing node: {node_name}")
            
            # Update state from node execution
            state.update(node_state)
            
            # Handle specific nodes with streaming
            if node_name == "generate_response" and node_name not in processed_nodes:
                # Stream response chunks
                async for chunk_event in self._stream_response_chunks(node_state):
                    yield chunk_event
                processed_nodes.add(node_name)
                
            elif node_name == "extract_citations" and node_name not in processed_nodes:
                # Send citations after response
                if node_state.get("citations"):
                    yield {
                        "type": SSEEventType.CITATIONS,
                        "data": [
                            {
                                "number": c.get("number"),
                                "preview": c.get("preview"),
                                "metadata": c.get("metadata")
                            }
                            for c in node_state["citations"]
                        ]
                    }
                processed_nodes.add(node_name)
                
            elif node_name == "suggest_follow_ups" and node_name not in processed_nodes:
                # Send follow-up suggestions
                if node_state.get("follow_up_suggestions"):
                    yield {
                        "type": SSEEventType.SUGGESTIONS,
                        "data": node_state["follow_up_suggestions"]
                    }
                processed_nodes.add(node_name)
    
    async def _stream_response_chunks(self, state: Dict) -> AsyncGenerator[Dict, None]:
        """
        Stream response in chunks for progressive rendering.
        
        Args:
            state: Conversation state with response
            
        Yields:
            Content chunk events
        """
        response = state.get("response", "")
        
        if not response:
            return
        
        # Check if we have pre-chunked response
        if state.get("response_chunks"):
            # Stream pre-generated chunks
            for chunk in state["response_chunks"]:
                yield {
                    "type": SSEEventType.CONTENT,
                    "data": chunk
                }
                await asyncio.sleep(self.chunk_delay)
        else:
            # Chunk the response for streaming
            chunks = self._chunk_text(response)
            
            for chunk in chunks:
                yield {
                    "type": SSEEventType.CONTENT,
                    "data": chunk
                }
                await asyncio.sleep(self.chunk_delay)
    
    def _chunk_text(self, text: str) -> List[str]:
        """
        Split text into chunks for streaming.
        
        Args:
            text: Text to chunk
            
        Returns:
            List of text chunks
            
        Strategy:
            - Try to break at sentence boundaries
            - Fall back to word boundaries
            - Respect minimum chunk size
        """
        if not text:
            return []
        
        chunks = []
        current_chunk = ""
        
        # Split by sentences first
        sentences = text.split('. ')
        
        for i, sentence in enumerate(sentences):
            # Add period back except for last sentence
            if i < len(sentences) - 1:
                sentence += '.'
            
            # If sentence fits in chunk, add it
            if len(current_chunk) + len(sentence) <= self.chunk_size:
                current_chunk += sentence
                if i < len(sentences) - 1:
                    current_chunk += ' '
            else:
                # Current chunk is full
                if current_chunk:
                    chunks.append(current_chunk)
                
                # If sentence itself is too long, split by words
                if len(sentence) > self.chunk_size:
                    words = sentence.split()
                    current_chunk = ""
                    
                    for word in words:
                        if len(current_chunk) + len(word) + 1 <= self.chunk_size:
                            if current_chunk:
                                current_chunk += " "
                            current_chunk += word
                        else:
                            if current_chunk:
                                chunks.append(current_chunk)
                            current_chunk = word
                else:
                    current_chunk = sentence
                    if i < len(sentences) - 1:
                        current_chunk += ' '
        
        # Add remaining chunk
        if current_chunk:
            chunks.append(current_chunk)
        
        return chunks
    
    async def stream_search_results(self,
                                   query: str,
                                   filters: Optional[Dict] = None,
                                   top_k: int = 10) -> AsyncGenerator[Dict, None]:
        """
        Stream search results as they're found.
        
        Args:
            query: Search query
            filters: Optional search filters
            top_k: Number of results
            
        Yields:
            Search result events
        """
        from de_onderbuik_v3.ai.search.hybrid_search import HybridSearchService
        
        search_service = HybridSearchService()
        
        logger.info(f"🔍 Streaming search for: '{query[:50]}...'")
        
        try:
            # Execute search
            results = await search_service.search(query, filters, top_k)
            
            # Stream results one by one
            for idx, result in enumerate(results):
                yield {
                    "type": "search_result",
                    "data": {
                        "index": idx,
                        "id": result.id,
                        "content": result.content[:200],  # Preview
                        "score": result.score,
                        "metadata": result.metadata
                    }
                }
                await asyncio.sleep(0.05)  # Small delay between results
            
            # Send completion
            yield {
                "type": "search_complete",
                "data": {"total": len(results)}
            }
            
        except Exception as e:
            logger.error(f"❌ Search streaming failed: {e}")
            yield {
                "type": SSEEventType.ERROR,
                "data": {"error": f"Search failed: {str(e)}"}
            }
