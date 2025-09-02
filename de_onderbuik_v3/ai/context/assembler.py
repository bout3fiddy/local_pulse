"""
Context assembly for conversation system.

This module intelligently assembles contexts while:
- Managing token budgets
- Prioritizing relevant information
- Compressing when necessary
- Maintaining conversation continuity
"""

# ============================================================================
# PROMPTS
# ============================================================================

# Context compression prompt for reducing large contexts to fit token budgets
# Model: thinking task (thinking capability)
# Input tokens: ~100-500 (prompt + text sample)
# Output tokens: Limited by max_words parameter (typically 200-800)
# Cost per query: ~$0.0001-0.0005 (varies by text length)
# Used in: compress_text() method for intelligent text summarization
CONTEXT_COMPRESSION_PROMPT = """Summarize this content concisely.
{preserve_instructions}
Maximum {max_words} words.

Content: {text}

Summary:"""

# Instructions for preserving event-specific information during compression
# Used as preserve_instructions parameter in CONTEXT_COMPRESSION_PROMPT
# Ensures critical event details are retained during summarization
EVENT_PRESERVE_INSTRUCTIONS = """
Preserve these key facts:
- Event names and titles
- Dates and times
- Venue names and locations
- Prices and ticket information
- Artist/performer names
- Genre or event type
"""

# Instructions for preserving user preference information during compression
# Used as preserve_instructions parameter in CONTEXT_COMPRESSION_PROMPT
# Ensures user context and preferences are retained during summarization
PREFERENCES_PRESERVE_INSTRUCTIONS = """
Preserve these key facts:
- User preferences and interests
- Favorite genres or artists
- Location preferences
- Budget constraints
- Past choices or feedback
"""

# Generic instructions for preserving important information during compression
# Used as fallback preserve_instructions when content type is unknown
# Provides general guidance for maintaining key facts and relationships
GENERAL_PRESERVE_INSTRUCTIONS = """
Preserve the most important facts and relationships.
"""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import logging
from typing import List, Dict, Optional, Tuple, Any
from dataclasses import dataclass
from datetime import datetime

import tiktoken
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from de_onderbuik_v3.ai.search.hybrid_search import SearchResult
from de_onderbuik_v3.core.config.settings import get_settings
from de_onderbuik_v3.ai.config.models import get_model_config_for_task

logger = logging.getLogger(__name__)


@dataclass
class AssembledContext:
    """
    Container for assembled context with metadata.
    
    Attributes:
        content: The assembled context string
        token_count: Total tokens in the context
        source_count: Number of sources included
        compressed: Whether compression was applied
        components: List of (type, content) tuples for debugging
    """
    content: str
    token_count: int
    source_count: int
    compressed: bool
    components: List[Tuple[str, str]] = None


class ContextAssembler:
    """
    Assembles optimal context for LLM consumption.
    
    This assembler:
    - Prioritizes information by relevance
    - Manages token budgets efficiently
    - Compresses intelligently when needed
    - Preserves key facts and relationships
    """
    
    def __init__(self):
        """Initialize context assembler with token management."""
        self.max_context_tokens = 3200  # 40% of 8k window
        self.tokenizer = tiktoken.get_encoding("cl100k_base")
        
        # Get settings instance
        settings = get_settings()
        
        self.llm = ChatOpenAI(
            model=get_model_config_for_task("thinking")["model"],
            temperature=0.3,
            openai_api_key=settings.openrouter_api_key.get_secret_value(),
            base_url="https://openrouter.ai/api/v1"
        )
        
        logger.info(f"📚 Initialized ContextAssembler with {self.max_context_tokens} token budget")
    
    async def assemble_context(self,
                              search_results: List[SearchResult],
                              user_context: Optional[str] = None,
                              session_history: Optional[List[Dict]] = None) -> AssembledContext:
        """
        Build optimal context for LLM.
        
        Args:
            search_results: Retrieved search results
            user_context: User preferences/profile if available
            session_history: Recent conversation history
            
        Returns:
            Assembled context with metadata
            
        Priority order:
            1. User preferences (max 10% of budget)
            2. Recent conversation (max 20% of budget)
            3. Retrieved contexts (remaining budget)
        """
        start_time = datetime.now()
        logger.info(f"🔧 Assembling context from {len(search_results)} results")
        
        components = []
        token_budget = self.max_context_tokens
        was_compressed = False
        
        # 1. User preferences (if exists)
        if user_context:
            user_tokens = self.count_tokens(user_context)
            max_user_tokens = int(self.max_context_tokens * 0.1)
            
            if user_tokens <= max_user_tokens:
                components.append(("user", user_context))
                token_budget -= user_tokens
                logger.debug(f"✅ Added user context: {user_tokens} tokens")
            else:
                # Compress user context if too large
                compressed_user = await self.compress_text(
                    user_context,
                    max_user_tokens,
                    preserve_type="preferences"
                )
                components.append(("user", compressed_user))
                token_budget -= self.count_tokens(compressed_user)
                was_compressed = True
                logger.debug(f"🗜️ Compressed user context to fit budget")
        
        # 2. Recent conversation (sliding window)
        if session_history:
            max_history_tokens = int(self.max_context_tokens * 0.2)
            history_context = self.compress_history(session_history, max_history_tokens)
            
            if history_context:
                history_tokens = self.count_tokens(history_context)
                components.append(("history", history_context))
                token_budget -= history_tokens
                logger.debug(f"✅ Added conversation history: {history_tokens} tokens")
        
        # 3. Retrieved contexts (most relevant)
        context_items = []
        items_added = 0
        
        for result in search_results:
            context_tokens = self.count_tokens(result.content)
            
            if context_tokens > token_budget and not context_items:
                # If first item is too large, compress it
                compressed = await self.compress_text(
                    result.content,
                    token_budget,
                    preserve_type="event"
                )
                context_items.append(compressed)
                was_compressed = True
                items_added += 1
                logger.debug(f"🗜️ Compressed large context item to fit remaining budget")
                break
                
            elif context_tokens <= token_budget:
                context_items.append(result.content)
                token_budget -= context_tokens
                items_added += 1
                
            else:
                # No more room
                logger.debug(f"⚠️ Stopped adding contexts - budget exhausted after {items_added} items")
                break
        
        if context_items:
            components.append(("retrieved", "\n\n---\n\n".join(context_items)))
            logger.debug(f"✅ Added {items_added} retrieved contexts")
        
        # Assemble final context
        assembled = self.format_context(components)
        final_tokens = self.count_tokens(assembled)
        
        elapsed_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        logger.info(f"✅ Context assembled in {elapsed_ms}ms: "
                   f"{final_tokens} tokens, {items_added} sources, "
                   f"compressed={was_compressed}")
        
        return AssembledContext(
            content=assembled,
            token_count=final_tokens,
            source_count=items_added,
            compressed=was_compressed,
            components=components
        )
    
    def compress_history(self, session_history: List[Dict], max_tokens: int) -> str:
        """
        Compress conversation history to fit token budget.
        
        Args:
            session_history: List of conversation messages
            max_tokens: Maximum tokens allowed
            
        Returns:
            Compressed history summary or empty string
            
        Strategy:
            1. Take last 4 user/assistant exchanges (8 messages total)
            2. Format as condensed conversation summary
            3. Preserve key topics and decisions
            4. Return empty string if no meaningful history
        """
        if not session_history or len(session_history) < 2:
            return ""
        
        # Take last 8 messages (4 exchanges)
        recent_messages = session_history[-8:] if len(session_history) >= 8 else session_history
        
        # Format as concise summary
        summary_parts = []
        
        for i in range(0, len(recent_messages), 2):
            if i + 1 < len(recent_messages):
                user_msg = recent_messages[i]
                assistant_msg = recent_messages[i + 1]
                
                if user_msg.get("role") == "user" and assistant_msg.get("role") == "assistant":
                    # Truncate long messages
                    user_content = user_msg.get("content", "")[:100]
                    assistant_content = assistant_msg.get("content", "")[:150]
                    
                    # Clean up content
                    user_content = user_content.replace("\n", " ").strip()
                    assistant_content = assistant_content.replace("\n", " ").strip()
                    
                    if user_content and assistant_content:
                        summary_parts.append(
                            f"User asked: {user_content}\n"
                            f"Assistant: {assistant_content}"
                        )
        
        if not summary_parts:
            return ""
        
        compressed = "Recent conversation summary:\n" + "\n".join(summary_parts)
        
        # Ensure within token limit
        if self.count_tokens(compressed) > max_tokens:
            # Take only last 2 exchanges if too long
            compressed = "Recent conversation summary:\n" + "\n".join(summary_parts[-2:])
            
            # If still too long, take just the last exchange
            if self.count_tokens(compressed) > max_tokens:
                compressed = "Recent conversation:\n" + summary_parts[-1] if summary_parts else ""
        
        return compressed
    
    async def compress_text(self, text: str, max_tokens: int, preserve_type: str = "general") -> str:
        """
        Intelligently compress text to fit token limit.
        
        Args:
            text: Text to compress
            max_tokens: Maximum tokens allowed
            preserve_type: Type of content to preserve (event/preferences/general)
            
        Returns:
            Compressed text fitting within token limit
        """
        # Adjust preserve instructions based on content type
        if preserve_type == "event":
            preserve_instructions = EVENT_PRESERVE_INSTRUCTIONS
        elif preserve_type == "preferences":
            preserve_instructions = PREFERENCES_PRESERVE_INSTRUCTIONS
        else:
            preserve_instructions = GENERAL_PRESERVE_INSTRUCTIONS
        
        prompt = CONTEXT_COMPRESSION_PROMPT.format(
            preserve_instructions=preserve_instructions,
            max_words=max_tokens//4,
            text=text
        )
        
        try:
            messages = [
                SystemMessage(content="You are a precise content summarizer."),
                HumanMessage(content=prompt)
            ]
            
            response = await self.llm.ainvoke(
                messages,
                max_tokens=max_tokens
            )
            
            compressed = response.content.strip()
            logger.debug(f"🗜️ Compressed {self.count_tokens(text)} tokens to {self.count_tokens(compressed)}")
            
            return compressed
            
        except Exception as e:
            logger.error(f"❌ Compression failed: {e}")
            # Fallback to simple truncation
            words = text.split()
            target_words = max_tokens // 2  # Rough estimate
            return " ".join(words[:target_words]) + "..."
    
    def format_context(self, components: List[Tuple[str, str]]) -> str:
        """
        Format context components for LLM consumption.
        
        Args:
            components: List of (type, content) tuples
            
        Returns:
            Formatted context string with clear sections
        """
        formatted_parts = []
        
        for component_type, content in components:
            if not content:
                continue
                
            if component_type == "user":
                formatted_parts.append(f"🔹 User Preferences:\n{content}")
            elif component_type == "history":
                formatted_parts.append(f"🔹 Recent Conversation:\n{content}")
            elif component_type == "retrieved":
                formatted_parts.append(f"🔹 Relevant Information:\n{content}")
            else:
                formatted_parts.append(content)
        
        return "\n\n".join(formatted_parts)
    
    def count_tokens(self, text: str) -> int:
        """
        Count tokens in text using tiktoken.
        
        Args:
            text: Text to count tokens for
            
        Returns:
            Number of tokens
        """
        try:
            return len(self.tokenizer.encode(text))
        except Exception as e:
            logger.error(f"❌ Token counting failed: {e}")
            # Fallback to word-based estimate (1 token ≈ 0.75 words)
            return int(len(text.split()) * 1.33)
