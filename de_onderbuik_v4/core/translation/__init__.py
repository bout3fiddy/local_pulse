"""
Translation module for fast language detection and translation.

This module provides <150ms translation for queries with aggressive caching,
pattern-based detection, and resilience patterns.

Supported Languages (8 total):
- English (en)
- Dutch (nl)
- German (de) 
- French (fr)
- Spanish (es)
- Portuguese (pt)
- Chinese (zh)
- Russian (ru)
"""

from .translation_shim import TranslationShim, TranslationResult
from .resilient_translator import ResilientTranslator, TranslationCache

__all__ = ['TranslationShim', 'TranslationResult', 'ResilientTranslator', 'TranslationCache']
