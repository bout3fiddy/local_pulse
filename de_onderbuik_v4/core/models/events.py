"""
Event Model - Basic event data structure

Purpose:
    Define the basic event data structure used throughout the system.
    This is a simple model for the critical path implementation.

Critical Components:
    - EventModel: Basic event data structure

Design Decisions:
    - Keep it simple for the critical path
    - Will be expanded in later recipes

Dependencies:
    - Used by: Search engines, response generators
    - Depends on: None
"""

from dataclasses import dataclass
from typing import Dict, Any, Optional


@dataclass
class EventModel:
    """
    Basic event model for critical path.
    
    This is a minimal implementation for testing.
    Will be expanded with proper validation in production recipes.
    """
    id: str
    event_name: str
    date: str  # ISO format: YYYY-MM-DD
    time: Optional[str] = None
    venue: Optional[Dict[str, Any]] = None  # {name, city, address}
    price: Optional[Dict[str, Any]] = None  # {amount, currency}
    description: Optional[str] = None
    artists: Optional[list] = None