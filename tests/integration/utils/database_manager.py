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

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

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

    def snapshot(self) -> dict[str, Any]:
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

    def restore(self, snapshot: dict[str, Any]):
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
