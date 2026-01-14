"""
Enrichment Repositories - Database access layer.

These repositories encapsulate database operations to:
1. Eliminate code duplication between pre_enrichment and deep_enrichment
2. Provide a single source of truth for database access patterns
3. Enable easier testing through dependency injection
"""

from apps.pipeline.enrichment.repositories.base_repository import BaseRepository, StatusUpdater
from apps.pipeline.enrichment.repositories.compiler_repository import CompilerRepository
from apps.pipeline.enrichment.repositories.event_repository import EventRepository
from apps.pipeline.enrichment.repositories.poster_repository import PosterRepository
from apps.pipeline.enrichment.repositories.venue_repository import VenueRepository

__all__ = [
    "BaseRepository",
    "StatusUpdater",
    "CompilerRepository",
    "EventRepository",
    "PosterRepository",
    "VenueRepository",
]
