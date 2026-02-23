"""
Test constants to avoid magic values in assertions.

This module provides named constants for common test values to improve
readability and maintainability, addressing PLR2004 linting errors.
"""

# HTTP Status Codes
HTTP_OK = 200
HTTP_BAD_REQUEST = 400
HTTP_UNAUTHORIZED = 401
HTTP_NOT_FOUND = 404

# Timeouts (seconds)
DEFAULT_TIMEOUT = 30.0
CUSTOM_TIMEOUT = 60.0
OPENROUTER_TIMEOUT = 15.0
GOOGLE_PLACES_TIMEOUT = 15.0
GOOGLE_KG_TIMEOUT = 10.0
SPOTIFY_TIMEOUT = 30.0
TAVILY_TIMEOUT = 30.0

# API Limits
API_MAX_RESULTS = 20
DEFAULT_PAGE_SIZE = 10
MAX_BATCH_SIZE = 100
MAX_RESULT_COUNT = 20

# Test data values - Ratings
TEST_RATING = 4.2
TEST_RATING_COUNT = 1205

# Test data values - Coordinates
TEST_LATITUDE = 37.7956
TEST_LONGITUDE = -122.3936

# Test data values - Scores
TEST_SCORE_HIGH = 1000.0
TEST_SCORE_MEDIUM = 800.0
TEST_SCORE_LOW = 500.0
TEST_SCORE_095 = 0.95
TEST_SCORE_09 = 0.9
TEST_SCORE_07 = 0.7

# Test data values - Counts
EXPECTED_RESULT_COUNT_2 = 2
EXPECTED_RESULT_COUNT_3 = 3
EXPECTED_RESULT_COUNT_5 = 5
EXPECTED_RESULT_COUNT_6 = 6
EXPECTED_RESULT_COUNT_20 = 20

# Test data values - Years
TEST_YEAR_2025 = 2025
TEST_YEAR_2026 = 2026

# Test data values - Months
TEST_MONTH_DECEMBER = 12
TEST_MONTH_JANUARY = 1
TEST_MONTH_FEBRUARY = 2
TEST_MONTH_JUNE = 6

# Test data values - Days
TEST_DAY_5 = 5
TEST_DAY_10 = 10
TEST_DAY_15 = 15
TEST_DAY_19 = 19
TEST_DAY_20 = 20
TEST_DAY_28 = 28

# Test data values - Hours
TEST_HOUR_14 = 14
TEST_HOUR_20 = 20

# Test data values - Processing
PROCESSING_TIME_1_5 = 1.5
MAX_IMAGE_DIMENSION = 2048
ASPECT_RATIO_TOLERANCE = 0.01
MIN_PROMPT_LENGTH = 50

# Test data values - Content thresholds
MIN_AI_WORDS = 50
MIN_CONTENT_LENGTH = 200

# Test data values - Spotify
SPOTIFY_POPULARITY_85 = 85
SPOTIFY_POPULARITY_75 = 75
SPOTIFY_POPULARITY_65 = 65
SPOTIFY_POPULARITY_88 = 88
SPOTIFY_FOLLOWERS = 5234567
SPOTIFY_GENRE_COUNT = 4
SPOTIFY_DURATION_MS = 238266

# Test data values - Importance scores
IMPORTANCE_SCORE_HIGH = 0.9
IMPORTANCE_SCORE_MEDIUM = 0.7

# Test data values - Confidence scores
CONFIDENCE_SCORE_07 = 0.7

# Test data values - Cost estimates
COST_ESTIMATE_0_01 = 0.01
COST_ESTIMATE_0_05 = 0.05

# Test data values - Call counts
MIN_CALL_COUNT_1 = 1
MIN_CALL_COUNT_2 = 2

# Test data values - Time limits (seconds)
MAX_EXECUTION_TIME = 30

# Test data values - Percentages
PERCENTAGE_100 = 100
