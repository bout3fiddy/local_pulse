"""Thin database access layer retained for the few reads the public runtime still needs."""

from local_pulse.pipeline.enrichment.repositories.base_repository import (
    BaseRepository,
    StatusUpdater,
)
from local_pulse.pipeline.enrichment.repositories.event_repository import EventRepository
from local_pulse.pipeline.enrichment.repositories.poster_repository import PosterRepository

__all__ = [
    "BaseRepository",
    "StatusUpdater",
    "EventRepository",
    "PosterRepository",
]
