"""
Shared utilities and constants across the Local Pulse application.

This module contains code that is shared between multiple pipeline stages:
- Stage 2 (Organizer agent analysis)
- Stage 3 (Entity enrichment)
- Frontend (Display)

@summary: Shared utilities for consistency across pipeline stages
"""

from local_pulse.shared.entity_types import EntityType

__all__ = ["EntityType"]
