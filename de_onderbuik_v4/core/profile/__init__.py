"""
Profile Management Package - User Profile and Session Management

Purpose:
    Provides comprehensive user profile management with session-based
    identification, preference learning, and personalization features.

Critical Components:
    - ProfileManager: High-level profile orchestration
    - SessionManager: Simple session management for local development
    - PreferenceTracker: Implicit preference learning from behavior

Navigation Guide:
    1. Start with ProfileManager for user profile operations
    2. Use SessionManager for session-based identification
    3. PreferenceTracker for behavioral learning

Design Decisions:
    - Session-based identification for local development
    - No authentication required (simplified)
    - ChromaDB for all persistent storage
    - Privacy-first design with minimal data collection

Dependencies:
    - Used by: API endpoints, search personalization
    - Depends on: ChromaDB collections, user models
    - External: None (simplified for local dev)

Example Usage:
    from core.profile import ProfileManager
    
    manager = ProfileManager(db_manager)
    profile = await manager.create_or_get_profile(
        session_id="user-123",
        email="user@example.com"
    )
"""
