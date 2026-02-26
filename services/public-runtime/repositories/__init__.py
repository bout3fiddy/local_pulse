"""
Repositories module for database operations.

@summary: Provides repository classes for CRUD operations on database entities.
"""

from local_pulse.public_runtime.repositories.consent_repository import ConsentRepository
from local_pulse.public_runtime.repositories.event_query_repository import EventQueryRepository
from local_pulse.public_runtime.repositories.like_repository import LikeRepository
from local_pulse.public_runtime.repositories.poster_repository import PosterRepository
from local_pulse.public_runtime.repositories.profile_repository import ProfileRepository
from local_pulse.public_runtime.repositories.search_telemetry_repository import (
    SearchTelemetryRepository,
)

__all__ = [
    "EventQueryRepository",
    "LikeRepository",
    "PosterRepository",
    "ProfileRepository",
    "ConsentRepository",
    "SearchTelemetryRepository",
]
