"""
Query classification and understanding module.

This module analyzes user queries to:
- Determine query type and intent
- Identify follow-up questions
- Optimize search strategies
- Extract contextual requirements
"""

import re
import logging
from typing import List, Dict, Optional
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class QueryTypeEnum(str, Enum):
    """Enumeration of query types."""
    SPECIFIC_EVENT = "specific_event"
    GENERAL_SEARCH = "general_search"
    FOLLOW_UP = "follow_up"
    GREETING = "greeting"
    CLARIFICATION = "clarification"


class SearchStrategy(str, Enum):
    """Search strategy based on query type."""
    PRECISE = "precise"    # Use filters heavily
    BROAD = "broad"        # Semantic focus
    NARROW = "narrow"      # Build on context
    NONE = "none"         # No search needed


@dataclass
class QueryType:
    """
    Query classification result.
    
    Attributes:
        type: The classified query type
        requires_context: Whether conversation context is needed
        search_strategy: Recommended search approach
        confidence: Classification confidence score
    """
    type: QueryTypeEnum
    requires_context: bool
    search_strategy: SearchStrategy
    confidence: float = 1.0


class QueryClassifier:
    """
    Classifies queries to optimize search and response strategies.
    
    This classifier:
    - Identifies query intent and type
    - Detects follow-up questions
    - Determines optimal search strategies
    - Analyzes conversation continuity
    """
    
    def __init__(self):
        """Initialize query classifier with pattern definitions."""
        self.patterns = {
            "specific_event": [
                r"(what|when|where).*(happening|event|show)",
                r"(tell me about|details|information).*(at|on|in)",
                r"(event|show|performance).*(at|venue|location)",
                r"(ticket|price|cost).*(for|at|event)"
            ],
            "general_search": [
                r"(find|show|search|look for).*(events?|venues?|artists?)",
                r"(any|some|what).*(recommendations?|suggestions?|options?)",
                r"(events?|shows?|concerts?).*(tonight|today|tomorrow|weekend)",
                r"(techno|jazz|rock|music).*(events?|parties|concerts?)"
            ],
            "greeting": [
                r"^(hi|hello|hey|good morning|good evening)",
                r"^(howdy|greetings|salutations)",
                r"^(what'?s up|sup)"
            ],
            "follow_up": [
                r"^(what about|how about|and)",
                r"^(tell me more|more info|also)",
                r"^(yes|no|sure|okay|alright)",
                r"^(that|those|these|them|it)"
            ],
            "clarification": [
                r"(what do you mean|can you explain)",
                r"(i don'?t understand|unclear|confused)",
                r"(which one|what kind|what type)"
            ]
        }
        
        logger.info("🧭 Initialized QueryClassifier with pattern recognition")
    
    async def classify_query(self,
                            query: str,
                            conversation_history: Optional[List[Dict]] = None) -> QueryType:
        """
        Determine query type and intent.
        
        Args:
            query: User's query text
            conversation_history: Previous conversation messages
            
        Returns:
            QueryType with classification details
            
        Note:
            Classification priority:
            1. Greetings (no search needed)
            2. Follow-ups (requires context)
            3. Specific patterns (event queries, etc.)
            4. Default to general search
        """
        query_lower = query.lower().strip()
        history = conversation_history or []
        
        logger.debug(f"🔍 Classifying query: '{query[:50]}...'")
        
        # Check for greetings first
        if self._matches_patterns(query_lower, self.patterns["greeting"]):
            logger.debug("👋 Classified as greeting")
            return QueryType(
                type=QueryTypeEnum.GREETING,
                requires_context=False,
                search_strategy=SearchStrategy.NONE,
                confidence=0.95
            )
        
        # Check for follow-up patterns
        if self.is_follow_up(query, history):
            logger.debug("🔄 Classified as follow-up")
            return QueryType(
                type=QueryTypeEnum.FOLLOW_UP,
                requires_context=True,
                search_strategy=SearchStrategy.NARROW,
                confidence=0.9
            )
        
        # Check for clarification requests
        if self._matches_patterns(query_lower, self.patterns["clarification"]):
            logger.debug("❓ Classified as clarification")
            return QueryType(
                type=QueryTypeEnum.CLARIFICATION,
                requires_context=True,
                search_strategy=SearchStrategy.NARROW,
                confidence=0.85
            )
        
        # Check for specific event queries
        if self._matches_patterns(query_lower, self.patterns["specific_event"]):
            logger.debug("🎯 Classified as specific event query")
            return QueryType(
                type=QueryTypeEnum.SPECIFIC_EVENT,
                requires_context=True,
                search_strategy=SearchStrategy.PRECISE,
                confidence=0.8
            )
        
        # Check for general search patterns
        if self._matches_patterns(query_lower, self.patterns["general_search"]):
            logger.debug("🔎 Classified as general search")
            return QueryType(
                type=QueryTypeEnum.GENERAL_SEARCH,
                requires_context=False,
                search_strategy=SearchStrategy.BROAD,
                confidence=0.75
            )
        
        # Default to general search
        logger.debug("📋 Default classification as general search")
        return QueryType(
            type=QueryTypeEnum.GENERAL_SEARCH,
            requires_context=False,
            search_strategy=SearchStrategy.BROAD,
            confidence=0.5
        )
    
    def is_follow_up(self, query: str, conversation_history: List[Dict]) -> bool:
        """
        Determine if query is a follow-up to previous conversation.
        
        Args:
            query: Current user query
            conversation_history: Previous messages
            
        Returns:
            True if query appears to be a follow-up
            
        Logic:
            1. Check if conversation history exists and is not empty
            2. Check if last assistant message ended with a question
            3. Check if current query is short (< 5 words) and lacks question words
            4. Check if query contains pronouns referring to previous context
        """
        if not conversation_history or len(conversation_history) < 2:
            return False
        
        # Find last assistant message
        last_assistant_msg = None
        for msg in reversed(conversation_history):
            if msg.get("role") == "assistant":
                last_assistant_msg = msg.get("content", "")
                break
        
        if not last_assistant_msg:
            return False
        
        # Check if last assistant message was a question
        ends_with_question = last_assistant_msg.strip().endswith("?")
        
        # Analyze current query
        query_words = query.split()
        is_short = len(query_words) < 5
        
        # Check for continuation patterns
        continuation_words = [
            "yes", "no", "sure", "okay", "alright",
            "that", "those", "it", "them", "they",
            "more", "else", "other", "another"
        ]
        
        query_lower = query.lower()
        has_continuation = any(word in query_lower.split() for word in continuation_words)
        
        # Check for implicit references
        has_implicit_reference = (
            query_lower.startswith(("what about", "how about", "and ")) or
            query_lower.startswith(("tell me more", "more info", "also "))
        )
        
        # Determine if follow-up
        is_follow_up = (
            (ends_with_question and is_short) or
            has_continuation or
            has_implicit_reference
        )
        
        if is_follow_up:
            logger.debug(f"🔄 Detected follow-up query: question={ends_with_question}, "
                        f"short={is_short}, continuation={has_continuation}")
        
        return is_follow_up
    
    def get_strategy(self, query_type: QueryTypeEnum) -> SearchStrategy:
        """
        Get recommended search strategy for query type.
        
        Args:
            query_type: The classified query type
            
        Returns:
            Recommended search strategy
        """
        strategies = {
            QueryTypeEnum.SPECIFIC_EVENT: SearchStrategy.PRECISE,
            QueryTypeEnum.GENERAL_SEARCH: SearchStrategy.BROAD,
            QueryTypeEnum.FOLLOW_UP: SearchStrategy.NARROW,
            QueryTypeEnum.GREETING: SearchStrategy.NONE,
            QueryTypeEnum.CLARIFICATION: SearchStrategy.NARROW
        }
        return strategies.get(query_type, SearchStrategy.BROAD)
    
    def _matches_patterns(self, text: str, patterns: List[str]) -> bool:
        """
        Check if text matches any of the given patterns.
        
        Args:
            text: Text to check
            patterns: List of regex patterns
            
        Returns:
            True if any pattern matches
        """
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False
    
    def extract_entities(self, query: str) -> Dict[str, List[str]]:
        """
        Extract named entities from query.
        
        Args:
            query: User query text
            
        Returns:
            Dictionary of entity types to values
            
        Note:
            This is a simple regex-based extraction.
            Could be enhanced with NER models for better accuracy.
        """
        entities = {
            "dates": [],
            "venues": [],
            "artists": [],
            "genres": []
        }
        
        # Date patterns
        date_patterns = [
            r"\b(today|tonight|tomorrow|weekend)\b",
            r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
            r"\b(next week|this week|next month)\b",
            r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"
        ]
        
        for pattern in date_patterns:
            matches = re.findall(pattern, query.lower())
            entities["dates"].extend(matches)
        
        # Genre patterns (common music genres)
        genre_keywords = [
            "techno", "house", "jazz", "rock", "pop", "classical",
            "hip-hop", "electronic", "indie", "folk", "metal", "punk"
        ]
        
        query_lower = query.lower()
        for genre in genre_keywords:
            if genre in query_lower:
                entities["genres"].append(genre)
        
        # Remove duplicates
        for key in entities:
            entities[key] = list(set(entities[key]))
        
        # Log if entities found
        if any(entities.values()):
            logger.debug(f"📝 Extracted entities: {entities}")
        
        return entities
