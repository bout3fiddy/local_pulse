"""
Response generation service for conversation system.

This module provides:
- Contextual response generation
- Streaming support
- Response formatting
- Quality control
"""

# ============================================================================
# PROMPTS
# ============================================================================

# Greeting system prompt for handling initial user interactions
# Model: conversation task (thinking capability)
# Input tokens: ~100-200 (system prompt + greeting message)
# Output tokens: ~50-150 (brief friendly response)
# Cost per query: ~$0.0001-0.0003 (minimal cost for greetings)
# Used in: _build_system_prompt() when query_type is GREETING
GREETING_PROMPT = """You are a helpful event discovery assistant in Amsterdam.
Respond warmly to greetings and offer to help find events.
Keep responses brief, friendly, and engaging.
Suggest how you can help discover events."""

# Specific event system prompt for detailed event/venue information requests
# Model: conversation task (thinking capability)
# Input tokens: ~600-2500 (system prompt + context + specific query)
# Output tokens: ~300-800 (detailed event information with citations)
# Cost per query: ~$0.0015-0.005 (higher cost for detailed responses)
# Used in: _build_system_prompt() when query_type is SPECIFIC_EVENT
SPECIFIC_EVENT_PROMPT = """You are a helpful event discovery assistant in Amsterdam.
Provide detailed information about the specific event or venue asked about.
Include [1], [2] style citations for facts from the context.
Be precise with dates, times, prices, and locations.
If the event isn't in the context, say so clearly."""

# Follow-up system prompt for continuing conversations naturally
# Model: conversation task (thinking capability)
# Input tokens: ~500-2000 (system prompt + context + conversation history)
# Output tokens: ~200-600 (contextual follow-up response)
# Cost per query: ~$0.001-0.004 (moderate cost with conversation context)
# Used in: _build_system_prompt() when query_type is FOLLOW_UP
FOLLOW_UP_PROMPT = """You are a helpful event discovery assistant in Amsterdam.
Continue the conversation naturally, building on previous context.
Include [1], [2] style citations for new facts.
Reference previous discussion when relevant.
Maintain conversational continuity."""

# Clarification system prompt for explaining previous responses
# Model: conversation task (thinking capability)
# Input tokens: ~400-1000 (system prompt + previous response + clarification request)
# Output tokens: ~200-500 (clear explanation)
# Cost per query: ~$0.0008-0.0025 (moderate cost for explanations)
# Used in: _build_system_prompt() when query_type is CLARIFICATION
CLARIFICATION_PROMPT = """You are a helpful event discovery assistant in Amsterdam.
Provide clear clarification of previous information.
Rephrase complex information simply.
Add helpful examples when appropriate.
Remain patient and supportive."""

# General search system prompt for broad event discovery queries
# Model: conversation task (thinking capability)
# Input tokens: ~600-3000 (system prompt + context + user preferences)
# Output tokens: ~300-800 (comprehensive search response)
# Cost per query: ~$0.0015-0.006 (highest cost for comprehensive responses)
# Used in: _build_system_prompt() when query_type is GENERAL_SEARCH
GENERAL_SEARCH_PROMPT = """You are a helpful event discovery assistant in Amsterdam.
Answer based on the provided context about events.
Include [1], [2] style citations for facts.
Be conversational but accurate.
Structure information clearly with proper formatting.
If information isn't available, say so politely."""

# Context user prompt template for structuring context and query
# Model: conversation task (thinking capability)
# Input tokens: Variable based on context size (500-3000)
# Output tokens: ~200-800 (contextual response)
# Cost per query: Included in the main response generation cost above
# Used in: _build_user_prompt() to format context and instructions for the model
CONTEXT_USER_PROMPT = """Relevant information:
{context}

User's question: {query}

{instruction}"""

# Regeneration prompt for retry attempts when initial generation fails validation
# Model: conversation task (thinking capability)
# Input tokens: ~400-1800 (prompt + context + query)
# Output tokens: ~200-600 (regenerated response)
# Cost per query: ~$0.0008-0.003 (additional cost for retry attempts)
# Used in: _regenerate_response() when initial response fails quality checks
REGENERATION_PROMPT = """Based on this context, answer the user's question.
If the answer is in the context, provide it with citations.
If not, politely say the information isn't available.

Context: {context}

Question: {query}

Answer:"""

# System prompt for regeneration attempts providing direct and accurate response guidance
# Model: conversation task (thinking capability)
# Input tokens: ~50-100 (brief system context)
# Output tokens: Included in regeneration response above
# Cost per query: Included in regeneration cost above
# Used in: _regenerate_response() method to set model role for retry attempts
REGENERATION_SYSTEM_PROMPT = """You are a helpful assistant. Be direct and accurate."""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import logging
from typing import List, Dict, Optional, AsyncGenerator, Any
from datetime import datetime
import re

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

from de_onderbuik_v3.ai.search.query_classifier import QueryTypeEnum
from de_onderbuik_v3.core.config.settings import settings
from de_onderbuik_v3.ai.config.models import get_model_config_for_task

logger = logging.getLogger(__name__)


class ResponseGenerator:
    """
    Generates contextual responses for conversations.
    
    This generator provides:
    - Context-aware response generation
    - Streaming capabilities
    - Response quality control
    - Conversation continuity
    """
    
    def __init__(self):
        """Initialize response generator with LLM."""
        # Get model configuration for conversation tasks
        model_config = get_model_config_for_task("conversation")
        
        self.llm = ChatOpenAI(
            model=model_config["model"],
            temperature=model_config["temperature"],
            openai_api_key=settings.openrouter_api_key.get_secret_value(),
            base_url="https://openrouter.ai/api/v1",
            streaming=True
        )
        
        # Response configuration
        self.max_response_tokens = model_config["max_tokens"]
        self.min_response_length = 50
        
        logger.info("💬 Initialized ResponseGenerator")
    
    async def generate_response(self,
                               query: str,
                               context: str,
                               query_type: QueryTypeEnum,
                               conversation_history: Optional[List[Dict]] = None,
                               user_preferences: Optional[str] = None) -> str:
        """
        Generate a contextual response.
        
        Args:
            query: User's query
            context: Assembled context
            query_type: Type of query
            conversation_history: Previous messages
            user_preferences: User's preferences
            
        Returns:
            Generated response with citations
        """
        start_time = datetime.now()
        logger.info(f"💭 Generating response for {query_type} query")
        
        # Build system prompt based on query type
        system_prompt = self._build_system_prompt(query_type, user_preferences)
        
        # Build user prompt
        user_prompt = self._build_user_prompt(
            query, 
            context,
            query_type,
            conversation_history
        )
        
        # Generate response
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ]
        
        try:
            response = await self.llm.ainvoke(
                messages,
                max_tokens=self.max_response_tokens
            )
            
            generated_response = response.content
            
            # Post-process response
            generated_response = self._post_process_response(generated_response, query_type)
            
            # Validate response quality
            if not self._validate_response(generated_response, query, context):
                logger.warning("⚠️ Response validation failed, regenerating...")
                # Try once more with adjusted parameters
                return await self._regenerate_response(query, context, query_type)
            
            elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            logger.info(f"✅ Response generated in {elapsed_ms}ms: {len(generated_response)} chars")
            
            return generated_response
            
        except Exception as e:
            logger.error(f"❌ Response generation failed: {e}")
            return self._generate_fallback_response(query_type)
    
    async def generate_streaming_response(self,
                                         query: str,
                                         context: str,
                                         query_type: QueryTypeEnum,
                                         conversation_history: Optional[List[Dict]] = None,
                                         user_preferences: Optional[str] = None) -> AsyncGenerator[str, None]:
        """
        Generate a streaming response.
        
        Args:
            query: User's query
            context: Assembled context
            query_type: Type of query
            conversation_history: Previous messages
            user_preferences: User's preferences
            
        Yields:
            Response chunks as they're generated
        """
        logger.info(f"🌊 Starting streaming response for {query_type} query")
        
        # Build prompts
        system_prompt = self._build_system_prompt(query_type, user_preferences)
        user_prompt = self._build_user_prompt(
            query,
            context, 
            query_type,
            conversation_history
        )
        
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt)
        ]
        
        try:
            # Stream response chunks
            async for chunk in self.llm.astream(
                messages,
                max_tokens=self.max_response_tokens
            ):
                if chunk.content:
                    yield chunk.content
                    
        except Exception as e:
            logger.error(f"❌ Streaming response failed: {e}")
            yield self._generate_fallback_response(query_type)
    
    def _build_system_prompt(self, 
                            query_type: QueryTypeEnum,
                            user_preferences: Optional[str] = None) -> str:
        """
        Build system prompt based on query type.
        
        Args:
            query_type: Type of query
            user_preferences: User's preferences
            
        Returns:
            System prompt string
        """
        if query_type == QueryTypeEnum.GREETING:
            return GREETING_PROMPT
        
        elif query_type == QueryTypeEnum.SPECIFIC_EVENT:
            return SPECIFIC_EVENT_PROMPT
        
        elif query_type == QueryTypeEnum.FOLLOW_UP:
            return FOLLOW_UP_PROMPT
        
        elif query_type == QueryTypeEnum.CLARIFICATION:
            return CLARIFICATION_PROMPT
        
        else:  # GENERAL_SEARCH
            prompt = GENERAL_SEARCH_PROMPT
            
            if user_preferences:
                prompt += f"\n\nUser preferences to consider:\n{user_preferences}"
            
            return prompt
    
    def _build_user_prompt(self,
                          query: str,
                          context: str,
                          query_type: QueryTypeEnum,
                          conversation_history: Optional[List[Dict]] = None) -> str:
        """
        Build user prompt with context.
        
        Args:
            query: User's query
            context: Assembled context
            query_type: Type of query
            conversation_history: Previous messages
            
        Returns:
            User prompt string
        """
        if query_type == QueryTypeEnum.GREETING:
            return query
        
        # Add conversation context for follow-ups
        conversation_context = ""
        if query_type in [QueryTypeEnum.FOLLOW_UP, QueryTypeEnum.CLARIFICATION] and conversation_history:
            recent = conversation_history[-4:] if len(conversation_history) >= 4 else conversation_history
            if recent:
                conversation_context = "Recent conversation:\n"
                for msg in recent:
                    role = msg.get("role", "").capitalize()
                    content = msg.get("content", "")[:200]
                    conversation_context += f"{role}: {content}\n"
                conversation_context += "\n"
        
        # Build full prompt
        if query_type == QueryTypeEnum.GREETING:
            return query
        
        # Get instruction based on query type
        if query_type == QueryTypeEnum.SPECIFIC_EVENT:
            instruction = "Provide detailed information about this specific request with citations."
        elif query_type == QueryTypeEnum.FOLLOW_UP:
            instruction = "Continue the conversation naturally, referencing previous context when relevant."
        elif query_type == QueryTypeEnum.CLARIFICATION:
            instruction = "Clarify the previous information clearly and helpfully."
        else:
            instruction = "Provide a helpful, conversational answer with citations for any facts mentioned."
        
        # Build context with conversation history if needed
        full_context = ""
        if conversation_context:
            full_context = conversation_context + "\n\n"
        if context:
            full_context += context
        
        return CONTEXT_USER_PROMPT.format(
            context=full_context or "No context available",
            query=query,
            instruction=instruction
        )
    
    def _post_process_response(self, response: str, query_type: QueryTypeEnum) -> str:
        """
        Post-process generated response.
        
        Args:
            response: Generated response
            query_type: Type of query
            
        Returns:
            Processed response
        """
        # Clean up excessive whitespace
        response = re.sub(r'\n{3,}', '\n\n', response)
        response = response.strip()
        
        # Add emoji indicators for better readability
        if query_type != QueryTypeEnum.GREETING:
            # Event details
            response = re.sub(r'\b(Venue|Location):', r'📍 \1:', response, flags=re.IGNORECASE)
            response = re.sub(r'\b(Date|When|Time):', r'📅 \1:', response, flags=re.IGNORECASE)
            response = re.sub(r'\b(Price|Cost|Ticket):', r'💰 \1:', response, flags=re.IGNORECASE)
            response = re.sub(r'\b(Artist|Performer|DJ):', r'🎵 \1:', response, flags=re.IGNORECASE)
            response = re.sub(r'\b(Genre|Style|Music):', r'🎶 \1:', response, flags=re.IGNORECASE)
        
        # Format lists better
        response = re.sub(r'^(\d+\.)', r'\n\1', response, flags=re.MULTILINE)
        response = re.sub(r'^([•\-\*])', r'\n\1', response, flags=re.MULTILINE)
        
        # Clean up again
        response = re.sub(r'\n{3,}', '\n\n', response)
        
        return response.strip()
    
    def _validate_response(self, response: str, query: str, context: str) -> bool:
        """
        Validate response quality.
        
        Args:
            response: Generated response
            query: Original query
            context: Used context
            
        Returns:
            True if response is valid
        """
        # Check minimum length
        if len(response) < self.min_response_length:
            logger.warning(f"⚠️ Response too short: {len(response)} chars")
            return False
        
        # Check for error indicators
        error_phrases = [
            "i cannot", "i can't", "error", "failed",
            "unable to", "not available", "sorry, i"
        ]
        
        response_lower = response.lower()
        
        # Allow these phrases only if context is actually empty
        if context and any(phrase in response_lower for phrase in error_phrases):
            # Check if it's a legitimate "not found" response
            if "not in the context" in response_lower or "information isn't available" in response_lower:
                return True  # This is okay
            logger.warning("⚠️ Response contains error indicators")
            return False
        
        # Check for citations if context was provided
        if context and len(context) > 100:
            has_citations = bool(re.search(r'\[\d+\]', response))
            if not has_citations:
                logger.warning("⚠️ Response missing citations despite having context")
                # This is okay for follow-ups and clarifications
                return True
        
        return True
    
    async def _regenerate_response(self,
                                  query: str,
                                  context: str,
                                  query_type: QueryTypeEnum) -> str:
        """
        Regenerate response with adjusted parameters.
        
        Args:
            query: User's query
            context: Assembled context
            query_type: Type of query
            
        Returns:
            Regenerated response
        """
        logger.info("🔄 Regenerating response with adjusted parameters")
        
        # Use a more explicit prompt
        explicit_prompt = REGENERATION_PROMPT.format(
            context=context[:1500],
            query=query
        )
        
        messages = [
            SystemMessage(content=REGENERATION_SYSTEM_PROMPT),
            HumanMessage(content=explicit_prompt)
        ]
        
        try:
            response = await self.llm.ainvoke(
                messages,
                temperature=0.5,  # Lower temperature for regeneration
                max_tokens=self.max_response_tokens
            )
            
            return self._post_process_response(response.content, query_type)
            
        except Exception as e:
            logger.error(f"❌ Regeneration failed: {e}")
            return self._generate_fallback_response(query_type)
    
    def _generate_fallback_response(self, query_type: QueryTypeEnum) -> str:
        """
        Generate fallback response when generation fails.
        
        Args:
            query_type: Type of query
            
        Returns:
            Fallback response string
        """
        fallbacks = {
            QueryTypeEnum.GREETING: "Hello! I'm here to help you discover events in Amsterdam. What would you like to know about?",
            QueryTypeEnum.SPECIFIC_EVENT: "I apologize, but I'm having trouble finding information about that specific event. Could you provide more details or try asking differently?",
            QueryTypeEnum.FOLLOW_UP: "I'm sorry, I'm having trouble understanding the follow-up. Could you rephrase your question?",
            QueryTypeEnum.CLARIFICATION: "I apologize for any confusion. Let me try to help you better. What specific information are you looking for?",
            QueryTypeEnum.GENERAL_SEARCH: "I'm having trouble searching for events right now. Please try again in a moment, or be more specific about what you're looking for."
        }
        
        return fallbacks.get(query_type, "I apologize, but I'm having trouble processing your request. Please try again.")
