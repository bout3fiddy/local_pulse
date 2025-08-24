"""
LLM-based intent classifier for user messages.

This module replaces the heuristic-based is_conversational_query function
with an intelligent LLM-powered intent classification system.
"""

import json
import logging
from typing import Optional
from enum import Enum
import aiohttp

from ...app.core.config import settings
from ...utils.logger import get_logger

logger = get_logger()


class UserIntent(str, Enum):
    """Enumeration of possible user intents."""
    EVENT_QUERY = "event_query"
    POSTER_SUBMISSION = "poster_submission"
    GREETING = "greeting"
    HELP = "help"
    OTHER = "other"


class IntentClassifier:
    """LLM-based classifier for user message intents."""
    
    def __init__(self, openrouter_api_key: Optional[str] = None):
        """Initialize the intent classifier."""
        self.api_key = openrouter_api_key or settings.OPENROUTER_API_KEY
        if not self.api_key:
            raise ValueError("OpenRouter API key is required for intent classification")
        self.model = "google/gemini-2.5-flash-lite"  # Fast, cost-effective model
        self.openrouter_base_url = "https://openrouter.ai/api/v1"
    
    async def classify(self, message: str) -> UserIntent:
        """
        Classify user message intent using LLM.
        
        Args:
            message: User message text
            
        Returns:
            UserIntent enum value
        """
        logger.info(f"🤖 Classifying intent for: '{message[:100]}...'")
        
        try:
            # Call LLM to classify intent
            intent = await self._classify_intent(message)
            
            if intent and intent in [i.value for i in UserIntent]:
                result = UserIntent(intent)
                logger.info(f"✅ Classified intent: {result}")
                return result
            else:
                # Default to OTHER if classification fails
                logger.warning(f"Unknown intent '{intent}', defaulting to OTHER")
                return UserIntent.OTHER
                
        except Exception as e:
            logger.error(f"Error in intent classification: {e}")
            # Default to OTHER on error
            return UserIntent.OTHER
    
    async def _classify_intent(self, message: str) -> Optional[str]:
        """Classify intent using LLM."""
        prompt = f"""You are an intent classifier for an event discovery chatbot that:
1. Helps users find events (concerts, festivals, parties)
2. Analyzes poster images to extract event information
3. Provides event recommendations

Classify the user's message into ONE of these intents:
- "event_query": User is asking about events, concerts, shows, parties, venues, artists, or dates
- "poster_submission": User mentions sending/sharing an image, poster, or flyer
- "greeting": User is greeting or starting conversation (hello, hi, hey, start)
- "help": User is asking for help or instructions on how to use the bot
- "other": Anything else that doesn't fit the above categories

User message: "{message}"

Respond with ONLY the intent classification (one of the exact strings above), nothing else.

Examples:
"What events are happening this weekend?" -> event_query
"techno parties tonight" -> event_query
"concerts at Paradiso" -> event_query
"when is Four Tet playing?" -> event_query
"I have a poster to share" -> poster_submission
"Let me send you this flyer" -> poster_submission
"Hello!" -> greeting
"How do I use this bot?" -> help
"Thanks for the info" -> other

Classification:"""
        
        try:
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            }
            
            payload = {
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,  # Low temperature for consistency
                "max_tokens": 10  # We only need one word
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{self.openrouter_base_url}/chat/completions",
                    headers=headers,
                    json=payload
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        content = result["choices"][0]["message"]["content"]
                        
                        # Clean and return the intent
                        intent = content.strip().lower().replace('"', '')
                        return intent
                    else:
                        error_text = await response.text()
                        logger.error(f"OpenRouter API error ({response.status}): {error_text}")
                        return None
                        
        except Exception as e:
            logger.error(f"Error calling OpenRouter API: {e}")
            return None
    
    def is_event_query(self, message: str) -> bool:
        """
        Synchronous helper to check if message is an event query.
        
        This is a compatibility method for code that expects synchronous behavior.
        It uses simple heuristics as a fallback.
        
        Args:
            message: User message text
            
        Returns:
            True if message appears to be an event query
        """
        message_lower = message.lower().strip()
        
        # Quick heuristic check for obvious event queries
        event_keywords = [
            'event', 'concert', 'festival', 'party', 'show', 'performance',
            'techno', 'house', 'jazz', 'rock', 'music', 'band', 'artist',
            'tonight', 'weekend', 'tomorrow', 'venue', 'happening', 'playing',
            'paradiso', 'melkweg', 'ziggo', 'when', 'where', 'what'
        ]
        
        # Check for event keywords
        for keyword in event_keywords:
            if keyword in message_lower:
                return True
        
        # Check for date-related queries
        if any(word in message_lower for word in ['this week', 'next week', 'this month']):
            return True
        
        return False
