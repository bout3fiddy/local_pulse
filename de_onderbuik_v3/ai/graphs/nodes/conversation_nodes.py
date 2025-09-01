"""
Conversation-specific nodes for LangGraph.

This module provides specialized nodes for:
- Conversation state management
- Response streaming
- Citation handling
- Follow-up generation
"""

# ============================================================================
# PROMPTS
# ============================================================================

# Clarification prompt for handling user requests to clarify previous responses
# Model: settings.primary_model
# Input tokens: ~400-800 (prompt + previous response + clarification request)
# Output tokens: ~200-500 (detailed clarification)
# Cost per query: ~$0.0008-0.002 (moderate cost for clarification)
# Used in: handle_clarification_node() for explaining previous responses
CLARIFICATION_PROMPT = """The user is asking for clarification about this previous response:

Previous response: {previous_response}

User's clarification request: {query}

Provide a clear, helpful clarification that:
1. Addresses their specific confusion
2. Rephrases the information more clearly
3. Adds helpful examples if appropriate
4. Remains conversational and friendly"""

# Conversation summary prompt for creating concise conversation overviews
# Model: settings.primary_model
# Input tokens: ~300-600 (prompt + conversation text)
# Output tokens: ~50-150 (2-3 sentence summary)
# Cost per query: ~$0.0003-0.0008 (lightweight summarization)
# Used in: generate_summary_node() for long conversation summarization
CONVERSATION_SUMMARY_PROMPT = """Summarize this conversation in 2-3 sentences, focusing on:
- What the user is looking for
- Key information discussed
- Any decisions or preferences expressed

Conversation:
{conversation_text}

Summary:"""

# Relevance check prompt for determining if context matches query intent
# Model: settings.primary_model
# Input tokens: ~200-400 (prompt + query + context preview)
# Output tokens: ~50-100 (JSON relevance assessment)
# Cost per query: ~$0.0002-0.0005 (lightweight relevance checking)
# Used in: check_context_relevance_node() for context quality validation
RELEVANCE_CHECK_PROMPT = """Determine if this context contains relevant information for answering the query.

Query: {query}

Context: {context_preview}

Return JSON: {{"relevant": true/false, "confidence": 0.0-1.0, "reason": "brief explanation"}}"""

# System prompt for relevance checking providing information assessment expertise
# Model: settings.primary_model
# Input tokens: ~50-100 (brief system context)
# Output tokens: Included in relevance check response above
# Cost per query: Included in relevance checking cost above
# Used in: check_context_relevance_node() to set model role as relevance expert
RELEVANCE_CHECK_SYSTEM_PROMPT = """You are an expert at determining information relevance."""

# System prompt for clarification requests providing helpful explanation expertise
# Model: settings.primary_model
# Input tokens: ~50-100 (brief system context)
# Output tokens: Included in clarification response above
# Cost per query: Included in clarification cost above
# Used in: handle_clarification_node() to set model role as clarification expert
CLARIFICATION_SYSTEM_PROMPT = """You are a helpful assistant providing clarifications."""

# System prompt for conversation summarization providing concise summary expertise
# Model: settings.primary_model
# Input tokens: ~50-100 (brief system context)
# Output tokens: Included in summary response above
# Cost per query: Included in summarization cost above
# Used in: generate_summary_node() to set model role as conversation summarizer
SUMMARY_SYSTEM_PROMPT = """You are a concise conversation summarizer."""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import logging
from typing import Dict, List, Optional, Any
from datetime import datetime
import json
import re

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from de_onderbuik_v3.core.config.settings import settings

logger = logging.getLogger(__name__)


class ConversationNodes:
    """
    Collection of conversation-specific nodes.
    
    These nodes handle specialized conversation tasks
    that extend the main conversation graph.
    """
    
    def __init__(self):
        """Initialize conversation nodes with required services."""
        # Import model configuration
        from de_onderbuik_v3.ai.config.models import AIModelRegistry
        import os
        
        from de_onderbuik_v3.ai.config.models import get_model_config_for_task
        model_config = get_model_config_for_task("conversation")
        
        self.llm = ChatOpenAI(
            model=model_config["model"],
            temperature=model_config.get("temperature", 0.7),
            openai_api_key=settings.openrouter_api_key.get_secret_value() if settings else os.getenv("OPENROUTER_API_KEY"),
            base_url="https://openrouter.ai/api/v1"
        )
        
        logger.info("🔧 Initialized ConversationNodes")
    
    async def handle_clarification_node(self, state: Dict) -> Dict:
        """
        Handle clarification requests from users.
        
        Args:
            state: Current conversation state
            
        Returns:
            Updated state with clarification response
        """
        logger.info("❓ Handling clarification request")
        
        # Get previous response that needs clarification
        previous_response = ""
        if state.get("conversation_history"):
            for msg in reversed(state["conversation_history"]):
                if msg.get("role") == "assistant":
                    previous_response = msg.get("content", "")
                    break
        
        if not previous_response:
            state["response"] = "I don't have a previous response to clarify. Could you please rephrase your question?"
            return state
        
        prompt = CLARIFICATION_PROMPT.format(
            previous_response=previous_response[:500],
            query=state["query"]
        )
        
        messages = [
            SystemMessage(content=CLARIFICATION_SYSTEM_PROMPT),
            HumanMessage(content=prompt)
        ]
        
        try:
            response = await self.llm.ainvoke(messages)
            state["response"] = response.content
            
        except Exception as e:
            logger.error(f"❌ Clarification generation failed: {e}")
            state["response"] = "I apologize, but I'm having trouble clarifying that. Could you please ask your question in a different way?"
        
        return state
    
    async def enrich_with_preferences_node(self, state: Dict) -> Dict:
        """
        Enrich response with user preferences if available.
        
        Args:
            state: Current conversation state
            
        Returns:
            State with preference-enriched response
        """
        user_id = state.get("user_id")
        if not user_id:
            return state  # No user, no preferences
        
        logger.info(f"🎯 Enriching response with preferences for user {user_id}")
        
        # TODO: Load actual user preferences from database
        # For now, this is a placeholder
        user_preferences = {
            "favorite_genres": ["techno", "house"],
            "preferred_venues": ["Paradiso", "Melkweg"],
            "budget_range": "€10-50",
            "preferred_days": ["Friday", "Saturday"]
        }
        
        if user_preferences and state.get("response"):
            # Add personalization note
            personalization = "\n\n💡 Based on your preferences: "
            notes = []
            
            # Check if response mentions user's interests
            response_lower = state["response"].lower()
            
            for genre in user_preferences.get("favorite_genres", []):
                if genre.lower() in response_lower:
                    notes.append(f"This matches your interest in {genre}")
                    break
            
            for venue in user_preferences.get("preferred_venues", []):
                if venue.lower() in response_lower:
                    notes.append(f"This is at {venue}, one of your preferred venues")
                    break
            
            if notes:
                state["response"] += personalization + ". ".join(notes) + "."
        
        return state
    
    async def format_response_node(self, state: Dict) -> Dict:
        """
        Format response for better readability.
        
        Args:
            state: Current conversation state
            
        Returns:
            State with formatted response
        """
        response = state.get("response", "")
        
        if not response:
            return state
        
        logger.debug("📝 Formatting response for readability")
        
        # Add spacing around lists
        response = re.sub(r'(\d+\.)', r'\n\1', response)
        response = re.sub(r'([•\-\*])', r'\n\1', response)
        
        # Ensure proper spacing around sections
        response = re.sub(r'\n{3,}', '\n\n', response)  # Remove excessive newlines
        response = response.strip()
        
        # Add emoji indicators for different sections
        if "venue" in response.lower():
            response = response.replace("Venue:", "📍 Venue:")
        if "date" in response.lower() or "when" in response.lower():
            response = response.replace("Date:", "📅 Date:")
            response = response.replace("When:", "📅 When:")
        if "price" in response.lower() or "cost" in response.lower():
            response = response.replace("Price:", "💰 Price:")
            response = response.replace("Cost:", "💰 Cost:")
        
        state["response"] = response
        
        return state
    
    async def validate_citations_node(self, state: Dict) -> Dict:
        """
        Validate and clean up citations.
        
        Args:
            state: Current conversation state
            
        Returns:
            State with validated citations
        """
        citations = state.get("citations", [])
        response = state.get("response", "")
        
        if not citations or not response:
            return state
        
        logger.debug("✅ Validating citations")
        
        # Find all citation numbers actually used in response
        used_citations = set(re.findall(r'\[(\d+)\]', response))
        
        # Filter citations to only those actually used
        validated_citations = [
            c for c in citations
            if c.get("number") in used_citations
        ]
        
        # Sort by first appearance in response
        def get_position(citation):
            num = citation.get("number", "0")
            match = re.search(rf'\[{num}\]', response)
            return match.start() if match else float('inf')
        
        validated_citations.sort(key=get_position)
        
        state["citations"] = validated_citations
        
        logger.debug(f"📋 Validated {len(validated_citations)} citations")
        
        return state
    
    async def generate_summary_node(self, state: Dict) -> Dict:
        """
        Generate conversation summary for long conversations.
        
        Args:
            state: Current conversation state
            
        Returns:
            State with conversation summary
        """
        history = state.get("conversation_history", [])
        
        # Only summarize if conversation is getting long
        if len(history) < 10:
            return state
        
        logger.info("📝 Generating conversation summary")
        
        # Format recent conversation
        conversation_text = []
        for msg in history[-10:]:  # Last 5 exchanges
            role = msg.get("role", "unknown")
            content = msg.get("content", "")[:200]  # Truncate long messages
            conversation_text.append(f"{role}: {content}")
        
        prompt = CONVERSATION_SUMMARY_PROMPT.format(
            conversation_text=chr(10).join(conversation_text)
        )
        
        messages = [
            SystemMessage(content=SUMMARY_SYSTEM_PROMPT),
            HumanMessage(content=prompt)
        ]
        
        try:
            response = await self.llm.ainvoke(messages, temperature=0.3)
            state["conversation_summary"] = response.content
            
            logger.info("✅ Generated conversation summary")
            
        except Exception as e:
            logger.error(f"❌ Summary generation failed: {e}")
        
        return state
    
    async def check_context_relevance_node(self, state: Dict) -> Dict:
        """
        Check if assembled context is relevant to query.
        
        Args:
            state: Current conversation state
            
        Returns:
            State with relevance check result
        """
        query = state.get("query", "")
        context = state.get("assembled_context", "")
        
        if not query or not context:
            state["context_relevant"] = False
            return state
        
        logger.debug("🎯 Checking context relevance")
        
        prompt = RELEVANCE_CHECK_PROMPT.format(
            query=query,
            context_preview=context[:1000]
        )
        
        messages = [
            SystemMessage(content=RELEVANCE_CHECK_SYSTEM_PROMPT),
            HumanMessage(content=prompt)
        ]
        
        try:
            response = await self.llm.ainvoke(
                messages,
                temperature=0.1,
                response_format={"type": "json_object"}
            )
            
            relevance_data = json.loads(response.content)
            state["context_relevant"] = relevance_data.get("relevant", True)
            state["relevance_confidence"] = relevance_data.get("confidence", 0.5)
            
            if not state["context_relevant"]:
                logger.warning(f"⚠️ Low context relevance: {relevance_data.get('reason', 'Unknown')}")
            
        except Exception as e:
            logger.error(f"❌ Relevance check failed: {e}")
            state["context_relevant"] = True  # Assume relevant on error
        
        return state
