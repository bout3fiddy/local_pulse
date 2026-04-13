"""
Base API Extractor - Abstract Base Class for External API Integration

Provides a common foundation for API extractors (e.g. Google Places).
Consolidates shared functionality like timeout handling and error patterns.
"""

import logging
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)

DEFAULT_API_TIMEOUT_SECONDS = 30.0


class ExtractorError(Exception):
    """Base exception for all extractor errors."""


class ConfigurationError(ExtractorError):
    """Raised when extractor configuration is invalid (missing API keys, etc.)."""


class APIRequestError(ExtractorError):
    """Raised when an API request fails (network, timeout, HTTP errors)."""


class BaseAPIExtractor(ABC):
    """Abstract base class for external API extractors."""

    def __init__(
        self,
        provider: str,
        timeout: float,
    ) -> None:
        self.provider = provider
        self.timeout = timeout
        logger.debug(
            "Initialized %s with timeout=%ss, provider=%s",
            self.__class__.__name__,
            timeout,
            provider,
        )

    @abstractmethod
    def _validate_config(self) -> None:
        """Validate extractor configuration. Raise ConfigurationError if invalid."""
