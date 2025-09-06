"""
Session Module - Session and Context Management

Purpose:
    Provides session management and context building for stateful
    conversations and collaborative enhancement workflows.

Critical Components:
    - SessionManager: High-level session orchestration
    - ContextBuilder: Context assembly and enrichment

Dependencies:
    - Used by: API endpoints, conversation handlers
    - Depends on: Sessions/Conversations collections, Users collection
    - External: None
"""

from .session_manager import SessionManager

__all__ = ["SessionManager"]
