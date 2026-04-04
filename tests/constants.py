"""
Test constants to avoid magic values in assertions.

This module provides named constants for common test values to improve
readability and maintainability, addressing PLR2004 linting errors.
"""

# HTTP Status Codes
HTTP_OK = 200
HTTP_UNAUTHORIZED = 401

# Test data values - Scores
TEST_SCORE_HIGH = 1000.0
TEST_SCORE_095 = 0.95
TEST_SCORE_09 = 0.9
TEST_SCORE_07 = 0.7

# Test data values - Processing
MIN_PROMPT_LENGTH = 50

# Timeouts (seconds)
DEFAULT_TIMEOUT = 30.0

# Test data values - Coordinates
TEST_LATITUDE = 37.7956
TEST_LONGITUDE = -122.3936
