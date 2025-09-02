"""
Context compression utilities.

This module provides advanced compression strategies for:
- Large documents that exceed token limits
- Multi-document summarization
- Preserving key information during compression
- Adaptive compression based on content type
"""

# ============================================================================
# PROMPTS
# ============================================================================

# Extractive compression prompt for selecting key sentences from large texts
# Model: thinking task (thinking capability)
# Input tokens: ~100-1000 (prompt + text to compress)
# Output tokens: Limited by target_words parameter (typically 100-400)
# Cost per query: ~$0.0001-0.001 (varies by input text length)
# Used in: _extractive_compress() method for sentence-level compression
EXTRACTIVE_COMPRESSION_PROMPT = """Extract the most important sentences from this text.
Select sentences that convey key information.
{preserve_instruction}
Target length: approximately {target_words} words.

Text: {text}

Important sentences:"""

# Abstractive compression prompt for generating concise summaries
# Model: thinking task (thinking capability)
# Input tokens: ~100-1000 (prompt + text to summarize)
# Output tokens: Limited by max_words parameter (typically 100-400)
# Cost per query: ~$0.0001-0.001 (varies by input text length)
# Used in: _abstractive_compress() method for AI-generated summaries
ABSTRACTIVE_COMPRESSION_PROMPT = """Create a concise summary of this text.
Focus on the most important information.
{preserve_instruction}
Maximum length: {max_words} words.

Text: {text}

Summary:"""

# Hybrid compression prompt for summarizing information not in key sentences
# Model: thinking task (thinking capability)
# Input tokens: ~200-800 (prompt + key sentences + original text)
# Output tokens: ~50-200 (brief additional summary)
# Cost per query: ~$0.0002-0.0008 (second pass in hybrid compression)
# Used in: _hybrid_compress() method for comprehensive compression strategy
HYBRID_SUMMARY_PROMPT = """Briefly summarize any important information not covered in these key sentences:

Key sentences already extracted:
{key_sentences}

Original text:
{text}

Additional summary (very brief):"""

# System prompt for extractive compression providing key information identification expertise
# Model: thinking task (thinking capability)
# Input tokens: ~50-100 (brief system context)
# Output tokens: Included in extractive compression response above
# Cost per query: Included in extractive compression cost above
# Used in: _extractive_compress() method to set model role as information expert
EXTRACTIVE_SYSTEM_PROMPT = """You are an expert at identifying key information."""

# System prompt for abstractive compression providing summarization expertise
# Model: thinking task (thinking capability)
# Input tokens: ~50-100 (brief system context)
# Output tokens: Included in abstractive compression response above
# Cost per query: Included in abstractive compression cost above
# Used in: _abstractive_compress() method to set model role as summarization expert
ABSTRACTIVE_SYSTEM_PROMPT = """You are an expert summarizer who preserves key facts."""

# System prompt for hybrid summary generation providing precise summarization expertise
# Model: thinking task (thinking capability)
# Input tokens: ~50-100 (brief system context)
# Output tokens: Included in hybrid summary response above
# Cost per query: Included in hybrid compression cost above
# Used in: _hybrid_compress() method to set model role as precise summarizer
HYBRID_SUMMARY_SYSTEM_PROMPT = """You are a precise summarizer."""

# ============================================================================
# MODULE IMPORTS
# ============================================================================

import logging
from typing import List, Dict, Optional
from enum import Enum

from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
import tiktoken

from de_onderbuik_v3.core.config.settings import get_settings
from de_onderbuik_v3.ai.config.models import get_model_config_for_task

logger = logging.getLogger(__name__)


class CompressionStrategy(str, Enum):
    """Compression strategies for different content types."""
    EXTRACTIVE = "extractive"  # Extract key sentences
    ABSTRACTIVE = "abstractive"  # Generate summary
    HYBRID = "hybrid"  # Combine both approaches
    TRUNCATE = "truncate"  # Simple truncation


class ContextCompressor:
    """
    Advanced context compression service.
    
    This compressor provides:
    - Multiple compression strategies
    - Content-aware compression
    - Information preservation
    - Quality vs size trade-offs
    """
    
    def __init__(self):
        """Initialize compressor with LLM and tokenizer."""
        # Get settings instance
        settings = get_settings()
        
        self.llm = ChatOpenAI(
            model=get_model_config_for_task("thinking")["model"],
            temperature=0.2,  # Lower temp for accurate compression
            openai_api_key=settings.openrouter_api_key.get_secret_value(),
            base_url="https://openrouter.ai/api/v1"
        )
        self.tokenizer = tiktoken.get_encoding("cl100k_base")
        
        logger.info("🗜️ Initialized ContextCompressor")
    
    async def compress(self,
                       text: str,
                       target_tokens: int,
                       strategy: CompressionStrategy = CompressionStrategy.HYBRID,
                       preserve_entities: Optional[List[str]] = None) -> str:
        """
        Compress text to target token count.
        
        Args:
            text: Text to compress
            target_tokens: Target token count
            strategy: Compression strategy to use
            preserve_entities: Specific entities to preserve
            
        Returns:
            Compressed text within token limit
        """
        current_tokens = self.count_tokens(text)
        
        if current_tokens <= target_tokens:
            logger.debug(f"✅ Text already within limit: {current_tokens} <= {target_tokens}")
            return text
        
        compression_ratio = target_tokens / current_tokens
        logger.info(f"🗜️ Compressing {current_tokens} tokens to {target_tokens} "
                   f"(ratio: {compression_ratio:.2%}) using {strategy} strategy")
        
        if strategy == CompressionStrategy.TRUNCATE:
            return self._truncate(text, target_tokens)
        elif strategy == CompressionStrategy.EXTRACTIVE:
            return await self._extractive_compress(text, target_tokens, preserve_entities)
        elif strategy == CompressionStrategy.ABSTRACTIVE:
            return await self._abstractive_compress(text, target_tokens, preserve_entities)
        else:  # HYBRID
            return await self._hybrid_compress(text, target_tokens, preserve_entities)
    
    async def compress_multiple(self,
                               texts: List[str],
                               total_tokens: int,
                               weights: Optional[List[float]] = None) -> List[str]:
        """
        Compress multiple texts with weighted token allocation.
        
        Args:
            texts: List of texts to compress
            total_tokens: Total token budget
            weights: Optional weights for token allocation
            
        Returns:
            List of compressed texts
        """
        if not texts:
            return []
        
        # Calculate weights if not provided
        if not weights:
            # Weight by original length
            lengths = [self.count_tokens(t) for t in texts]
            total_length = sum(lengths)
            weights = [l / total_length for l in lengths]
        
        # Normalize weights
        weight_sum = sum(weights)
        weights = [w / weight_sum for w in weights]
        
        # Allocate tokens based on weights
        compressed = []
        for text, weight in zip(texts, weights):
            allocated_tokens = int(total_tokens * weight)
            if allocated_tokens > 0:
                compressed_text = await self.compress(
                    text,
                    allocated_tokens,
                    strategy=CompressionStrategy.HYBRID
                )
                compressed.append(compressed_text)
            else:
                compressed.append("")
        
        return compressed
    
    async def _extractive_compress(self,
                                  text: str,
                                  target_tokens: int,
                                  preserve_entities: Optional[List[str]] = None) -> str:
        """
        Extractive compression - select most important sentences.
        
        Args:
            text: Text to compress
            target_tokens: Target token count
            preserve_entities: Entities to preserve
            
        Returns:
            Key sentences within token limit
        """
        preserve_instruction = ""
        if preserve_entities:
            entities_str = ", ".join(preserve_entities)
            preserve_instruction = f"Must include sentences mentioning: {entities_str}"
        
        prompt = EXTRACTIVE_COMPRESSION_PROMPT.format(
            preserve_instruction=preserve_instruction,
            target_words=target_tokens // 4,
            text=text
        )
        
        messages = [
            SystemMessage(content=EXTRACTIVE_SYSTEM_PROMPT),
            HumanMessage(content=prompt)
        ]
        
        try:
            response = await self.llm.ainvoke(messages, max_tokens=target_tokens)
            return response.content.strip()
        except Exception as e:
            logger.error(f"❌ Extractive compression failed: {e}")
            return self._truncate(text, target_tokens)
    
    async def _abstractive_compress(self,
                                   text: str,
                                   target_tokens: int,
                                   preserve_entities: Optional[List[str]] = None) -> str:
        """
        Abstractive compression - generate concise summary.
        
        Args:
            text: Text to compress
            target_tokens: Target token count
            preserve_entities: Entities to preserve
            
        Returns:
            Generated summary within token limit
        """
        preserve_instruction = ""
        if preserve_entities:
            entities_str = ", ".join(preserve_entities)
            preserve_instruction = f"Must mention: {entities_str}"
        
        prompt = ABSTRACTIVE_COMPRESSION_PROMPT.format(
            preserve_instruction=preserve_instruction,
            max_words=target_tokens // 4,
            text=text
        )
        
        messages = [
            SystemMessage(content=ABSTRACTIVE_SYSTEM_PROMPT),
            HumanMessage(content=prompt)
        ]
        
        try:
            response = await self.llm.ainvoke(messages, max_tokens=target_tokens)
            return response.content.strip()
        except Exception as e:
            logger.error(f"❌ Abstractive compression failed: {e}")
            return self._truncate(text, target_tokens)
    
    async def _hybrid_compress(self,
                              text: str,
                              target_tokens: int,
                              preserve_entities: Optional[List[str]] = None) -> str:
        """
        Hybrid compression - combine extractive and abstractive approaches.
        
        Args:
            text: Text to compress
            target_tokens: Target token count
            preserve_entities: Entities to preserve
            
        Returns:
            Hybrid compressed text within token limit
        """
        # First extract key sentences (60% of budget)
        extractive_tokens = int(target_tokens * 0.6)
        key_sentences = await self._extractive_compress(
            text,
            extractive_tokens,
            preserve_entities
        )
        
        # Then create summary of remaining content (40% of budget)
        abstractive_tokens = target_tokens - self.count_tokens(key_sentences)
        
        if abstractive_tokens > 50:  # Only if meaningful space left
            summary_prompt = HYBRID_SUMMARY_PROMPT.format(
                key_sentences=key_sentences,
                text=text
            )
            
            messages = [
                SystemMessage(content=HYBRID_SUMMARY_SYSTEM_PROMPT),
                HumanMessage(content=summary_prompt)
            ]
            
            try:
                response = await self.llm.ainvoke(messages, max_tokens=abstractive_tokens)
                additional = response.content.strip()
                
                if additional and not additional.lower().startswith("no additional"):
                    return f"{key_sentences}\n\nAdditional context: {additional}"
            except Exception as e:
                logger.error(f"❌ Hybrid summary generation failed: {e}")
        
        return key_sentences
    
    def _truncate(self, text: str, target_tokens: int) -> str:
        """
        Simple truncation fallback.
        
        Args:
            text: Text to truncate
            target_tokens: Target token count
            
        Returns:
            Truncated text with ellipsis
        """
        # Estimate words from tokens (roughly 0.75 words per token)
        target_words = int(target_tokens * 0.75)
        words = text.split()
        
        if len(words) <= target_words:
            return text
        
        truncated = " ".join(words[:target_words])
        return f"{truncated}..."
    
    def count_tokens(self, text: str) -> int:
        """
        Count tokens in text.
        
        Args:
            text: Text to count
            
        Returns:
            Token count
        """
        try:
            return len(self.tokenizer.encode(text))
        except Exception as e:
            logger.error(f"❌ Token counting failed: {e}")
            # Fallback estimate
            return int(len(text.split()) * 1.33)
