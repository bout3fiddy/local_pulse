"""
Collections Module - Core Data Collections

Purpose:
    Provides the core collections that form the foundation of
    De Onderbuik's data model, including session management and performance collections.

Critical Components:
    - EventsCollection: Event storage and retrieval
    - UsersCollection: User profile management
    - OrganizersCollection: Organizer and budget tracking
    - SessionsCollection: Active session management with TTL
    - ConversationsCollection: Chat history with semantic search
    - CacheCollection: High-performance response caching
    - AnalyticsCollection: Usage tracking and insights
    - QueueTrackerCollection: Job status monitoring

Dependencies:
    - Used by: API endpoints, background workers, session manager, performance layer
    - Depends on: ChromaDB manager, models
    - External: None
"""

from .events_collection import EventsCollection
from .users_collection import UsersCollection
from .organizers_collection import OrganizersCollection
from .sessions_collection import SessionsCollection
from .conversations_collection import ConversationsCollection
from .cache_collection import CacheCollection
from .analytics_collection import AnalyticsCollection
from .queue_tracker_collection import QueueTrackerCollection

__all__ = [
    "EventsCollection",
    "UsersCollection", 
    "OrganizersCollection",
    "SessionsCollection",
    "ConversationsCollection",
    "CacheCollection",
    "AnalyticsCollection", 
    "QueueTrackerCollection"
]
