"""
Collections Module - Core Data Collections

Purpose:
    Provides the core collections that form the foundation of
    De Onderbuik's data model, including session management and performance collections.

Critical Components:
    - EventsCollection: Event storage and retrieval
    - OrganizersCollection: Organizer and budget tracking
    - CacheCollection: High-performance response caching
    - AnalyticsCollection: Usage tracking and insights
    - QueueTrackerCollection: Job status monitoring

Dependencies:
    - Used by: API endpoints, background workers, session manager, performance layer
    - Depends on: ChromaDB manager, models
    - External: None
"""

from .analytics_collection import AnalyticsCollection
from .cache_collection import CacheCollection
from .events_collection import EventsCollection
from .organizers_collection import OrganizersCollection
from .queue_tracker_collection import QueueTrackerCollection

__all__ = [
    "EventsCollection",
    "OrganizersCollection",
    "CacheCollection",
    "AnalyticsCollection",
    "QueueTrackerCollection"
]
