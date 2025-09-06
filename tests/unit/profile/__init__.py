"""
Profile Management Tests Package

Purpose:
    Comprehensive test suite for user profile management components
    including ProfileManager, SessionMiddleware, and PreferenceTracker.

Test Coverage:
    - ProfileManager: Profile CRUD, session management, personalization
    - SessionMiddleware: Session creation, context injection, cookie handling
    - PreferenceTracker: Interaction tracking, preference inference, learning
    - Profile API: All endpoints, error handling, validation

Navigation Guide:
    1. test_profile_manager.py - Core profile operations
    2. test_session_middleware.py - Session and middleware tests
    3. test_preference_tracker.py - Preference learning tests
    4. test_profile_api.py - API endpoint tests

Test Strategy:
    - Unit tests with mocked dependencies
    - Integration tests with real ChromaDB
    - Performance tests for response times
    - Error handling and edge cases
"""
