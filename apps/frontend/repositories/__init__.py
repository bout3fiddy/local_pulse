"""
Repositories module for database operations.

@summary: Provides repository classes for CRUD operations on database entities.
Includes a generic partial update builder for consistent update handling.
"""

from apps.frontend.repositories.base import (
    PartialUpdateBuilder,
    UpdateField,
)
from apps.frontend.repositories.event_query_repository import EventQueryRepository
from apps.frontend.repositories.event_repository import EventRepository
from apps.frontend.repositories.like_repository import LikeRepository
from apps.frontend.repositories.performer_repository import PerformerRepository
from apps.frontend.repositories.poster_repository import PosterRepository
from apps.frontend.repositories.profile_repository import ProfileRepository
from apps.frontend.repositories.search_telemetry_repository import SearchTelemetryRepository

__all__ = [
    "PartialUpdateBuilder",
    "UpdateField",
    "EventQueryRepository",
    "EventRepository",
    "LikeRepository",
    "PerformerRepository",
    "PosterRepository",
    "ProfileRepository",
    "SearchTelemetryRepository",
]
