# core/translation/resilient_translator.py

"""
Resilient Translation Service - Multilingual Support (8 Languages)

Purpose:
    Implement resilient translation services for multilingual support
    across 8 major languages: English, Dutch, German, French, Spanish,
    Portuguese, Chinese, and Russian. Handles translation to/from English
    with automatic language detection and fallback strategies.

Critical Components:
    - ResilientTranslator: Main translation service with circuit breaker
    - TranslationCache: LRU cache for translation results
    - TranslationFallback: Pattern-based fallback for common phrases

Navigation Guide:
    1. Review translate() method for main flow
    2. Check _get_fallback_translation() for degraded mode
    3. Examine cache implementation for performance optimization

Design Decisions:
    - Cache translations to minimize API calls
    - Pattern-based fallback for common queries
    - English as internal lingua franca (per ARCHITECTURE.md)
    - Circuit breaker per language pair

Dependencies:
    - Google Translate API (primary)
    - Internal pattern matching (fallback)
    - LRU cache for performance

Example Usage:
    ```python
    translator = ResilientTranslator()
    
    # Inbound translation
    english_query = await translator.translate(
        "jazz vanavond in Utrecht",
        source_lang="nl",
        target_lang="en"
    )
    
    # Outbound translation
    dutch_response = await translator.translate(
        response_text,
        source_lang="en", 
        target_lang="nl"
    )
    ```
"""

import asyncio
import hashlib
from typing import Optional, Dict, Any, Tuple
from collections import OrderedDict
import logging
import re

from core.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig

logger = logging.getLogger(__name__)

class TranslationCache:
    """LRU cache for translation results."""
    
    def __init__(self, max_size: int = 1000):
        self.cache = OrderedDict()
        self.max_size = max_size
        
    def get(self, key: str) -> Optional[str]:
        """Get translation from cache."""
        if key in self.cache:
            # Move to end (most recently used)
            self.cache.move_to_end(key)
            return self.cache[key]
        return None
    
    def set(self, key: str, value: str):
        """Store translation in cache."""
        self.cache[key] = value
        self.cache.move_to_end(key)
        
        # Evict oldest if over size limit
        if len(self.cache) > self.max_size:
            self.cache.popitem(last=False)
    
    def get_cache_key(self, text: str, source_lang: str, target_lang: str) -> str:
        """Generate cache key for translation."""
        key_str = f"{text}|{source_lang}|{target_lang}"
        return hashlib.md5(key_str.encode()).hexdigest()

class TranslationPatterns:
    """Pattern-based fallback translations for supported languages."""
    
    # Supported language patterns (8 languages as specified)
    LANGUAGE_PATTERNS = {
        "nl": {  # Dutch
            r"vanavond": "tonight",
            r"morgen": "tomorrow",
            r"overmorgen": "day after tomorrow",
            r"jazz": "jazz",
            r"concert": "concert",
            r"evenementen": "events",
            r"waar": "where",
            r"wat": "what",
            r"wanneer": "when",
            r"in": "in",
            r"de": "the",
            r"het": "the",
        },
        "de": {  # German
            r"heute abend": "tonight",
            r"morgen": "tomorrow",
            r"konzert": "concert",
            r"veranstaltungen": "events",
            r"wo": "where",
            r"was": "what",
            r"wann": "when",
            r"in": "in",
            r"der": "the",
            r"die": "the",
            r"das": "the",
        },
        "fr": {  # French
            r"ce soir": "tonight",
            r"demain": "tomorrow",
            r"concert": "concert",
            r"événements": "events",
            r"où": "where",
            r"quoi": "what",
            r"quand": "when",
            r"dans": "in",
            r"le": "the",
            r"la": "the",
            r"les": "the",
        },
        "es": {  # Spanish
            r"esta noche": "tonight",
            r"mañana": "tomorrow",
            r"concierto": "concert",
            r"eventos": "events",
            r"dónde": "where",
            r"qué": "what",
            r"cuándo": "when",
            r"en": "in",
            r"el": "the",
            r"la": "the",
            r"los": "the",
            r"las": "the",
        },
        "pt": {  # Portuguese
            r"esta noite": "tonight",
            r"amanhã": "tomorrow",
            r"concerto": "concert",
            r"eventos": "events",
            r"onde": "where",
            r"o que": "what",
            r"quando": "when",
            r"em": "in",
            r"o": "the",
            r"a": "the",
            r"os": "the",
            r"as": "the",
        },
        "zh": {  # Chinese (simplified common phrases)
            r"今晚": "tonight",
            r"明天": "tomorrow",
            r"音乐会": "concert",
            r"活动": "events",
            r"哪里": "where",
            r"什么": "what",
            r"什么时候": "when",
            r"在": "in",
        },
        "ru": {  # Russian
            r"сегодня вечером": "tonight",
            r"завтра": "tomorrow",
            r"концерт": "concert",
            r"события": "events",
            r"где": "where",
            r"что": "what",
            r"когда": "when",
            r"в": "in",
        },
    }
    
    # Common query structures for supported languages
    QUERY_PATTERNS = {
        "nl": {
            r"(\w+) vanavond in (\w+)": r"\1 tonight in \2",
            r"wat is er (\w+)": r"what is happening \1",
            r"evenementen in (\w+)": r"events in \1",
        },
        "de": {
            r"(\w+) heute abend in (\w+)": r"\1 tonight in \2",
            r"was gibt es (\w+)": r"what is happening \1",
            r"veranstaltungen in (\w+)": r"events in \1",
        },
        "fr": {
            r"(\w+) ce soir à (\w+)": r"\1 tonight in \2",
            r"qu'est-ce qui se passe (\w+)": r"what is happening \1",
            r"événements à (\w+)": r"events in \1",
        },
        "es": {
            r"(\w+) esta noche en (\w+)": r"\1 tonight in \2",
            r"qué pasa (\w+)": r"what is happening \1",
            r"eventos en (\w+)": r"events in \1",
        },
        "pt": {
            r"(\w+) esta noite em (\w+)": r"\1 tonight in \2",
            r"o que acontece (\w+)": r"what is happening \1",
            r"eventos em (\w+)": r"events in \1",
        },
    }
    
    @classmethod
    def translate_with_patterns(cls, text: str, source_lang: str) -> Optional[str]:
        """Attempt pattern-based translation for any supported language."""
        if source_lang == "en":
            return text  # Already in English
        
        result = text.lower()
        
        # Check if we have patterns for this language
        if source_lang in cls.QUERY_PATTERNS:
            # Try full query patterns first
            for pattern, replacement in cls.QUERY_PATTERNS[source_lang].items():
                match = re.search(pattern, result)
                if match:
                    return re.sub(pattern, replacement, result)
        
        # Fall back to word-by-word patterns
        if source_lang in cls.LANGUAGE_PATTERNS:
            for pattern, replacement in cls.LANGUAGE_PATTERNS[source_lang].items():
                result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)
        
        # If we made any changes, return the result
        if result != text.lower():
            return result
        
        return None

class ResilientTranslator:
    """
    Resilient translation service with fallback strategies.
    
    Implements the translation layer from ARCHITECTURE.md with:
    - Circuit breaker protection for translation API
    - Cache for repeated translations
    - Pattern-based fallback for common phrases
    - Automatic language detection
    """
    
    def __init__(self):
        self.cache = TranslationCache()
        
        # Circuit breakers per language pair
        self.circuits: Dict[str, CircuitBreaker] = {}
        
        # Statistics
        self.stats = {
            "translations": 0,
            "cache_hits": 0,
            "api_calls": 0,
            "fallback_used": 0,
            "failures": 0
        }
    
    async def translate(
        self,
        text: str,
        source_lang: Optional[str] = None,
        target_lang: str = "en",
        correlation_id: str = ""
    ) -> Tuple[str, str]:
        """
        Translate text with resilience.
        
        Returns:
            Tuple of (translated_text, detected_source_lang)
        """
        
        # Auto-detect source language if not provided
        if not source_lang:
            source_lang = await self._detect_language(text, correlation_id)
        
        # Skip if already in target language
        if source_lang == target_lang:
            logger.debug(
                f"Text already in {target_lang}, skipping translation",
                extra={"correlation_id": correlation_id}
            )
            return text, source_lang
        
        self.stats["translations"] += 1
        
        # Check cache
        cache_key = self.cache.get_cache_key(text, source_lang, target_lang)
        cached = self.cache.get(cache_key)
        if cached:
            self.stats["cache_hits"] += 1
            logger.debug(
                "Translation cache hit",
                extra={"correlation_id": correlation_id}
            )
            return cached, source_lang
        
        # Get or create circuit breaker for this language pair
        circuit_key = f"{source_lang}_{target_lang}"
        if circuit_key not in self.circuits:
            self.circuits[circuit_key] = CircuitBreaker(
                f"translate_{circuit_key}",
                CircuitBreakerConfig(
                    failure_threshold=3,
                    recovery_timeout=60,
                    timeout=2.0  # Translation should be fast
                )
            )
        
        circuit = self.circuits[circuit_key]
        
        # Try translation with circuit breaker
        try:
            translated = await circuit.call(
                self._call_translation_api,
                text,
                source_lang,
                target_lang,
                fallback=lambda: self._get_fallback_translation(
                    text, source_lang, target_lang
                ),
                correlation_id=correlation_id
            )
            
            # Cache successful translation
            if translated != text:  # Only cache if actually translated
                self.cache.set(cache_key, translated)
            
            return translated, source_lang
            
        except Exception as e:
            self.stats["failures"] += 1
            logger.error(
                f"Translation failed: {e}",
                extra={"correlation_id": correlation_id}
            )
            
            # Last resort: return original text
            return text, source_lang
    
    async def _detect_language(
        self,
        text: str,
        correlation_id: str
    ) -> str:
        """Detect language of text for 8 supported languages:
        English, Dutch, German, French, Spanish, Portuguese, Chinese, Russian."""
        
        # Language detection patterns for supported languages only
        language_indicators = {
            "nl": ["wat", "waar", "wanneer", "vanavond", "morgen", "de", "het", "een", "is", "er", "zijn", "van"],
            "de": ["was", "wo", "wann", "heute", "morgen", "der", "die", "das", "ein", "ist", "sind", "von"],
            "fr": ["quoi", "où", "quand", "ce", "soir", "demain", "le", "la", "un", "est", "sont", "de"],
            "es": ["qué", "dónde", "cuándo", "esta", "noche", "mañana", "el", "la", "un", "es", "son", "de"],
            "pt": ["que", "onde", "quando", "esta", "noite", "amanhã", "o", "a", "um", "é", "são", "de"],
            "ru": ["что", "где", "когда", "сегодня", "завтра", "в", "на", "это", "есть", "и", "с"],
            "zh": ["什么", "哪里", "什麼", "哪裡", "今天", "明天", "是", "在", "的", "和", "有"],
        }
        
        text_lower = text.lower()
        words = text_lower.split()
        
        # Score each language based on word matches
        language_scores = {}
        for lang, indicators in language_indicators.items():
            score = sum(1 for word in indicators if word in words)
            if score > 0:
                language_scores[lang] = score
        
        # Script-based detection for non-Latin alphabets
        # Check for Chinese characters
        if any('\u4E00' <= char <= '\u9FFF' for char in text):
            return "zh"
        
        # Check for Cyrillic (Russian)
        if any('\u0400' <= char <= '\u04FF' for char in text):
            return "ru"
        
        # Return language with highest score
        if language_scores:
            best_lang = max(language_scores, key=language_scores.get)
            # Require at least 2 indicator words for confidence
            if language_scores[best_lang] >= 2:
                return best_lang
            # If only 1 indicator but it's a strong one, still use it
            elif language_scores[best_lang] == 1 and best_lang != "en":
                # Check for very specific words that strongly indicate language
                strong_indicators = {
                    "nl": ["vanavond", "waar", "wanneer"],
                    "de": ["heute", "wann", "wo"],
                    "fr": ["où", "quand", "demain"],
                    "es": ["dónde", "cuándo", "mañana"],
                    "pt": ["onde", "quando", "amanhã"],
                }
                if best_lang in strong_indicators:
                    if any(word in words for word in strong_indicators[best_lang]):
                        return best_lang
        
        return "en"  # Default to English
    
    async def _call_translation_api(
        self,
        text: str,
        source_lang: str,
        target_lang: str
    ) -> str:
        """Call translation API - placeholder for Google Translate integration."""
        
        self.stats["api_calls"] += 1
        
        # TODO: Integrate with Google Translate API or OpenRouter for translation
        # For now, use pattern-based translation as primary method
        
        # Simulate API delay
        await asyncio.sleep(0.05)
        
        # Try pattern translation first
        pattern_result = TranslationPatterns.translate_with_patterns(text, source_lang)
        if pattern_result:
            return pattern_result
        
        # If no pattern match, return original text
        # In production, this would call actual translation API
        logger.warning(
            f"No translation available for '{text}' from {source_lang} to {target_lang}, "
            f"returning original. Production should use Google Translate API."
        )
        return text
    
    def _get_fallback_translation(
        self,
        text: str,
        source_lang: str,
        target_lang: str
    ) -> str:
        """Get fallback translation using patterns."""
        
        self.stats["fallback_used"] += 1
        
        # Try pattern-based translation
        pattern_result = TranslationPatterns.translate_with_patterns(text, source_lang)
        if pattern_result:
            logger.info(
                f"Used pattern fallback for translation: {text} → {pattern_result}"
            )
            return pattern_result
        
        # Last resort: return original
        logger.warning(
            f"No fallback translation available, returning original: {text}"
        )
        return text
    
    def get_stats(self) -> Dict[str, Any]:
        """Get translator statistics."""
        cache_hit_rate = 0
        if self.stats["translations"] > 0:
            cache_hit_rate = self.stats["cache_hits"] / self.stats["translations"]
        
        return {
            **self.stats,
            "cache_hit_rate": cache_hit_rate,
            "cache_size": len(self.cache.cache),
            "circuits": {
                key: circuit.get_stats() 
                for key, circuit in self.circuits.items()
            }
        }
