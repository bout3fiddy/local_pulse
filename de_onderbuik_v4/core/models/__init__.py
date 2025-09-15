"""
Models Module - Core Data Models

Purpose:
    Provides all data models used throughout the system including
    events, users, and organizers with validation and serialization.

Critical Components:
    - EventModel: Complete event data structure
    - UserModel: User profile and preferences
    - OrganizerModel: Organizer profile with budget tracking

Dependencies:
    - Used by: Collections, API endpoints, workers
    - Depends on: Pydantic, datetime
    - External: None
"""

from .event_model import EventCategory, EventModel, EventStatus, PriceTier, PriceType
from .events import EventModel as LegacyEventModel  # Keep for backward compatibility
from .organizer_model import OrganizerModel
from .user_model import UserModel, UserPreferences

__all__ = [
    # New models (Recipe 007)
    "EventModel", "EventStatus", "EventCategory", "PriceType", "PriceTier",
    "UserModel", "UserPreferences",
    "OrganizerModel",
    # Legacy models
    "LegacyEventModel"
]
