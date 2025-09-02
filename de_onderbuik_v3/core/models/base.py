"""
Base model classes for De Onderbuik v3

This module provides base classes and common functionality for all data models
in the system, ensuring consistent behavior and validation across the application.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

from datetime import datetime
from typing import Optional
import uuid

from pydantic import BaseModel, Field


class TimestampedModel(BaseModel):
    """
    Base model with automatic timestamp tracking.
    
    Provides created_at and updated_at fields that are automatically
    managed during creation and updates.
    """
    
    created_at: datetime = Field(
        default_factory=lambda: datetime.utcnow(),
        description="UTC timestamp when the record was created"
    )
    
    updated_at: Optional[datetime] = Field(
        default=None,
        description="UTC timestamp when the record was last updated"
    )
    
    def update_timestamp(self) -> None:
        """Update the updated_at timestamp to current UTC time."""
        self.updated_at = datetime.utcnow()


class IdentifiedModel(TimestampedModel):
    """
    Base model with UUID identifier and timestamps.
    
    Extends TimestampedModel to include a unique identifier that is
    automatically generated if not provided.
    """
    
    id: str = Field(
        default_factory=lambda: str(uuid.uuid4()),
        description="Unique identifier for the record"
    )
    
    model_config = {
        "json_encoders": {
            datetime: lambda v: v.isoformat() + "Z"
        }
    }
