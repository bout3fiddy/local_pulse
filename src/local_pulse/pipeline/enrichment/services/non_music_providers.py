"""
Non-music enrichment providers for entity metadata.

Provides lightweight, low-cost enrichment for entities that are not served
by music-provider enrichment (websites, Instagram, Wikipedia, and event platforms).
"""

from local_pulse.pipeline.enrichment.scrapers.website_scraper_extract import _extract_meta
from local_pulse.pipeline.enrichment.services.non_music_event_platform_provider import (
    EventPlatformEnrichmentProvider,
)
from local_pulse.pipeline.enrichment.services.non_music_instagram_provider import (
    InstagramEnrichmentProvider,
)
from local_pulse.pipeline.enrichment.services.non_music_provider_common import (
    EVENT_PLATFORM_DOMAINS,
    MIN_ENTITY_NAME_LENGTH,
    _first_known_url,
)
from local_pulse.pipeline.enrichment.services.non_music_website_provider import (
    WebsiteMetadataEnrichmentProvider,
)
from local_pulse.pipeline.enrichment.services.non_music_wikipedia_provider import (
    WikipediaEnrichmentProvider,
)
from local_pulse.shared.url_validator import URLValidationError, async_safe_fetch

__all__ = [
    "EVENT_PLATFORM_DOMAINS",
    "MIN_ENTITY_NAME_LENGTH",
    "EventPlatformEnrichmentProvider",
    "InstagramEnrichmentProvider",
    "URLValidationError",
    "WebsiteMetadataEnrichmentProvider",
    "WikipediaEnrichmentProvider",
    "_extract_meta",
    "_first_known_url",
    "async_safe_fetch",
]
