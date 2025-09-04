# core/translation/translation_shim.py

"""
Translation shim for multilingual support as per ARCHITECTURE.md.
Auto-detects language and translates to/from English.

Purpose: Enable multilingual queries while maintaining English internally
Critical Components: Language detection, translation to/from English
Navigation: detect_language -> translate_inbound -> process -> translate_outbound
Design Decisions: English as lingua franca for all internal processing
Dependencies: Google Translate API (or alternative)
Example Usage:
    shim = TranslationShim()
    english_text, original_lang = await shim.translate_inbound("jazz vanavond")
"""

from typing import Tuple, Optional
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)

@dataclass
class TranslationResult:
    """Result of translation operation."""
    text: str
    original_language: str
    confidence: float
    
class TranslationShim:
    """
    Translation layer for multilingual support.
    Converts all input to English for processing.
    """
    
    def __init__(self, translator_client=None):
        self.translator = translator_client
        # Supported languages as specified
        self.supported_languages = ['en', 'nl', 'de', 'fr', 'es', 'pt', 'zh', 'ru']
        
    async def translate_inbound(
        self,
        text: str,
        correlation_id: str = ""
    ) -> Tuple[str, str]:
        """
        Translate inbound text to English.
        Returns (english_text, original_language).
        """
        
        # Detect language
        detected_lang = await self.detect_language(text, correlation_id)
        
        if detected_lang == 'en':
            return text, 'en'
        
        # Translate to English
        try:
            if self.translator:
                result = await self.translator.translate(
                    text,
                    source_language=detected_lang,
                    target_language='en'
                )
                
                logger.info(
                    f"Translated {detected_lang}->en: '{text}' -> '{result}'",
                    extra={"correlation_id": correlation_id}
                )
                
                return result, detected_lang
                
        except Exception as e:
            logger.error(
                f"Translation failed: {e}",
                extra={"correlation_id": correlation_id}
            )
        
        # Fallback: return original
        return text, detected_lang
    
    async def translate_outbound(
        self,
        text: str,
        target_language: str,
        correlation_id: str = ""
    ) -> str:
        """Translate English response back to user's language."""
        
        if target_language == 'en':
            return text
        
        try:
            if self.translator:
                result = await self.translator.translate(
                    text,
                    source_language='en',
                    target_language=target_language
                )
                
                logger.info(
                    f"Translated en->{target_language}: response",
                    extra={"correlation_id": correlation_id}
                )
                
                return result
                
        except Exception as e:
            logger.error(
                f"Outbound translation failed: {e}",
                extra={"correlation_id": correlation_id}
            )
        
        # Fallback: return English
        return text
    
    async def detect_language(
        self,
        text: str,
        correlation_id: str = ""
    ) -> str:
        """Detect language of input text (supports 8 languages)."""
        
        text_lower = text.lower()
        
        # Script-based detection first
        if any('\u4E00' <= char <= '\u9FFF' for char in text):  # Chinese
            return 'zh'
        if any('\u0400' <= char <= '\u04FF' for char in text):  # Russian
            return 'ru'
        
        # Word-based detection for Latin-script languages
        language_patterns = {
            'nl': ['vanavond', 'morgen', 'waar', 'wat', 'wanneer', 'de', 'het'],
            'de': ['heute', 'morgen', 'wo', 'was', 'wann', 'der', 'die', 'das'],
            'fr': ['où', 'quand', 'demain', 'ce', 'soir', 'le', 'la'],
            'es': ['dónde', 'cuándo', 'mañana', 'esta', 'noche', 'el', 'la'],
            'pt': ['onde', 'quando', 'amanhã', 'esta', 'noite', 'o', 'a'],
        }
        
        for lang, patterns in language_patterns.items():
            if any(word in text_lower for word in patterns):
                return lang
        
        return 'en'  # Default to English