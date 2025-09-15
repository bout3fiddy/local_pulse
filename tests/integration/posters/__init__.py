"""
Poster Integration Tests

Purpose:
    Contains integration tests for specific poster images that test
    the complete pipeline from upload through enrichment to discovery.

Critical Components:
    - BasePosterTest: Abstract base class for poster tests
    - Poster-specific test classes for each challenging scenario
    - Real API endpoint testing with FastAPI TestClient

Navigation Guide:
    1. See base_poster_test.py for common functionality
    2. Check individual test_*.py files for specific scenarios
    3. Review challenging OCR cases for robustness testing

Design Decisions:
    - One test file per poster for clear organization
    - Real API testing instead of custom pipeline building
    - Challenging scenarios test system robustness
    - Trade-off: Test complexity vs. real-world validation

Dependencies:
    - Used by: Integration test suite
    - Depends on: FastAPI TestClient, test utilities
    - External: Real API services
"""
