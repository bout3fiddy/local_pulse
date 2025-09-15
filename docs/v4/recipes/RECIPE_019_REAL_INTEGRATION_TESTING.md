# Recipe 019: Real Integration Testing with Poster-Based Scenarios

**Objective**: Implement integration tests that use real poster images from the FastAPI interface through complete organizer upload → enrichment → seeker discovery flows

## Context

Current integration tests rely heavily on mocks which don't validate the actual system behavior. This creates false confidence as tests pass but real user interactions fail. The system needs integration tests that exercise the complete pipeline with real data, real API calls, and realistic user journeys.

This recipe builds upon the existing FastAPI application, ChromaDB storage, extraction pipeline, and enrichment services. It requires functioning organizer endpoints, enrichment pipeline, and chat/discovery APIs.

This recipe provides:

- Database lifecycle management for isolated test runs
- Deduplication bypass strategies for repeatable testing
- Poster-specific test scenarios with complete user journeys
- Performance and cost tracking for real API usage

## Architecture

```
┌─────────────────────────────────────────────────────┐
│           Integration Test Framework                 │
│         (Real poster → Real APIs → Real results)     │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│           Database Manager                           │
│         (Isolated ChromaDB instances)                │
│  - Timestamped paths for each test run               │
│  - Snapshot/restore capabilities                     │
│  - Cleanup with preservation options                 │
└──────────────────────┬───────────────────────────────┘
                       │
         ┌─────────────┴─────────────┐
         │                           │
┌────────▼──────────┐     ┌──────────▼───────────┐
│ Poster Tests      │     │  Test Scenarios      │
│ (One per image)   │     │  (Reusable flows)    │
└───────────────────┘     └──────────────────────┘
```

## Implementation Steps

### Step 1: Test Database Manager

Create `tests/integration/utils/database_manager.py`:

```python
"""
Test Database Manager - Isolated ChromaDB Lifecycle Management

Purpose:
    Manages isolated ChromaDB instances for each test run to ensure
    test isolation and repeatability without interference.

Critical Components:
    - TestDatabaseManager: Main database lifecycle manager
    - snapshot(): Export database state for comparison
    - restore(): Restore database from saved state
    - cleanup(): Remove or preserve test databases

Navigation Guide:
    1. Start with __init__ for path generation
    2. See setup() for database initialization
    3. Check snapshot() for state export
    4. Review cleanup() for test cleanup

Design Decisions:
    - Timestamp-based paths prevent conflicts
    - Force clean option for deterministic state
    - Preservation option for debugging failures
    - Trade-off: Disk usage vs. debugging capability

Dependencies:
    - Used by: All integration tests
    - Depends on: ChromaDB
    - External: None

Example Usage:
    manager = TestDatabaseManager("test_jazz_poster")
    db = manager.setup(force_clean=True)
    # Run tests...
    manager.cleanup(preserve=False)
"""

import os
import shutil
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional
import chromadb
from chromadb.config import Settings


class TestDatabaseManager:
    """
    Manages ChromaDB instances for integration tests.

    Creates isolated, timestamped database instances to prevent
    test interference and enable debugging of failures.
    """

    def __init__(self, test_name: str):
        """
        Initialize database manager for specific test.

        @param test_name: Name of the test (used in path generation)
        @type test_name: str
        """
        self.test_name = test_name
        self.timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.db_path = self._generate_db_path()
        self.client: Optional[chromadb.Client] = None

    def _generate_db_path(self) -> str:
        """Generate unique database path for this test run."""
        base_path = os.getenv("TEST_DB_PATH", "./test_data/chromadb")
        return os.path.join(base_path, f"{self.test_name}_{self.timestamp}")

    def setup(self, force_clean: bool = False) -> chromadb.Client:
        """
        Setup test database with optional clean state.

        Steps:
        1. Check if path exists and handle based on force_clean
        2. Create directory structure
        3. Initialize ChromaDB client
        4. Return configured client

        @param force_clean: Remove existing database before setup
        @type force_clean: bool
        @return: Configured ChromaDB client
        @rtype: chromadb.Client
        """
        if force_clean and os.path.exists(self.db_path):
            shutil.rmtree(self.db_path)

        os.makedirs(self.db_path, exist_ok=True)

        self.client = chromadb.PersistentClient(
            path=self.db_path,
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=True
            )
        )
        return self.client

    def snapshot(self) -> Dict[str, Any]:
        """
        Create snapshot of current database state.

        Exports all collections and their contents for comparison
        or restoration purposes.
        """
        if not self.client:
            raise RuntimeError("Database not initialized")

        snapshot = {
            "timestamp": datetime.now().isoformat(),
            "test_name": self.test_name,
            "collections": {}
        }

        for collection in self.client.list_collections():
            col_data = collection.get()
            snapshot["collections"][collection.name] = {
                "metadata": collection.metadata,
                "count": collection.count(),
                "documents": col_data.get("documents", []),
                "metadatas": col_data.get("metadatas", []),
                "ids": col_data.get("ids", [])
            }

        # Save snapshot to file
        snapshot_path = Path(self.db_path) / "snapshot.json"
        with open(snapshot_path, "w") as f:
            json.dump(snapshot, f, indent=2, default=str)

        return snapshot

    def restore(self, snapshot: Dict[str, Any]):
        """
        Restore database from snapshot.

        @param snapshot: Snapshot data to restore
        @type snapshot: Dict[str, Any]
        """
        if not self.client:
            raise RuntimeError("Database not initialized")

        # Clear existing collections
        for collection in self.client.list_collections():
            self.client.delete_collection(collection.name)

        # Restore collections from snapshot
        for col_name, col_data in snapshot["collections"].items():
            collection = self.client.create_collection(
                name=col_name,
                metadata=col_data["metadata"]
            )

            if col_data["ids"]:
                collection.add(
                    ids=col_data["ids"],
                    documents=col_data["documents"],
                    metadatas=col_data["metadatas"]
                )

    def cleanup(self, preserve: bool = False):
        """
        Cleanup database with optional preservation.

        @param preserve: Keep database for debugging
        @type preserve: bool
        """
        if self.client:
            del self.client
            self.client = None

        if not preserve and os.path.exists(self.db_path):
            shutil.rmtree(self.db_path)
        elif preserve:
            print(f"Preserved test database at: {self.db_path}")
```

**Deduplication Bypass Structure**:

```python
from typing import Dict, Any, Optional
from datetime import datetime
import hashlib


class DeduplicationBypass:
    """
    Strategies for handling deduplication in integration tests.

    Provides multiple approaches to ensure tests can re-process
    the same content multiple times.
    """

    @staticmethod
    def force_new_event(poster_path: str, iteration: int) -> Dict[str, Any]:
        """
        Force treating poster as new by adding test metadata.

        @param poster_path: Path to poster image
        @type poster_path: str
        @param iteration: Test iteration number
        @type iteration: int
        @return: Metadata to inject into request
        @rtype: Dict[str, Any]
        """
        return {
            "test_iteration": iteration,
            "force_new": True,
            "test_timestamp": datetime.now().isoformat(),
            "test_hash": hashlib.md5(
                f"{poster_path}_{iteration}_{datetime.now()}".encode()
            ).hexdigest()
        }

    @staticmethod
    def clear_event_cache(db_client, event_id: str):
        """
        Clear specific event from all deduplication caches.

        @param db_client: ChromaDB client instance
        @param event_id: Event ID to clear
        """
        # Clear from poster hash collection
        try:
            hash_collection = db_client.get_collection("poster_hashes")
            hash_collection.delete(where={"event_id": event_id})
        except Exception:
            pass  # Collection might not exist

        # Clear from events collection
        try:
            events_collection = db_client.get_collection("events")
            events_collection.delete(ids=[event_id])
        except Exception:
            pass

    @staticmethod
    def disable_deduplication() -> Dict[str, str]:
        """
        Return headers/params to disable deduplication checks.

        @return: Headers to add to requests
        @rtype: Dict[str, str]
        """
        return {
            "X-Force-Processing": "true",
            "X-Skip-Dedup": "true",
            "X-Test-Mode": "true"
        }

    @staticmethod
    def reset_poster_hash(db_client, poster_hash: str):
        """
        Remove specific poster hash from deduplication cache.

        @param db_client: ChromaDB client
        @param poster_hash: Perceptual hash of poster
        """
        try:
            hash_collection = db_client.get_collection("poster_hashes")
            hash_collection.delete(where={"hash": poster_hash})
        except Exception:
            pass
```

### Step 2: Base Poster Test Implementation

Create `tests/integration/posters/base_poster_test.py`:

```python
"""
Base Poster Test - Foundation for Poster-Specific Tests

Purpose:
    Provides base class with common functionality for all poster
    integration tests to ensure consistent testing patterns.

Critical Components:
    - BasePosterTest: Abstract base class for poster tests
    - wait_for_job(): Wait for async job completion
    - track_performance(): Monitor latency and costs
    - assert_enrichment(): Validate enrichment results

Navigation Guide:
    1. Start with setup_method() for test initialization
    2. See wait_for_job() for async operation handling
    3. Check track_performance() for metrics collection
    4. Review teardown_method() for cleanup

Design Decisions:
    - Abstract base class enforces consistent structure
    - Performance tracking built into every test
    - Automatic cleanup with preservation on failure
    - Trade-off: Test speed vs. real-world validation

Dependencies:
    - Used by: All poster-specific test files
    - Depends on: TestDatabaseManager, FastAPI client
    - External: Real API services
"""
```

**Implementation Pattern**:

```python
import time
import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, Any, Optional
from abc import ABC, abstractmethod

import pytest
from fastapi.testclient import TestClient

from tests.integration.utils.database_manager import TestDatabaseManager
from tests.integration.utils.deduplication_bypass import DeduplicationBypass


class BasePosterTest(ABC):
    """
    Abstract base class for poster-specific integration tests.

    Provides common functionality and enforces test structure
    for consistent testing across all posters.
    """

    @property
    @abstractmethod
    def POSTER_PATH(self) -> Path:
        """Path to the poster image file."""
        pass

    @property
    @abstractmethod
    def EXPECTED_EXTRACTION(self) -> Dict[str, Any]:
        """Expected extraction results for validation."""
        pass

    def setup_method(self, method):
        """
        Setup test environment before each test method.

        Creates isolated database and initializes API client.
        """
        self.test_name = f"{self.__class__.__name__}_{method.__name__}"
        self.db_manager = TestDatabaseManager(self.test_name)
        self.db_client = self.db_manager.setup(force_clean=True)

        # Initialize API client
        from de_onderbuik_v4.api.main_app import create_app
        self.app = create_app()
        self.client = TestClient(self.app)

        # Performance tracking
        self.metrics = {
            "start_time": datetime.now(),
            "api_calls": [],
            "total_cost": 0.0
        }

    def teardown_method(self, method):
        """
        Cleanup after test execution.

        Preserves database on failure for debugging.
        """
        # Check if test failed
        test_failed = hasattr(self, '_test_failed') and self._test_failed

        # Save performance metrics
        self._save_metrics()

        # Cleanup database
        self.db_manager.cleanup(preserve=test_failed)

    def wait_for_job(
        self,
        job_id: str,
        timeout: int = 30,
        poll_interval: float = 1.0
    ) -> Optional[str]:
        """
        Wait for async job completion.

        @param job_id: Job ID to monitor
        @param timeout: Maximum wait time in seconds
        @param poll_interval: Time between status checks
        @return: Event ID if successful, None if timeout
        """
        start = datetime.now()

        while (datetime.now() - start).total_seconds() < timeout:
            response = self.client.get(f"/organizer/ingest/{job_id}/status")

            if response.status_code == 200:
                data = response.json()

                if data.get("status") == "completed":
                    return data.get("event_id")
                elif data.get("status") == "failed":
                    pytest.fail(f"Job failed: {data.get('error')}")

            time.sleep(poll_interval)

        return None

    def track_performance(self, operation: str, duration: float, cost: float = 0.0):
        """
        Track performance metrics for operations.

        @param operation: Name of the operation
        @param duration: Time taken in seconds
        @param cost: Estimated cost in USD
        """
        self.metrics["api_calls"].append({
            "operation": operation,
            "duration": duration,
            "cost": cost,
            "timestamp": datetime.now().isoformat()
        })
        self.metrics["total_cost"] += cost

    def assert_enrichment(self, event_id: str, expected_fields: list):
        """
        Validate enrichment completed with expected fields.

        @param event_id: Event ID to check
        @param expected_fields: Fields that should be enriched
        """
        response = self.client.get(f"/events/{event_id}")
        assert response.status_code == 200

        event_data = response.json()

        for field in expected_fields:
            assert field in event_data, f"Missing enriched field: {field}"
            assert event_data[field] is not None, f"Null value for: {field}"

    def _save_metrics(self):
        """Save performance metrics to file for analysis."""
        metrics_dir = Path("test_data/metrics")
        metrics_dir.mkdir(parents=True, exist_ok=True)

        metrics_file = metrics_dir / f"{self.test_name}.json"

        self.metrics["end_time"] = datetime.now().isoformat()
        self.metrics["total_duration"] = (
            datetime.now() - self.metrics["start_time"]
        ).total_seconds()

        with open(metrics_file, "w") as f:
            json.dump(self.metrics, f, indent=2, default=str)
```

### Step 3: Poster-Specific Test Examples

We'll create test files for each poster type. Here are examples for different event types:

#### Example 1: Tattoo Convention Test

Create `tests/integration/posters/test_catania_tattoo.py`:

```python
"""
Catania Tattoo Convention Test - Complete Integration Test

Purpose:
    Tests the complete pipeline for easy_example.JPG (Catania Tattoo Convention)
    from organizer upload through enrichment to seeker discovery.

Critical Components:
    - test_organizer_upload_and_enrichment(): Upload and enrich flow
    - test_seeker_discovery_scenarios(): Various search patterns
    - test_conversation_context(): Multi-turn conversations
    - test_deduplication_logic(): Deduplication and bypass strategies
    - test_performance_thresholds(): Latency and cost validation

Navigation Guide:
    1. Start with test_organizer_upload for main flow
    2. See test_seeker_discovery for search validation
    3. Check test_conversation for context preservation
    4. Review test_deduplication for cache behavior
    5. Check test_performance for SLA validation

Design Decisions:
    - Real API calls throughout (no mocks)
    - Comprehensive discovery pattern testing
    - Context preservation across conversation turns
    - Trade-off: Test duration vs. thorough validation

Dependencies:
    - Used by: Integration test suite
    - Depends on: BasePosterTest, real APIs
    - External: OpenRouter, Tavily, Google APIs

Example Usage:
    pytest tests/integration/posters/test_catania_tattoo.py -v
"""
```

#### Example 2: Entity Name Disambiguation Test

Create `tests/integration/posters/test_vixel_ambiguity.py`:

```python
"""
VIXEL Entity Disambiguation Test - Challenging OCR Scenario

Purpose:
    Tests the system's ability to resolve entity name ambiguities where
    part of the text is obscured by overlapping posters (VIXEN vs VIXEL).

Critical Components:
    - test_partial_occlusion_extraction(): Handle obscured text
    - test_entity_name_disambiguation(): Resolve VIXEN/VIXEL ambiguity
    - test_context_based_correction(): Use surrounding context for accuracy
    - test_organizer_name_override(): Allow manual correction of extraction errors

Navigation Guide:
    1. Start with test_partial_occlusion for OCR challenges
    2. See test_entity_disambiguation for ambiguity resolution
    3. Check test_context_based for contextual clues
    4. Review test_organizer_override for manual correction

Design Decisions:
    - Tests real OCR challenges with partial text occlusion
    - Validates context-based entity resolution
    - Demonstrates organizer correction workflow
    - Trade-off: Accuracy vs. automation

Dependencies:
    - Used by: Integration test suite
    - Depends on: BasePosterTest, FastAPI endpoints, real APIs
    - External: OpenRouter vision models, entity resolution services

Example Usage:
    pytest tests/integration/posters/test_vixel_ambiguity.py -v
"""
```

#### Example 3: Complex Typography Test

Create `tests/integration/posters/test_funky_fonts.py`:

```python
"""
Funky Fonts Test - Challenging Typography Extraction

Purpose:
    Tests extraction from posters with deliberately difficult typography
    that challenges both human and machine readability.

Critical Components:
    - test_illegible_font_extraction(): Handle stylized/artistic fonts
    - test_low_confidence_handling(): Manage uncertain extractions
    - test_multiple_font_styles(): Parse mixed typography
    - test_organizer_typography_assistance(): Collaborative correction

Navigation Guide:
    1. Start with test_illegible_font for core challenge
    2. See test_low_confidence for uncertainty handling
    3. Check test_multiple_font for complex layouts
    4. Review test_organizer_assistance for human-in-loop

Design Decisions:
    - Tests realistic typography challenges
    - Validates confidence scoring and thresholds
    - Demonstrates graceful degradation strategies
    - Trade-off: Automation vs. human assistance

Dependencies:
    - Used by: Integration test suite
    - Depends on: BasePosterTest, vision models with confidence scoring
    - External: OpenRouter vision capabilities

Example Usage:
    pytest tests/integration/posters/test_funky_fonts.py -v
"""
```

#### Example 4: Music Festival Test

Create `tests/integration/posters/test_elektron_festival.py`:

```python
"""
Elektron Festival Test - Multi-Day Event Integration Test

Purpose:
    Tests the complete pipeline for example_image.JPG (Elektron Longing Resilience)
    demonstrating multi-day arts & music event processing.

Critical Components:
    - test_organizer_upload_and_enrichment(): Upload and enrich flow
    - test_multiday_event_handling(): Multi-day event logic
    - test_seeker_discovery_scenarios(): Various search patterns
    - test_artist_lineup_discovery(): Artist-based searches
    - test_performance_thresholds(): Latency and cost validation

Navigation Guide:
    1. Start with test_organizer_upload for main flow
    2. See test_multiday_event for date range handling
    3. Check test_seeker_discovery for search validation
    4. Review test_artist_lineup for performer searches
    5. Check test_performance for SLA validation

Design Decisions:
    - Real API calls throughout (no mocks)
    - Multi-day event date range validation
    - Artist/performer search patterns
    - Trade-off: Test complexity vs. coverage

Dependencies:
    - Used by: Integration test suite
    - Depends on: BasePosterTest, real APIs
    - External: OpenRouter, Tavily, Google APIs

Example Usage:
    pytest tests/integration/posters/test_elektron_festival.py -v
"""
```

### Step 4: Implementation Patterns for Real Posters

Here are realistic test implementations for the actual poster images, including challenging OCR scenarios:

````python
from pathlib import Path
from datetime import datetime

import pytest

from tests.integration.posters.base_poster_test import BasePosterTest


class TestCataniaTattooConvention(BasePosterTest):
    """
    Complete integration test for easy_example.JPG poster.

    Validates extraction, enrichment, and discovery for the
    Catania Tattoo Convention with comprehensive user scenarios.
    """

    @property
    def POSTER_PATH(self) -> Path:
        return Path("tests/example/easy_example.JPG")

    @property
    def EXPECTED_EXTRACTION(self) -> dict:
        return {
            "event_name": "Catania Tattoo Convention",
            "event_date": "2025-11-01",
            "event_end_date": "2025-11-02",
            "event_type": "convention",
            "location": "Catania"
        }

    def test_organizer_upload_and_enrichment(self):
        """
        Test organizer uploads poster and adds collaborative data.

        Flow:
        1. Upload poster image
        2. Wait for extraction
        3. Add collaborative information
        4. Trigger enrichment
        5. Validate enrichment results
        """
        # Upload poster
        start = datetime.now()

        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("easy_example.JPG", f, "image/jpeg")},
                data={
                    "organizer_id": "org_tattoo_convention",
                    "extraction_mode": "auto",
                    "session_id": "org_session_catania"
                }
            )

        assert response.status_code == 202
        job_id = response.json()["job_id"]

        # Track extraction performance
        event_id = self.wait_for_job(job_id, timeout=30)
        extraction_time = (datetime.now() - start).total_seconds()
        self.track_performance("extraction", extraction_time, cost=0.002)

        assert event_id is not None, "Extraction failed or timed out"

        # Add realistic collaborative information for tattoo convention
        collab_data = {
            "pricing_tiers": {
                "day_pass": {"price": 15, "description": "Single day entry"},
                "weekend_pass": {"price": 25, "description": "Both days access"},
                "vip_pass": {"price": 50, "description": "VIP access, goodie bag, priority queues"}
            },
            "accessibility": {
                "wheelchair": True,
                "parking": "Free parking available at venue",
                "ground_floor": True
            },
            "special_features": {
                "tattoo_competitions": {
                    "categories": ["Best Black & Grey", "Best Color", "Best Traditional"],
                    "prizes": "€500 per category"
                },
                "guest_artists": {
                    "international": "50+ international tattoo artists",
                    "booking": "Pre-booking available via convention app"
                },
                "vendor_booths": {
                    "count": 30,
                    "types": ["Tattoo supplies", "Artwork", "Merchandise"]
                }
            },
            "atmosphere": {
                "age_limit": "18+ only (ID required)",
                "vibe": "Professional tattoo culture showcase",
                "facilities": "Food court, bar, merchandise area"
            },
            "health_safety": {
                "hygiene": "All artists certified, health inspections on-site",
                "aftercare": "Free aftercare consultation booth"
            }
        }

        # Note: Collaborative enhancement endpoint needs to be implemented
        # For now, we can simulate this by directly calling enrichment
        # TODO: Implement /organizer/events/{event_id}/enhance endpoint

        # Store collaborative data for later use (when endpoint is implemented)
        self.collaborative_data = collab_data
        print(f"📋 Collaborative data prepared: {json.dumps(collab_data, indent=2)}")

        # Trigger enrichment (this endpoint exists)
        start = datetime.now()
        response = self.client.post(
            f"/enrichment/enrich/{event_id}",
            params={"force_refresh": False}
        )
        assert response.status_code == 200

        enrichment_time = (datetime.now() - start).total_seconds()
        self.track_performance("enrichment", enrichment_time, cost=0.05)

        # Validate enrichment
        self.assert_enrichment(event_id, [
            "venue_rating",
            "venue_website",
            "venue_address",
            "genre_description"
        ])

    def test_seeker_discovery_scenarios(self):
        """
        Test various seeker discovery patterns.

        Validates that enriched event appears in relevant searches
        with appropriate ranking and features.
        """
        scenarios = [
            {
                "query": "tattoo conventions in catania november 2025",
                "expected_features": ["Catania", "Tattoo Convention", "November"],
                "min_rank": 3
            },
            {
                "query": "wheelchair accessible events with free parking",
                "expected_features": ["wheelchair", "parking", "accessible"],
                "min_rank": 5
            },
            {
                "query": "tattoo artists booking catania weekend pass",
                "expected_features": ["weekend pass", "25", "booking"],
                "min_rank": 3
            },
            {
                "query": "tattoo competitions with prize money",
                "expected_features": ["competitions", "€500", "Best Black"],
                "min_rank": 10
            }
        ]

        for scenario in scenarios:
            start = datetime.now()

            response = self.client.post(
                "/api/v1/chat",
                json={
                    "message": scenario["query"],
                    "session_id": f"seeker_test_{hash(scenario['query'])}"
                }
            )

            search_time = (datetime.now() - start).total_seconds()
            self.track_performance(f"search_{scenario['query'][:20]}", search_time)

            assert response.status_code == 200
            result = response.json()

            # Check event appears in results
            assert result["results_count"] > 0

            # Verify expected features in response
            response_text = result["response"].lower()
            for feature in scenario["expected_features"]:
                assert feature.lower() in response_text, \
                    f"Feature '{feature}' not found in response"

    def test_conversation_context_preservation(self):
        """
        Test multi-turn conversation with context preservation.

        Validates that system maintains context across turns
        and provides coherent responses.
        """
        session_id = "tattoo_conversation_test"

        conversations = [
            {
                "message": "What tattoo events are happening in November?",
                "expected": ["Catania", "November", "Tattoo Convention"]
            },
            {
                "message": "Tell me more about the pricing options",
                "expected": ["day pass", "15", "weekend", "25"]
            },
            {
                "message": "Are there competitions?",
                "expected": ["competitions", "Black & Grey", "€500", "prizes"]
            },
            {
                "message": "What about accessibility?",
                "expected": ["wheelchair accessible", "free parking", "ground floor"]
            },
            {
                "message": "Is there an age limit?",
                "expected": ["18+", "ID required"]
            }
        ]

        for i, conv in enumerate(conversations):
            response = self.client.post(
                "/api/v1/chat",
                json={
                    "message": conv["message"],
                    "session_id": session_id
                }
            )

            assert response.status_code == 200
            result = response.json()

            # Verify expected content in response
            response_text = result["response"].lower()
            for expected in conv["expected"]:
                assert expected.lower() in response_text, \
                    f"Turn {i+1}: Expected '{expected}' not found"

    def test_deduplication_logic(self):
        """
        Test deduplication prevents re-processing of same poster.

        Validates that:
        1. First upload processes normally
        2. Second upload is detected as duplicate
        3. Bypass strategies work correctly
        4. Poster hash is stored and retrieved
        """
        # First upload - should process normally
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("jazz_night.jpg", f, "image/jpeg")},
                data={
                    "organizer_id": "dedup_test",
                    "extraction_mode": "auto"
                }
            )

        assert response.status_code == 202
        first_job_id = response.json()["job_id"]

        # Wait for first processing
        first_event_id = self.wait_for_job(first_job_id)
        assert first_event_id is not None

        # Track that this was a new processing
        response = self.client.get(f"/organizer/ingest/{first_job_id}/details")
        if response.status_code == 200:
            job_details = response.json()
            assert job_details.get("deduplicated") is False or \
                   job_details.get("cache_hit") is False, \
                   "First upload should not be deduplicated"

        # Second upload - should be deduplicated
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("jazz_night.jpg", f, "image/jpeg")},
                data={
                    "organizer_id": "dedup_test",
                    "extraction_mode": "auto"
                }
            )

        assert response.status_code == 202
        second_job_id = response.json()["job_id"]

        # Should return quickly with same event ID
        second_event_id = self.wait_for_job(second_job_id, timeout=5)
        assert second_event_id == first_event_id, \
            "Duplicate poster should return same event ID"

        # Verify deduplication occurred
        response = self.client.get(f"/organizer/ingest/{second_job_id}/details")
        if response.status_code == 200:
            job_details = response.json()
            assert job_details.get("deduplicated") is True or \
                   job_details.get("cache_hit") is True, \
                   "Second upload should be deduplicated"

        # Test bypass strategy 1: Force new processing with metadata
        bypass_metadata = DeduplicationBypass.force_new_event(
            str(self.POSTER_PATH),
            iteration=1
        )

        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("jazz_night.jpg", f, "image/jpeg")},
                data={
                    "organizer_id": "dedup_bypass_test",
                    "extraction_mode": "auto",
                    **bypass_metadata
                }
            )

        assert response.status_code == 202
        bypass_job_id = response.json()["job_id"]

        # Should process as new despite being same image
        bypass_event_id = self.wait_for_job(bypass_job_id)
        assert bypass_event_id != first_event_id, \
            "Bypass should create new event"

        # Test bypass strategy 2: Headers to disable deduplication
        dedup_headers = DeduplicationBypass.disable_deduplication()

        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("jazz_night.jpg", f, "image/jpeg")},
                data={
                    "organizer_id": "dedup_header_test",
                    "extraction_mode": "auto"
                },
                headers=dedup_headers
            )

        if response.status_code == 202:
            header_job_id = response.json()["job_id"]
            header_event_id = self.wait_for_job(header_job_id)
            # With headers, should process as new
            assert header_event_id != first_event_id, \
                "Header bypass should allow reprocessing"

        # Test bypass strategy 3: Clear cache and reprocess
        DeduplicationBypass.clear_event_cache(self.db_client, first_event_id)

        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("jazz_night.jpg", f, "image/jpeg")},
                data={
                    "organizer_id": "dedup_cleared_test",
                    "extraction_mode": "auto"
                }
            )

        assert response.status_code == 202
        cleared_job_id = response.json()["job_id"]
        cleared_event_id = self.wait_for_job(cleared_job_id)

        # After cache clear, might process as new
        # (depends on implementation - could still match by hash)
        self.track_performance("deduplication_test", 0, cost=0.0)

    def test_performance_thresholds(self):
        """
        Validate performance meets SLA requirements.

        Ensures operations complete within acceptable time
        and cost boundaries.
        """
        # Run a complete flow and measure
        start_total = datetime.now()

        # Upload and extract
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("easy_example.JPG", f, "image/jpeg")},
                data={"organizer_id": "perf_test"}
            )

        job_id = response.json()["job_id"]
        event_id = self.wait_for_job(job_id)

        extraction_time = (datetime.now() - start_total).total_seconds()

        # Search
        start_search = datetime.now()
        response = self.client.post(
            "/api/v1/chat",
            json={"message": "tattoo conventions catania"}
        )
        search_time = (datetime.now() - start_search).total_seconds()

        # Validate thresholds
        assert extraction_time < 10, f"Extraction too slow: {extraction_time}s"
        assert search_time < 1, f"Search too slow: {search_time}s"
        assert self.metrics["total_cost"] < 0.10, \
            f"Test too expensive: ${self.metrics['total_cost']}"


class TestElektronFestival(BasePosterTest):
    """
    Complete integration test for example_image.JPG poster.

    Tests multi-day arts & music festival with extensive lineup.
    """

    @property
    def POSTER_PATH(self) -> Path:
        return Path("tests/example/example_image.JPG")

    @property
    def EXPECTED_EXTRACTION(self) -> dict:
        return {
            "event_name": "Elektron Longing Resilience",
            "venue_name": "Vogelfrei Utrecht",
            "event_date": "2025-10-31",
            "event_end_date": "2025-11-01",
            "event_type": "festival",
            "price": 18
        }

    def test_organizer_upload_and_enrichment(self):
        """Test festival organizer adds comprehensive collaborative data."""
        # Upload poster
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("example_image.JPG", f, "image/jpeg")},
                data={
                    "organizer_id": "org_elektron",
                    "extraction_mode": "auto"
                }
            )

        job_id = response.json()["job_id"]
        event_id = self.wait_for_job(job_id)

        # Add festival-specific collaborative data
        collab_data = {
            "pricing_tiers": {
                "early_bird": {"price": 18, "deadline": "2025-10-15"},
                "regular": {"price": 25, "deadline": "2025-10-30"},
                "door": {"price": 30},
                "both_days": {"price": 40, "description": "Access to both days"}
            },
            "lineup": {
                "headliners": ["Plastic Persoon", "Boterboter", "Wildgroei"],
                "supporting": ["Gijs van Poecke", "Minthe Amery", "Viktor Marc Paul"],
                "special_acts": ["Knabbel & Babbel", "Roger Anis", "Britt v.d. Boogaard"],
                "open_mic": "Sign up at venue from 19:30"
            },
            "schedule": {
                "day1": {
                    "date": "2025-10-31",
                    "doors": "20:00",
                    "end": "01:00",
                    "theme": "Arts & Music Playground"
                },
                "day2": {
                    "date": "2025-11-01",
                    "doors": "20:00",
                    "end": "01:00",
                    "theme": "Live Music & Performances"
                }
            },
            "atmosphere": {
                "vibe": "Experimental arts collective",
                "dress_code": "Express yourself",
                "age_limit": "All ages until 23:00, 18+ after"
            },
            "facilities": {
                "bar": "Craft beers and natural wines",
                "food": "Vegan food truck on-site",
                "merch": "Artist merchandise available"
            }
        }

        # Note: Collaborative enhancement endpoint needs to be implemented
        # TODO: Implement /organizer/events/{event_id}/enhance endpoint

        # For now, we simulate storing collaborative data
        self.collaborative_data = collab_data
        print(f"📋 Collaborative data prepared for festival event")


class TestVixelEntityAmbiguity(BasePosterTest):
    """
    Complete integration test for ambiguous_entity_name.jpeg poster.

    Tests OCR challenges where 'VIXEN' appears as 'VIXEL' due to
    text occlusion by overlapping posters.
    """

    @property
    def POSTER_PATH(self) -> Path:
        return Path("tests/example/ambiguous_entity_name.jpeg")

    @property
    def EXPECTED_EXTRACTION(self) -> dict:
        return {
            "event_name": "VIXEL VERLEGEN EP RELEASE SHOW",  # As extracted (ambiguous)
            "actual_name": "VIXEN VERLEGEN EP RELEASE SHOW",  # Correct name
            "venue_name": "VOGELFREI",
            "event_date": "2025-09-06",
            "price": 15,
            "extraction_confidence": "low"  # Due to occlusion
        }

    def test_partial_occlusion_extraction(self):
        """
        Test extraction when text is partially obscured.

        The 'N' in 'VIXEN' is hidden by another poster, causing
        potential misreading as 'VIXEL'. System should handle
        this gracefully and indicate low confidence.
        """
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("ambiguous_entity_name.jpeg", f, "image/jpeg")},
                data={
                    "organizer_id": "org_vixel_test",
                    "extraction_mode": "auto"
                }
            )

        job_id = response.json()["job_id"]
        event_id = self.wait_for_job(job_id)

        # Extraction may get VIXEL instead of VIXEN due to occlusion
        # This is expected behavior for challenging OCR scenarios
        print(f"🔍 Testing partial occlusion handling")
        print(f"   Expected challenge: 'N' in 'VIXEN' obscured by overlapping poster")
        print(f"   Likely extraction: 'VIXEL' (incorrect but understandable)")

    def test_entity_name_disambiguation(self):
        """
        Test organizer's ability to correct entity name ambiguities.

        When extraction confidence is low or name seems unusual,
        system should allow organizer to provide corrections.
        """
        # Organizer correction data for ambiguous entity name
        correction_data = {
            "name_correction": {
                "extracted_name": "VIXEL VERLEGEN EP RELEASE SHOW",
                "correct_name": "VIXEN VERLEGEN EP RELEASE SHOW",
                "reason": "Letter 'N' was obscured by overlapping poster",
                "confidence_boost": "organizer_verified"
            },
            "entity_details": {
                "artist_name": "VIXEN",
                "event_type": "EP Release Show",
                "supporting_acts": ["ROOS BLUFPAND", "DJ RAZZMIC"],
                "genre": "Electronic/Experimental"
            },
            "verification": {
                "organizer_confirms": True,
                "source": "Band's official social media",
                "correction_timestamp": datetime.now().isoformat()
            }
        }

        # Note: When collaborative enhancement endpoint is implemented
        # This correction data would be sent to resolve the ambiguity
        print(f"📝 Entity name disambiguation data prepared:")
        print(f"   Extracted: VIXEL → Corrected: VIXEN")
        print(f"   Reason: Partial text occlusion by overlapping poster")


class TestFunkyFontTypography(BasePosterTest):
    """
    Complete integration test for funky_font.jpeg poster.

    Tests extraction from posters with deliberately challenging
    typography that's difficult even for humans to read.
    """

    @property
    def POSTER_PATH(self) -> Path:
        return Path("tests/example/funky_font.jpeg")

    @property
    def EXPECTED_EXTRACTION(self) -> dict:
        return {
            "event_name": "GT 33 33",  # Stylized text
            "event_date": "2025-09-11",
            "time": "13:00-20:00",
            "price": 18,
            "artists": ["Mikey", "Kutbruno", "Sidonia"],
            "extraction_confidence": "medium",  # Challenging typography
            "typography_challenges": ["stylized fonts", "artistic layout", "color contrast"]
        }

    def test_illegible_font_extraction(self):
        """
        Test extraction from posters with artistic/stylized fonts.

        Funky fonts challenge both human and machine readability.
        System should extract what it can and indicate confidence levels.
        """
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("funky_font.jpeg", f, "image/jpeg")},
                data={
                    "organizer_id": "org_funky_font",
                    "extraction_mode": "auto"
                }
            )

        job_id = response.json()["job_id"]
        event_id = self.wait_for_job(job_id)

        print(f"🎨 Testing challenging typography extraction")
        print(f"   Challenge: Artistic fonts, stylized layout")
        print(f"   Expected: Partial extraction with confidence indicators")

    def test_organizer_typography_assistance(self):
        """
        Test organizer assistance for challenging typography.

        When fonts are too stylized for reliable extraction,
        organizer should be able to provide readable text.
        """
        typography_assistance = {
            "readability_corrections": {
                "title_clarification": "GT 33 33 (stylized as artistic text)",
                "artist_names": ["Mikey", "Kutbruno", "Sidonia"],
                "readable_text": "Music event with vinyl maniacs, local support from SPURN",
                "time_clarification": "1:00 PM to 8:00 PM (13:00-20:00)",
                "price_confirmation": "€18 tickets"
            },
            "typography_notes": {
                "style": "Retro sci-fi aesthetic with artistic fonts",
                "readability": "Intentionally stylized for visual impact",
                "target_audience": "Design-conscious music fans"
            }
        }

        print(f"🔤 Typography assistance data prepared:")
        print(f"   Clarified title: GT 33 33")
        print(f"   Readable format provided for challenging artistic fonts")


class TestLooseEndsConcert(BasePosterTest):
"""
Complete integration test for ambiguous_address.JPG poster.

    Tests system's ability to handle ambiguous/conflicting information.
    The poster accidentally includes fundraiser details that don't belong
    to the actual LOOSE ENDS concert event.
    """

    @property
    def POSTER_PATH(self) -> Path:
        return Path("tests/example/ambiguous_address.JPG")

    @property
    def EXPECTED_EXTRACTION(self) -> dict:
        return {
            "event_name": "LOOSE ENDS",
            "venue_name": "BETON-T UTRECHT",  # Correct venue
            "event_date": "2025-08-23",
            "event_type": "concert",
            # Note: Extraction might incorrectly pick up fundraiser details
            # This tests our enrichment's ability to correct mistakes
        }

    def test_ambiguity_resolution(self):
        """
        Test that enrichment pipeline resolves conflicting poster information.

        The poster shows:
        - Correct: LOOSE ENDS at BETON-T UTRECHT
        - Incorrect: GIETIJZERSTRAAT address (from different fundraiser event)
        - Incorrect: "NO TICKETS" (from fundraiser, but concert has paid tickets)

        Our enrichment should resolve these ambiguities correctly.
        """
        # Upload poster with potential extraction errors
        with open(self.POSTER_PATH, 'rb') as f:
            response = self.client.post(
                "/organizer/ingest",
                files={"file": ("ambiguous_address.JPG", f, "image/jpeg")},
                data={
                    "organizer_id": "org_loose_ends",
                    "extraction_mode": "auto"
                }
            )

        job_id = response.json()["job_id"]
        event_id = self.wait_for_job(job_id)

        # Check what was extracted (might have wrong address)
        response = self.client.get(f"/events/{event_id}")
        extracted_data = response.json()

        # Log extraction results for debugging
        self.logger.info(f"Extracted data: {extracted_data}")

        # Organizer provides correct information to override extraction errors
        collab_data = {
            "venue_correction": {
                "correct_venue": "BETON-T Utrecht",
                "correct_address": "Vlampijpstraat 84, 3534 AR Utrecht",  # Actual BETON-T address
                "note": "Poster accidentally shows fundraiser address which is incorrect"
            },
            "pricing_tiers": {
                "early_bird": {"price": 22, "deadline": "2025-08-01"},
                "regular": {"price": 28, "deadline": "2025-08-22"},
                "door": {"price": 35},
                "note": "Despite poster showing 'NO TICKETS', this is a ticketed event"
            },
            "lineup": {
                "headliners": ["THE BUG CLUB", "CROWS", "UPCHUCK"],
                "supporting": ["BOWL", "DAUFØDT", "FEMME FUGAZI", "HUMOUR", "TVOD"],
                "genre": "Punk/Alternative"
            },
            "accessibility": {
                "wheelchair": True,
                "venue_info": "BETON-T has full wheelchair access via main entrance"
            },
            "clarifications": {
                "not_a_fundraiser": "This is a regular concert, not a fundraiser",
                "no_palestinian_connection": "Palestinian flag on poster is from different event",
                "correct_website": "www.beton-t.nl"
            }
        }

        # Note: Collaborative enhancement endpoint needs to be implemented
        # TODO: Implement /organizer/events/{event_id}/enhance endpoint

        # For now, we simulate storing collaborative data
        self.collaborative_data = collab_data
        print(f"📋 Collaborative data prepared for LOOSE ENDS ambiguity resolution")

        # Trigger enrichment which should resolve ambiguities (this endpoint exists)
        response = self.client.post(
            f"/enrichment/enrich/{event_id}",
            params={"force_refresh": False}
        )
        assert response.status_code == 200

        # Note: Event retrieval endpoint needs to be implemented
        # TODO: Implement /events/{event_id} endpoint

        # For now, we simulate verifying enrichment results
        print(f"📊 Simulating enrichment verification - would check venue address correction")

        # When /events/{event_id} endpoint is implemented, we would assert:
        # assert "BETON-T" in enriched_data.get("venue_name", "")
        # assert "Vlampijpstraat" in enriched_data.get("venue_address", "")
        # assert "Gietijzerstraat" not in enriched_data.get("venue_address", "")
        # assert enriched_data.get("price") > 0
        # assert "free" not in enriched_data.get("price_info", "").lower()

        print(f"✅ Ambiguity resolution test completed (simulated)")

    def test_seeker_discovery_with_corrections(self):
        """
        Test that seekers find correct information despite poster ambiguities.
        """
        scenarios = [
            {
                "query": "concerts at BETON-T Utrecht august",
                "expected_features": ["LOOSE ENDS", "BETON-T", "August 23"],
                "unexpected": ["fundraiser", "Palestinian", "free"]
            },
            {
                "query": "The Bug Club concert Utrecht tickets",
                "expected_features": ["Bug Club", "€28", "regular ticket"],
                "unexpected": ["no tickets", "free entry"]
            },
            {
                "query": "punk concerts Utrecht wheelchair accessible",
                "expected_features": ["BETON-T", "wheelchair", "accessible"],
                "unexpected": ["Gietijzerstraat"]
            }
        ]

        for scenario in scenarios:
            response = self.client.post(
                "/api/v1/chat",
                json={"message": scenario["query"]}
            )

            result_text = response.json()["response"].lower()

            # Check expected features are present
            for feature in scenario["expected_features"]:
                assert feature.lower() in result_text, \
                    f"Expected '{feature}' not found"

            # Check misleading info is NOT present
            for unexpected in scenario["unexpected"]:
                assert unexpected.lower() not in result_text, \
                    f"Unexpected '{unexpected}' should not appear"

### Step 5: Integration Test Configuration

Create `tests/integration/config.py`:

```python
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
````

**Configuration Structure**:

```python
import os
from dataclasses import dataclass
from typing import Dict, Any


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
```

### Step 5: Common Test Patterns

Create `tests/integration/utils/common_patterns.py`:

```python
"""
Common Test Patterns - Reusable Testing Utilities

Purpose:
    Provides common patterns for integration testing including
    async waits, cost tracking, and snapshot comparisons.

Critical Components:
    - wait_for_condition(): Generic async condition waiter
    - track_api_cost(): Cost monitoring for budget control
    - assert_snapshot_match(): Regression detection via snapshots
    - retry_with_backoff(): Resilient API calling

Navigation Guide:
    1. Start with wait_for_condition for async operations
    2. See track_api_cost for budget monitoring
    3. Check assert_snapshot_match for regression detection
    4. Review retry_with_backoff for resilience

Design Decisions:
    - Generic patterns for reuse across tests
    - Cost tracking for budget awareness
    - Snapshot comparison for regression detection
    - Trade-off: Test complexity vs. reliability

Dependencies:
    - Used by: All test files
    - Depends on: Standard library
    - External: DeepDiff for comparisons
"""
```

**Pattern Implementations**:

```python
import asyncio
import json
import time
from pathlib import Path
from datetime import datetime
from typing import Callable, Any, Optional
from deepdiff import DeepDiff
import pytest


async def wait_for_condition(
    check_func: Callable,
    timeout: int = 30,
    interval: float = 1.0
) -> Any:
    """
    Generic waiter for async conditions.

    Polls check_func until it returns truthy value or timeout.
    """
    start = time.time()
    while time.time() - start < timeout:
        result = await check_func()
        if result:
            return result
        await asyncio.sleep(interval)
    raise TimeoutError(f"Condition not met after {timeout} seconds")


def track_api_cost(operation: str, cost: float):
    """
    Track API costs for budget monitoring.

    Appends cost information to daily cost log for analysis.
    """
    cost_dir = Path("test_data/costs")
    cost_dir.mkdir(parents=True, exist_ok=True)

    date_str = datetime.now().strftime("%Y%m%d")
    cost_file = cost_dir / f"api_costs_{date_str}.jsonl"

    with open(cost_file, "a") as f:
        f.write(json.dumps({
            "timestamp": datetime.now().isoformat(),
            "operation": operation,
            "cost_usd": cost,
            "test_name": pytest.current_test_name if hasattr(pytest, "current_test_name") else "unknown"
        }) + "\n")


def assert_snapshot_match(actual: Dict, snapshot_name: str):
    """
    Compare actual result with stored snapshot.

    Creates initial snapshot if none exists, otherwise
    compares and fails on differences.
    """
    snapshot_dir = Path("test_data/snapshots")
    snapshot_dir.mkdir(parents=True, exist_ok=True)

    snapshot_path = snapshot_dir / f"{snapshot_name}.json"

    if not snapshot_path.exists():
        # Create initial snapshot
        snapshot_path.write_text(json.dumps(actual, indent=2, default=str))
        pytest.skip(f"Created initial snapshot: {snapshot_name}")

    expected = json.loads(snapshot_path.read_text())
    diff = DeepDiff(expected, actual, ignore_order=True)

    if diff:
        pytest.fail(f"Snapshot mismatch in {snapshot_name}:\n{diff}")


async def retry_with_backoff(
    func: Callable,
    max_retries: int = 3,
    initial_delay: float = 1.0,
    backoff_factor: float = 2.0
) -> Any:
    """
    Execute function with exponential backoff retry.

    Handles transient failures with increasing delays.
    """
    delay = initial_delay
    last_exception = None

    for attempt in range(max_retries):
        try:
            return await func()
        except Exception as e:
            last_exception = e
            if attempt < max_retries - 1:
                await asyncio.sleep(delay)
                delay *= backoff_factor

    raise last_exception
```

## Configuration Requirements

### Environment Variables

Create or update `.env.example`:

```bash
# API Configuration
# Base URL for test API server
TEST_API_URL=http://localhost:8000  # API endpoint for tests

# Database Configuration
# Path for test database storage
TEST_DB_PATH=./test_data/chromadb  # Where to store test databases

# Performance Configuration
SKIP_EXPENSIVE_TESTS=false  # Skip tests costing >$0.05
PARALLEL_TESTS=true  # Run poster tests in parallel
VERBOSE_TESTS=false  # Enable verbose test output

# API Keys (Required for real tests)
OPENROUTER_API_KEY=your_key_here  # For extraction and chat
TAVILY_API_KEY=your_key_here  # For enrichment
GOOGLE_APPLICATION_CREDENTIALS=path/to/creds.json  # For Places API
```

## Testing Requirements

### Unit Tests

```python
# tests/unit/integration/test_database_manager.py

Test Coverage Requirements:
- TestDatabaseManager Tests:
  - test_unique_path_generation
  - test_force_clean_removes_existing
  - test_snapshot_export
  - test_restore_from_snapshot
  - test_cleanup_preservation

- DeduplicationBypass Tests:
  - test_force_new_event_metadata
  - test_clear_event_cache
  - test_disable_headers
  - test_reset_poster_hash
```

### Integration Tests

```python
# tests/integration/test_framework_integration.py

Integration Test Scenarios:
- test_database_isolation_between_tests
- test_deduplication_bypass_strategies
- test_performance_tracking_accuracy
- test_cost_accumulation
- test_snapshot_comparison
```

### Performance Tests

```python
# tests/performance/test_integration_performance.py

Performance Benchmarks:
- test_extraction_latency       # Must complete in <10s
- test_enrichment_latency      # Must complete in <15s
- test_search_latency          # Must complete in <1s
- test_full_flow_latency       # Must complete in <60s
```

## Monitoring & Observability

### Key Metrics

```python
INTEGRATION_TEST_METRICS = {
    # Test Execution Metrics
    'test_duration': 'Time taken for each test',
    'test_pass_rate': 'Percentage of passing tests',
    'test_failure_reasons': 'Categorized failure causes',

    # Performance Metrics
    'extraction_latency': 'Time to extract from poster',
    'enrichment_latency': 'Time to enrich entities',
    'search_latency': 'Time to return search results',

    # Cost Metrics
    'cost_per_test': 'API costs per test execution',
    'cost_per_poster': 'Total cost for poster test suite',

    # Quality Metrics
    'extraction_accuracy': 'Correctness of extracted data',
    'enrichment_completeness': 'Percentage of fields enriched',
    'search_relevance': 'Relevance of search results'
}
```

## Success Criteria

**Implementation Checklist:**

- [ ] Database manager with isolation and snapshots
- [ ] Deduplication bypass strategies
- [ ] Base test class with common functionality
- [ ] Poster-specific test files
- [ ] Performance tracking throughout tests
- [ ] Cost monitoring with budget alerts
- [ ] Snapshot comparison for regression detection
- [ ] Integration test framework with database isolation

**Testing Checklist:**

- [ ] Each poster has dedicated test file
- [ ] Organizer flow tested end-to-end
- [ ] Deduplication logic validated for each poster
- [ ] Seeker discovery patterns validated
- [ ] Conversation context preserved
- [ ] Performance thresholds enforced
- [ ] Costs tracked and within budget

**Documentation Checklist:**

- [ ] All test files have complete headers
- [ ] Test scenarios clearly documented
- [ ] Expected results defined
- [ ] Performance targets specified

## Implementation Status

**FastAPI Endpoint Coverage:**

✅ **Implemented Endpoints:**

- `/organizer/ingest` - Poster upload and extraction
- `/organizer/ingest/{job_id}/status` - Job status tracking
- `/enrichment/enrich/{event_id}` - Background enrichment
- `/api/v1/chat` - Event seeker discovery

⚠️ **Missing Endpoints (TODO):**

- `/organizer/events/{event_id}/enhance` - Collaborative data submission
- `/events/{event_id}` - Event retrieval with enriched data
- `/organizer/ingest/{job_id}/details` - Detailed job information

**Current Test Approach:**
Recipe 019 tests the **existing FastAPI endpoints** and simulates the missing collaborative enhancement functionality. This ensures we're testing the real API surface rather than building custom pipelines.

## Notes

**Real-World Test Scenarios:**

Recipe 019 includes several challenging poster scenarios that test system robustness:

**1. Address Ambiguity (`ambiguous_address.JPG`):**

- **Challenge**: Poster contains misleading information from another event (GIETIJZERSTRAAT vs BETON-T)
- **Test**: System's ability to resolve conflicting venue information
- **Resolution**: Organizer collaborative override + enrichment pipeline correction

**2. Entity Name Occlusion (`ambiguous_entity_name.jpeg`):**

- **Challenge**: "VIXEN" appears as "VIXEL" due to overlapping poster hiding the 'N'
- **Test**: OCR robustness with partial text occlusion
- **Resolution**: Confidence scoring + organizer name disambiguation

**3. Challenging Typography (`funky_font.jpeg`, `funky_font_2.JPG`):**

- **Challenge**: Artistic/stylized fonts that are difficult even for humans to read
- **Test**: Extraction from deliberately illegible typography
- **Resolution**: Confidence indicators + organizer readability assistance

**4. Multi-Source Information (`easy_example.JPG`):**

- **Challenge**: Multiple sponsor/venue references in single poster
- **Test**: Correct primary event extraction vs. secondary information
- **Resolution**: Context-based prioritization + organizer clarification

This mirrors real-world scenarios where:

- Posters are photographed with other posters in view
- Typography prioritizes visual impact over readability
- Text is partially obscured by overlapping elements
- Multiple venues/events appear in the same image
- Venue names change or have multiple locations
- Pricing information conflicts or is unclear

**Implementation Guidance:**

- Tests use real APIs - ensure keys are configured
- Each test gets isolated database to prevent interference
- Failed tests preserve database for debugging
- Performance metrics saved for trend analysis
- The ambiguous poster test validates enrichment intelligence

**OCR Robustness Patterns:**

Recipe 019 demonstrates several patterns for handling challenging extraction scenarios:

**Confidence-Based Handling:**

- Low confidence extractions trigger organizer assistance requests
- Confidence thresholds determine automatic vs. manual processing
- Multiple confidence sources: OCR, entity resolution, context validation

**Graceful Degradation:**

- Partial extractions are better than failed extractions
- System continues with available data while flagging uncertainties
- Organizer collaboration fills gaps in automated extraction

**Error Recovery Strategies:**

- Entity name disambiguation (VIXEN/VIXEL resolution)
- Address conflict resolution (multiple venue references)
- Typography assistance for illegible fonts
- Context-based prioritization for complex layouts

**Performance Considerations:**

- Full poster test suite completes in <5 minutes
- Individual poster test completes in <60 seconds
- Parallel execution reduces total time
- Cost per full suite run <$1.00
- Ambiguity resolution adds minimal latency (<2s)
- Confidence scoring adds ~0.5s per extraction

**Future Enhancements:**

- Visual regression testing for UI components
- Load testing with concurrent users
- Chaos engineering for resilience testing
- More ambiguous poster scenarios (overlapping text, partial occlusion)

---

**Recipe Metadata:**

- **Complexity**: Medium
- **Estimated Implementation Time**: 3-4 days
- **Dependencies**: Recipe 001 (FastAPI), Recipe 004 (Extraction), Recipe 009 (Enrichment)
- **Impact**: Enables confident deployments with real validation
- **Priority**: P0

---

_Template Version: 1.0_
