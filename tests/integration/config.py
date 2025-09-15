"""
Integration Test Configuration - Test Environment Settings

Purpose:
    Centralized configuration for all integration tests including
    API endpoints, performance thresholds, and test behavior.

Critical Components:
    - IntegrationTestConfig: Main configuration class
    - PERFORMANCE_THRESHOLDS: SLA requirements
    - RETRY_CONFIG: Resilience settings
    - COST_LIMITS: Budget constraints

Navigation Guide:
    1. Start with IntegrationTestConfig for main settings
    2. See PERFORMANCE_THRESHOLDS for SLA requirements
    3. Check RETRY_CONFIG for resilience settings
    4. Review COST_LIMITS for budget management

Design Decisions:
    - Environment-based configuration for flexibility
    - Strict performance thresholds for quality
    - Preservation on failure for debugging
    - Trade-off: Disk usage vs. debugging capability

Dependencies:
    - Used by: All integration tests
    - Depends on: Environment variables
    - External: None
"""

import os
from dataclasses import dataclass


@dataclass
class IntegrationTestConfig:
    """Configuration for integration tests."""

    # API Configuration
    API_BASE_URL: str = os.getenv("TEST_API_URL", "http://localhost:8000")
    API_TIMEOUT: int = 30

    # Database Configuration
    DB_BASE_PATH: str = "./test_data/chromadb"
    DB_CLEANUP_AFTER_TEST: bool = True
    DB_PRESERVE_ON_FAILURE: bool = True

    # Performance Thresholds
    MAX_EXTRACTION_TIME: float = 10.0  # seconds
    MAX_ENRICHMENT_TIME: float = 15.0  # seconds
    MAX_SEARCH_TIME: float = 1.0       # seconds
    MAX_CONVERSATION_TURN: float = 3.0 # seconds

    # Cost Limits
    MAX_COST_PER_TEST: float = 0.10    # USD
    MAX_COST_PER_OPERATION: float = 0.05  # USD

    # Retry Configuration
    MAX_API_RETRIES: int = 3
    RETRY_DELAY: float = 2.0  # seconds
    RETRY_BACKOFF: float = 1.5  # exponential backoff multiplier

    # Snapshot Configuration
    ENABLE_SNAPSHOTS: bool = True
    SNAPSHOT_ON_FAILURE: bool = True
    SNAPSHOT_PATH: str = "./test_data/snapshots"

    # Test Behavior
    SKIP_EXPENSIVE_TESTS: bool = os.getenv("SKIP_EXPENSIVE_TESTS", "false").lower() == "true"
    PARALLEL_EXECUTION: bool = os.getenv("PARALLEL_TESTS", "true").lower() == "true"
    VERBOSE_LOGGING: bool = os.getenv("VERBOSE_TESTS", "false").lower() == "true"

    def validate(self) -> None:
        """Validate configuration values."""
        assert self.MAX_EXTRACTION_TIME > 0
        assert self.MAX_ENRICHMENT_TIME > 0
        assert self.MAX_SEARCH_TIME > 0
        assert self.MAX_COST_PER_TEST > 0
        assert self.MAX_API_RETRIES > 0


# Global configuration instance
CONFIG = IntegrationTestConfig()


# Performance thresholds for different poster types
POSTER_PERFORMANCE_THRESHOLDS = {
    "easy_example": {
        "extraction_time": 8.0,  # Simple poster should be fast
        "enrichment_time": 12.0,
        "search_time": 0.8,
        "cost_limit": 0.08
    },
    "funky_font": {
        "extraction_time": 12.0,  # Typography challenges take longer
        "enrichment_time": 15.0,
        "search_time": 1.0,
        "cost_limit": 0.10
    },
    "ambiguous_entity_name": {
        "extraction_time": 10.0,  # OCR challenges
        "enrichment_time": 15.0,
        "search_time": 1.0,
        "cost_limit": 0.09
    },
    "ambiguous_address": {
        "extraction_time": 10.0,  # Information conflicts
        "enrichment_time": 18.0,  # More enrichment needed
        "search_time": 1.2,
        "cost_limit": 0.12
    }
}


# Test data paths
TEST_POSTER_PATHS = {
    "catania_tattoo": "tests/example/easy_example.JPG",
    "vixel_ambiguity": "tests/example/ambiguous_entity_name.jpeg",
    "funky_fonts": "tests/example/funky_font.jpeg",
    "loose_ends_ambiguity": "tests/example/ambiguous_address.JPG",
    "elektron_festival": "tests/example/example_image.JPG",
    "friends_of_mem": "tests/example/funky_font_2.JPG"
}


# Expected API endpoints for testing
REQUIRED_ENDPOINTS = {
    "organizer_ingest": "/organizer/ingest",
    "job_status": "/organizer/ingest/{job_id}/status",
    "enrichment_trigger": "/enrichment/enrich/{event_id}",
    "chat_endpoint": "/api/v1/chat",
    # TODO: These endpoints need to be implemented
    "organizer_enhance": "/organizer/events/{event_id}/enhance",  # Missing
    "event_retrieval": "/events/{event_id}",  # Missing
    "job_details": "/organizer/ingest/{job_id}/details"  # Missing
}


# Test scenarios for different poster types
TEST_SCENARIOS = {
    "catania_tattoo": {
        "challenges": ["multi_day_event", "convention_format"],
        "expected_extractions": ["event_name", "dates", "location"],
        "search_queries": ["tattoo conventions", "catania events", "november 2025"]
    },
    "vixel_ambiguity": {
        "challenges": ["entity_occlusion", "name_disambiguation"],
        "expected_extractions": ["artist_name", "venue", "date", "price"],
        "search_queries": ["VIXEN band", "EP release", "Vogelfrei"]
    },
    "funky_fonts": {
        "challenges": ["typography_illegible", "artistic_fonts"],
        "expected_extractions": ["event_title", "artists", "date", "price"],
        "search_queries": ["electronic music", "september events", "GT 33"]
    },
    "loose_ends_ambiguity": {
        "challenges": ["address_conflict", "information_mixing"],
        "expected_extractions": ["band_name", "venue", "date"],
        "search_queries": ["LOOSE ENDS", "BETON-T", "punk concert"]
    }
}
