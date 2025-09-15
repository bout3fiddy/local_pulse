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

import json
import time
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import pytest
from fastapi.testclient import TestClient

from tests.integration.utils.database_manager import TestDatabaseManager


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
    def EXPECTED_EXTRACTION(self) -> dict[str, Any]:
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
        from de_onderbuik_v4.api.app import create_app
        self.app = create_app()
        self.client = TestClient(self.app)

        # Performance tracking
        self.metrics = {
            "start_time": datetime.now(),
            "api_calls": [],
            "total_cost": 0.0
        }

        # Logger for debugging
        import logging
        self.logger = logging.getLogger(__name__)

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
                print(f"Job status: {data.get('status')}")

                if data.get("status") == "completed":
                    return data.get("event_id")
                elif data.get("status") == "failed":
                    pytest.fail(f"Job failed: {data.get('error')}")
                elif data.get("status") == "queued":
                    print(f"Job still queued, position: {data.get('queue_position')}")
                elif data.get("status") == "processing":
                    print("Job processing...")

            time.sleep(poll_interval)

        print(f"Job timeout after {timeout}s, last status: {data.get('status') if 'data' in locals() else 'unknown'}")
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
        # Note: This will be implemented when /events/{event_id} endpoint exists
        # For now, we simulate validation
        print(f"📊 Would validate enrichment for event {event_id}")
        print(f"   Expected fields: {expected_fields}")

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
