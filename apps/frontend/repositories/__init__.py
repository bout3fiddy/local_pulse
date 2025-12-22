"""
Repositories module for database operations.

@summary: Provides repository classes for CRUD operations on database entities.
Includes a generic partial update builder for consistent update handling.
"""

from apps.frontend.repositories.base import (
    PartialUpdateBuilder,
    UpdateField,
)
from apps.frontend.repositories.event_repository import EventRepository
from apps.frontend.repositories.performer_repository import PerformerRepository

__all__ = [
    "PartialUpdateBuilder",
    "UpdateField",
    "EventRepository",
    "PerformerRepository",
]
