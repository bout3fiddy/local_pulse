"""
Deduplication Bypass - Strategies for Test Repeatability

Purpose:
    Provides strategies for handling deduplication in integration tests
    to ensure tests can re-process the same content multiple times.

Critical Components:
    - DeduplicationBypass: Main bypass strategy class
    - force_new_event(): Add test metadata to force new processing
    - clear_event_cache(): Clear specific event from caches
    - disable_deduplication(): Return headers to disable dedup checks

Navigation Guide:
    1. Start with force_new_event for test metadata injection
    2. See clear_event_cache for cache clearing
    3. Check disable_deduplication for header-based bypass
    4. Review reset_poster_hash for hash-based clearing

Design Decisions:
    - Multiple bypass strategies for different scenarios
    - Metadata-based approach for test identification
    - Header-based approach for API-level bypass
    - Trade-off: Test repeatability vs. production behavior

Dependencies:
    - Used by: All poster integration tests
    - Depends on: ChromaDB client, datetime
    - External: hashlib for test hash generation

Example Usage:
    bypass_data = DeduplicationBypass.force_new_event(poster_path, 1)
    headers = DeduplicationBypass.disable_deduplication()
    DeduplicationBypass.clear_event_cache(db_client, event_id)
"""

import hashlib
from datetime import datetime
from typing import Any


class DeduplicationBypass:
    """
    Strategies for handling deduplication in integration tests.

    Provides multiple approaches to ensure tests can re-process
    the same content multiple times.
    """

    @staticmethod
    def force_new_event(poster_path: str, iteration: int) -> dict[str, Any]:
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
    def disable_deduplication() -> dict[str, str]:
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
