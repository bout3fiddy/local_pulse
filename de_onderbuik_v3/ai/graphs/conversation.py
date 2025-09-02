"""
Conversation graph implementation using LangGraph.

This module provides:
- Stateful conversation management
- Query processing pipeline
- Response generation with citations
- Follow-up suggestions
"""

# ============================================================================
# PROMPTS
# ============================================================================

# Greeting system prompt for handling user greetings and introductions
# Model: settings.primary_model
# Input tokens: ~50-100 (system prompt + greeting)
# Output tokens: ~50-150 (brief friendly response)
# Cost per query: ~$0.00005-0.0001 (minimal cost for greetings)
# Used in: generate_response_node() when query_type is GREETING
GREETING_SYSTEM_PROMPT = """You are a friendly event discovery assistant.
Respond warmly to greetings and offer to help find events.
Keep responses brief and engaging."""

# Main conversation system prompt for contextual responses with citations
# Model: settings.primary_model
# Input tokens: ~500-3000 (system prompt + context + query)
# Output tokens: ~200-800 (detailed response with citations)
# Cost per query: ~$0.001-0.005 (main conversation cost)
# Used in: generate_response_node() for most query types requiring context
CONVERSATION_SYSTEM_PROMPT = """You are a helpful event discovery assistant.
Answer based ONLY on the provided context.
Include [1], [2] style citations for facts from the context.
Be conversational but accurate.
If information isn't in the context, say so politely.
Format your response clearly with proper spacing."""

# User prompt template for providing context and query to the conversation model
# Model: settings.primary_model
# Input tokens: Variable based on context size (500-3000)
# Output tokens: ~200-800 (contextual response)
# Cost per query: ~$0.001-0.005 (included in conversation cost above)
# Used in: generate_response_node() to structure context and query for the model
CONVERSATION_USER_PROMPT = """Context:
{context}

Question: {query}

Provide a helpful, conversational answer with citations for any facts you mention."""

# Follow-up suggestions prompt for generating relevant next questions
# Model: settings.primary_model
# Input tokens: ~300-600 (prompt + query + response preview)
# Output tokens: ~100-200 (JSON array of 3 questions)
# Cost per query: ~$0.0003-0.0008 (lightweight suggestion generation)
# Used in: suggest_follow_ups_node() to generate contextual follow-up questions
FOLLOW_UP_SUGGESTIONS_PROMPT = """Based on this conversation, suggest 3 relevant follow-up questions the user might ask.

User asked: {query}

Response given: {response_preview}...

Generate 3 short, natural follow-up questions that would help the user explore further.
Return as a JSON array of strings.

Example format: ["What are the ticket prices?", "Are there similar events nearby?", "Can you tell me more about the venue?"]"""

# System prompt for follow-up suggestion generation providing question creation expertise
# Model: settings.primary_model
# Input tokens: ~50-100 (brief system context)
# Output tokens: Included in suggestions response above
# Cost per query: Included in suggestion generation cost above
# Used in: suggest_follow_ups_node() to set model role as helpful question generator
FOLLOW_UP_SUGGESTIONS_SYSTEM_PROMPT = """You are a helpful assistant that suggests relevant follow-up questions."""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import logging
from typing import TypedDict, List, Optional, Dict, Any
from datetime import datetime
import re
import json

from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from de_onderbuik_v3.ai.search.hybrid_search import HybridSearchService, SearchResult
from de_onderbuik_v3.ai.search.query_classifier import QueryClassifier, QueryTypeEnum, SearchStrategy
from de_onderbuik_v3.ai.context.assembler import ContextAssembler
from de_onderbuik_v3.core.config.settings import settings
import os
from dotenv import load_dotenv

# Ensure environment variables are loaded
load_dotenv()

logger = logging.getLogger(__name__)


class ConversationState(TypedDict):
    """
    State container for conversation processing.
    
    Tracks all data through the conversation pipeline:
    - Input: query, user_id, session_id
    - Context: search results, assembled context, history
    - Processing: query type, filters
    - Output: response, citations, suggestions
    - Metadata: timing, tokens, strategy
    """
    # Input
    query: str
    user_id: Optional[str]
    session_id: str
    
    # Context
    search_results: List[SearchResult]
    assembled_context: str
    conversation_history: List[Dict]
    
    # Processing
    query_type: str
    extracted_filters: Dict
    search_strategy: str
    
    # Output
    response: str
    response_chunks: List[str]  # For streaming accumulation
    citations: List[Dict]
    follow_up_suggestions: List[str]
    
    # Metadata
    processing_time_ms: int
    tokens_used: int
    error: Optional[str]


class ConversationGraph:
    """
    LangGraph-based conversation processing pipeline.
    
    This graph orchestrates:
    - Query classification and understanding
    - Hybrid search execution
    - Context assembly
    - Response generation with citations
    - Follow-up suggestion generation
    """
    
    def __init__(self):
        """Initialize conversation graph components."""
        self.query_classifier = QueryClassifier()
        self.search_service = HybridSearchService()
        self.context_assembler = ContextAssembler()
        
        # Import model configuration using the proper AIModelRegistry
        from de_onderbuik_v3.ai.config.models import AIModelRegistry, ModelCapability
        
        # Get model for conversation capability (THINKING)
        model_config = AIModelRegistry.get_model(ModelCapability.THINKING)
        
        # Get OpenRouter API key from environment
        self.api_key = os.getenv("OPENROUTER_API_KEY")
        if not self.api_key and settings and hasattr(settings, 'openrouter_api_key'):
            try:
                self.api_key = settings.openrouter_api_key.get_secret_value()
            except:
                pass
        
        if not self.api_key:
            raise ValueError("OPENROUTER_API_KEY not found in environment variables or settings")
        
        self.llm = ChatOpenAI(
            model=model_config.identifier,
            temperature=0.7,  # Good for conversation
            openai_api_key=self.api_key,
            base_url="https://openrouter.ai/api/v1",
            streaming=True  # Enable streaming
        )
        
        # Store model config for other methods
        self.model_config = model_config
        
        # Build the graph
        self.graph = self.build_graph()
        
        logger.info("💬 Initialized ConversationGraph")
    
    def build_graph(self) -> StateGraph:
        """
        Build conversation processing graph.
        
        Returns:
            Compiled StateGraph for conversation processing
            
        Graph flow:
            1. classify_query -> Understand query intent
            2. search (conditional) -> Execute hybrid search
            3. assemble_context -> Build optimal context
            4. generate_response -> Create response with citations
            5. extract_citations -> Extract and validate citations
            6. suggest_follow_ups -> Generate follow-up questions
        """
        workflow = StateGraph(ConversationState)
        
        # Add nodes
        workflow.add_node("classify_query", self.classify_query_node)
        workflow.add_node("search", self.search_node)
        workflow.add_node("assemble_context", self.assemble_context_node)
        workflow.add_node("generate_response", self.generate_response_node)
        workflow.add_node("extract_citations", self.extract_citations_node)
        workflow.add_node("suggest_follow_ups", self.suggest_follow_ups_node)
        
        # Define flow
        workflow.set_entry_point("classify_query")
        
        # Conditional edge based on query type
        workflow.add_conditional_edges(
            "classify_query",
            self.should_search,
            {
                "search": "search",
                "direct_response": "generate_response"
            }
        )
        
        # Linear flow for search path
        workflow.add_edge("search", "assemble_context")
        workflow.add_edge("assemble_context", "generate_response")
        
        # Linear flow for response processing
        workflow.add_edge("generate_response", "extract_citations")
        workflow.add_edge("extract_citations", "suggest_follow_ups")
        workflow.add_edge("suggest_follow_ups", END)
        
        return workflow.compile()
    
    def should_search(self, state: ConversationState) -> str:
        """
        Determine if search is needed based on query type.
        
        Args:
            state: Current conversation state
            
        Returns:
            Next node name ("search" or "direct_response")
        """
        query_type = state.get("query_type", "")
        
        # Simple greetings don't need search
        if query_type == QueryTypeEnum.GREETING:
            logger.debug("👋 Greeting detected - skipping search")
            return "direct_response"
        
        # Everything else benefits from context
        logger.debug(f"🔍 Query type '{query_type}' requires search")
        return "search"
    
    async def classify_query_node(self, state: ConversationState) -> ConversationState:
        """
        Classify query and extract intent.
        
        Args:
            state: Current state
            
        Returns:
            Updated state with query classification
        """
        start_time = datetime.now()
        logger.info(f"🎯 Classifying query: '{state['query'][:50]}...'")
        
        # Classify query
        query_classification = await self.query_classifier.classify_query(
            state["query"],
            state.get("conversation_history", [])
        )
        
        # Update state
        state["query_type"] = query_classification.type
        state["search_strategy"] = query_classification.search_strategy
        
        # Extract entities if needed
        if query_classification.requires_context:
            entities = self.query_classifier.extract_entities(state["query"])
            state["extracted_filters"] = entities
        else:
            state["extracted_filters"] = {}
        
        elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        logger.info(f"✅ Query classified as '{query_classification.type}' in {elapsed_ms}ms")
        
        return state
    
    async def search_node(self, state: ConversationState) -> ConversationState:
        """
        Execute hybrid search based on query and filters.
        
        Args:
            state: Current state
            
        Returns:
            Updated state with search results
        """
        start_time = datetime.now()
        logger.info(f"🔎 Executing {state.get('search_strategy', 'hybrid')} search")
        
        # Determine search parameters based on strategy
        strategy = state.get("search_strategy", SearchStrategy.BROAD)
        
        if strategy == SearchStrategy.PRECISE:
            top_k = 5  # Fewer but more targeted results
        elif strategy == SearchStrategy.NARROW:
            top_k = 8  # Moderate number for follow-ups
        else:  # BROAD
            top_k = 10  # More results for general queries
        
        # Execute search
        try:
            search_results = await self.search_service.search(
                query=state["query"],
                filters=state.get("extracted_filters"),
                top_k=top_k
            )
            
            state["search_results"] = search_results
            
            elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            logger.info(f"✅ Search completed in {elapsed_ms}ms, found {len(search_results)} results")
            
        except Exception as e:
            logger.error(f"❌ Search failed: {e}")
            state["search_results"] = []
            state["error"] = f"Search error: {str(e)}"
        
        return state
    
    async def assemble_context_node(self, state: ConversationState) -> ConversationState:
        """
        Assemble optimal context from search results.
        
        Args:
            state: Current state
            
        Returns:
            Updated state with assembled context
        """
        start_time = datetime.now()
        logger.info("📚 Assembling context from search results")
        
        try:
            assembled = await self.context_assembler.assemble_context(
                search_results=state.get("search_results", []),
                user_context=None,  # TODO: Load from user profile if available
                session_history=state.get("conversation_history", [])
            )
            
            state["assembled_context"] = assembled.content
            state["tokens_used"] = assembled.token_count
            
            elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            logger.info(f"✅ Context assembled in {elapsed_ms}ms: "
                       f"{assembled.token_count} tokens, {assembled.source_count} sources")
            
        except Exception as e:
            logger.error(f"❌ Context assembly failed: {e}")
            state["assembled_context"] = ""
            state["error"] = f"Context assembly error: {str(e)}"
        
        return state
    
    async def generate_response_node(self, state: ConversationState) -> ConversationState:
        """
        Generate contextual response with streaming support and state accumulation.
        
        This node:
        1. Generates response based on context
        2. Accumulates chunks for citation extraction
        3. Includes citation markers in the generated text
        
        Args:
            state: Current state
            
        Returns:
            Updated state with generated response
        """
        start_time = datetime.now()
        logger.info("💭 Generating response")
        
        # Prepare prompts based on query type
        query_type = state.get("query_type", "")
        
        if query_type == QueryTypeEnum.GREETING:
            system_prompt = GREETING_SYSTEM_PROMPT
            user_prompt = state["query"]
            
        else:
            system_prompt = CONVERSATION_SYSTEM_PROMPT
            user_prompt = CONVERSATION_USER_PROMPT.format(
                context=state.get("assembled_context", "No context available"),
                query=state["query"]
            )
        
        # Initialize response accumulation
        state["response_chunks"] = []
        full_response = ""
        
        try:
            # Generate response (streaming capability)
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt)
            ]
            
            # For now, get complete response (streaming happens at API layer)
            response = await self.llm.ainvoke(messages)
            full_response = response.content
            
            # Track token usage and costs
            if hasattr(response, 'response_metadata'):
                metadata = response.response_metadata
                if 'token_usage' in metadata:
                    usage = metadata['token_usage']
                    input_tokens = usage.get('prompt_tokens', 0)
                    output_tokens = usage.get('completion_tokens', 0)
                    total_tokens = usage.get('total_tokens', 0)
                    
                    # Calculate cost using AIModelRegistry
                    from de_onderbuik_v3.ai.config.models import AIModelRegistry, ModelCapability
                    cost = AIModelRegistry.estimate_cost(
                        ModelCapability.THINKING,  # Conversation uses THINKING capability
                        input_tokens=input_tokens,
                        output_tokens=output_tokens
                    )
                    
                    # Update state with token usage
                    state["tokens_used"] = total_tokens
                    
                    # Log with cost information for UI to parse
                    logger.info(
                        f"💰 LLM Response generated: {total_tokens} tokens "
                        f"(input: {input_tokens}, output: {output_tokens}), "
                        f"cost: ${cost:.6f}"
                    )
            
            # Store response
            state["response"] = full_response
            state["response_chunks"] = [full_response]  # For compatibility
            
            elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            logger.info(f"✅ Response generated in {elapsed_ms}ms: {len(full_response)} chars")
            
        except Exception as e:
            logger.error(f"❌ Response generation failed: {e}")
            state["response"] = "I apologize, but I encountered an error generating a response. Please try again."
            state["error"] = f"Response generation error: {str(e)}"
        
        return state
    
    async def extract_citations_node(self, state: ConversationState) -> ConversationState:
        """
        Extract and validate citations from the complete response.
        
        Implementation Note: This order-based citation mapping is functional but fragile.
        Future enhancement should embed unique source IDs directly in the context
        and prompt the LLM to cite these IDs for more robust citation tracking.
        
        Args:
            state: Current state
            
        Returns:
            Updated state with extracted citations
        """
        logger.info("📎 Extracting citations from response")
        
        # Find all [n] style citations in the response
        citation_pattern = r'\[(\d+)\]'
        response_text = state.get("response", "")
        citation_numbers = re.findall(citation_pattern, response_text)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_citations = []
        for num in citation_numbers:
            if num not in seen:
                seen.add(num)
                unique_citations.append(num)
        
        # Map to source contexts (order-based mapping)
        citations = []
        search_results = state.get("search_results", [])
        
        for citation_num in unique_citations:
            idx = int(citation_num) - 1  # Convert to 0-based index
            
            if 0 <= idx < len(search_results):
                result = search_results[idx]
                
                # Create citation entry
                citation = {
                    "number": citation_num,
                    "source_id": result.id,
                    "preview": result.content[:200] + "..." if len(result.content) > 200 else result.content,
                    "metadata": result.metadata,
                    "score": result.score
                }
                citations.append(citation)
        
        state["citations"] = citations
        
        if citations:
            logger.info(f"✅ Extracted {len(citations)} citations")
        else:
            logger.debug("📋 No citations found in response")
        
        return state
    
    async def suggest_follow_ups_node(self, state: ConversationState) -> ConversationState:
        """
        Generate contextual follow-up suggestions.
        
        Args:
            state: Current state
            
        Returns:
            Updated state with follow-up suggestions
        """
        logger.info("💡 Generating follow-up suggestions")
        
        # Skip for greetings or errors
        if state.get("query_type") == QueryTypeEnum.GREETING or state.get("error"):
            state["follow_up_suggestions"] = []
            return state
        
        prompt = FOLLOW_UP_SUGGESTIONS_PROMPT.format(
            query=state["query"],
            response_preview=state.get("response", "")[:500]
        )
        
        try:
            messages = [
                SystemMessage(content=FOLLOW_UP_SUGGESTIONS_SYSTEM_PROMPT),
                HumanMessage(content=prompt)
            ]
            
            # Create a separate LLM instance for follow-up suggestions with JSON format
            followup_llm = ChatOpenAI(
                model=self.model_config.identifier,
                temperature=0.8,  # Higher temp for variety
                openai_api_key=self.api_key,
                base_url="https://openrouter.ai/api/v1"
            )
            
            response = await followup_llm.ainvoke(messages)
            
            # Track token usage and costs for follow-up generation
            if hasattr(response, 'response_metadata'):
                metadata = response.response_metadata
                if 'token_usage' in metadata:
                    usage = metadata['token_usage']
                    input_tokens = usage.get('prompt_tokens', 0)
                    output_tokens = usage.get('completion_tokens', 0)
                    total_tokens = usage.get('total_tokens', 0)
                    
                    # Calculate cost
                    from de_onderbuik_v3.ai.config.models import AIModelRegistry, ModelCapability
                    cost = AIModelRegistry.estimate_cost(
                        ModelCapability.THINKING,  # Follow-up suggestions also use THINKING capability
                        input_tokens=input_tokens,
                        output_tokens=output_tokens
                    )
                    
                    # Add to existing token count
                    state["tokens_used"] = state.get("tokens_used", 0) + total_tokens
                    
                    # Log cost
                    logger.info(
                        f"💰 Follow-ups generated: {total_tokens} tokens, cost: ${cost:.6f}"
                    )
            
            # Parse suggestions
            suggestions_data = json.loads(response.content)
            
            # Extract array (handle both {"suggestions": [...]} and direct array)
            if isinstance(suggestions_data, dict):
                suggestions = suggestions_data.get("suggestions", [])
            else:
                suggestions = suggestions_data
            
            # Validate and limit to 3
            state["follow_up_suggestions"] = suggestions[:3] if isinstance(suggestions, list) else []
            
            logger.info(f"✅ Generated {len(state['follow_up_suggestions'])} follow-up suggestions")
            
        except Exception as e:
            logger.error(f"❌ Failed to generate follow-up suggestions: {e}")
            state["follow_up_suggestions"] = []
        
        return state
    
    async def process(self, 
                     query: str,
                     session_id: str,
                     user_id: Optional[str] = None,
                     conversation_history: Optional[List[Dict]] = None) -> ConversationState:
        """
        Process a conversation query through the graph.
        
        Args:
            query: User's query
            session_id: Session identifier
            user_id: Optional user identifier
            conversation_history: Previous conversation messages
            
        Returns:
            Final conversation state with response
        """
        start_time = datetime.now()
        
        # Initialize state
        initial_state = ConversationState(
            query=query,
            session_id=session_id,
            user_id=user_id,
            conversation_history=conversation_history or [],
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
        
        # Process through graph
        try:
            final_state = await self.graph.ainvoke(initial_state)
            
            # Calculate total processing time
            elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            final_state["processing_time_ms"] = elapsed_ms
            
            logger.info(f"✅ Conversation processed in {elapsed_ms}ms")
            
            return final_state
            
        except Exception as e:
            logger.error(f"❌ Conversation processing failed: {e}")
            initial_state["error"] = str(e)
            initial_state["response"] = "I apologize, but I encountered an error processing your request. Please try again."
            return initial_state
