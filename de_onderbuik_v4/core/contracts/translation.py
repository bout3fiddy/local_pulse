# core/contracts/translation.py

"""
Translation contracts - multilingual support with fallbacks.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional


class TranslationStatus(Enum):
    """Translation operation status."""
    SUCCESS = "success"
    CACHED = "cached"
    FALLBACK = "fallback"      # Using simpler model
    DISABLED = "disabled"      # Translation unavailable
    FAILED = "failed"

@dataclass
class TranslationResult:
    """Translation result with metadata."""
    original_text: str
    original_language: str
    translated_text: str
    target_language: str
    status: TranslationStatus
    confidence: float
    processing_time_ms: float
    needs_back_translation: bool

    def __post_init__(self):
        if not 0 <= self.confidence <= 1.0:
            raise ValueError(f"Confidence must be 0-1, got {self.confidence}")

class TranslationService(ABC):
    """Abstract translation service contract."""

    @abstractmethod
    async def translate_to_english(
        self,
        text: str,
        correlation_id: str = ""
    ) -> TranslationResult:
        """
        Translate input to English for processing.

        MUST handle model failures with graceful degradation.
        MUST cache results to reduce costs.
        MUST detect English input and pass through.
        """
        pass

    @abstractmethod
    async def translate_response(
        self,
        text: str,
        target_language: str,  # noqa: ARG002
        correlation_id: str = ""
    ) -> TranslationResult:
        """
        Translate response back to user language.

        MUST handle model failures by returning English.
        MUST preserve proper nouns and technical terms.
        """
        pass

    @abstractmethod
    async def health_check(self) -> dict[str, str]:
        """Check translation service health."""
        pass
