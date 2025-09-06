"""
Populate Data - ChromaDB Data Population Script

Purpose:
    Populates all ChromaDB collections with test data for
    development, testing, and demonstration purposes.

Critical Components:
    - DataPopulator: Main population orchestrator
    - CollectionPopulator: Per-collection population
    - ProgressTracker: Population progress monitoring

Navigation Guide:
    1. Main population flow (lines 50-120)
    2. Collection-specific population (lines 121-250)
    3. Verification methods (lines 251-300)

Design Decisions:
    - Batch operations for efficiency
    - Progress reporting for large datasets
    - Verification after population
    - Trade-off: Speed vs data validation

Dependencies:
    - Used by: Manual execution
    - Depends on: All collections, data generator
    - External: ChromaDB

Example Usage:
    python populate_data.py --events 100 --users 20 --conversations 30

Performance Notes:
    - Batch size: 50 items for efficiency
    - Total time: ~30s for 100 events
    - Memory usage: ~50MB for 1000 items
"""

import asyncio
import argparse
import sys
import os
import random
from typing import List, Dict, Any
from datetime import datetime
import json

# Add parent directory to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

from core.database.chromadb_manager import ChromaDBManager
from core.collections.events_collection import EventsCollection
from core.collections.users_collection import UsersCollection
from core.collections.organizers_collection import OrganizersCollection
from core.collections.sessions_collection import SessionsCollection
from core.collections.conversations_collection import ConversationsCollection
from core.collections.cache_collection import CacheCollection
from core.collections.analytics_collection import AnalyticsCollection
from core.collections.queue_tracker_collection import QueueTrackerCollection

from data_generator import DataGenerator
from core.observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# DATA POPULATOR
# ============================================================================

class DataPopulator:
    """
    Orchestrates data population across all collections.

    Manages the population process with progress tracking,
    error handling, and verification of populated data.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """
        Initialize populator with database manager.

        @param db_manager: ChromaDB manager instance
        """
        self.db_manager = db_manager
        self.generator = DataGenerator(seed=42)  # Fixed seed for reproducibility
        self.stats = {}

    async def populate_all(self,
                          events_count: int = 100,
                          users_count: int = 20,
                          organizers_count: int = 10,
                          conversations_count: int = 30,
                          clear_existing: bool = False):
        """
        Populate all collections with test data.

        @param events_count: Number of events to create
        @param users_count: Number of users to create
        @param organizers_count: Number of organizers to create
        @param conversations_count: Number of conversations to create
        @param clear_existing: Whether to clear existing data
        """
        print(f"\n🚀 Starting data population...")
        print(f"   Events: {events_count}")
        print(f"   Users: {users_count}")
        print(f"   Organizers: {organizers_count}")
        print(f"   Conversations: {conversations_count}")
        print(f"   Clear existing: {clear_existing}\n")

        # Connect to database
        await self.db_manager.connect()

        # Clear existing data if requested
        if clear_existing:
            await self._clear_all_collections()

        # Populate in order of dependencies
        print("1️⃣ Populating organizers...")
        organizers = await self._populate_organizers(organizers_count)

        print("2️⃣ Populating events...")
        events = await self._populate_events(events_count)

        print("3️⃣ Populating users...")
        users = await self._populate_users(users_count)

        print("4️⃣ Populating conversations...")
        conversations = await self._populate_conversations(
            conversations_count,
            users,
            events
        )

        print("5️⃣ Populating sample cache entries...")
        await self._populate_cache()

        print("6️⃣ Populating sample analytics...")
        await self._populate_analytics(users, events)

        # Verify population
        print("\n✅ Verification:")
        await self._verify_population()

        print("\n🎉 Population complete!")
        self._print_summary()

    async def _clear_all_collections(self):
        """Clear all existing data."""
        print("🗑️ Clearing existing data...")

        collections = [
            "events", "users", "organizers", "sessions",
            "conversations", "response_cache", "analytics",
            "enrichment_queue"
        ]

        for collection_name in collections:
            try:
                await self.db_manager.delete_collection(collection_name)
                print(f"   Cleared: {collection_name}")
            except Exception as e:
                print(f"   Skip: {collection_name} ({e})")

    async def _populate_organizers(self, count: int):
        """Populate organizers collection."""
        collection = OrganizersCollection(self.db_manager)
        await collection.initialize()

        organizers = self.generator.generate_organizers(count)

        for org in organizers:
            try:
                # Use the collection's add method if available
                if hasattr(collection, 'add_organizer'):
                    await collection.add_organizer(org)
                else:
                    # Fallback to direct ChromaDB collection access
                    await collection.collection.add(
                        ids=[org.id],
                        metadatas=[org.to_metadata()],
                        documents=[""]  # Metadata only
                    )
            except Exception as e:
                print(f"   Error adding organizer {org.id}: {e}")
                continue

        self.stats["organizers"] = count
        print(f"   ✓ Added {count} organizers")
        return organizers

    async def _populate_events(self, count: int):
        """Populate events collection."""
        collection = EventsCollection(self.db_manager)
        await collection.initialize()

        events = self.generator.generate_events(count)

        # Check if batch method exists
        if hasattr(collection, 'add_events_batch'):
            # Batch add for efficiency
            batch_size = 50
            for i in range(0, len(events), batch_size):
                batch = events[i:i+batch_size]
                try:
                    await collection.add_events_batch(batch)
                    print(f"   ✓ Added events {i+1}-{min(i+batch_size, len(events))}")
                except Exception as e:
                    print(f"   Error adding batch {i+1}-{min(i+batch_size, len(events))}: {e}")
        else:
            # Add individually
            for i, event in enumerate(events):
                try:
                    if hasattr(collection, 'add_event'):
                        await collection.add_event(event)
                    else:
                        # Direct ChromaDB access fallback
                        await collection.collection.add(
                            ids=[event.id],
                            metadatas=[event.to_metadata()],
                            documents=[event.description or ""]
                        )
                    if (i + 1) % 10 == 0:
                        print(f"   ✓ Added {i + 1} events")
                except Exception as e:
                    print(f"   Error adding event {event.id}: {e}")
                    continue

        self.stats["events"] = count
        return events

    async def _populate_users(self, count: int):
        """Populate users collection."""
        collection = UsersCollection(self.db_manager)
        await collection.initialize()

        users = self.generator.generate_users(count)

        for user in users:
            try:
                if hasattr(collection, 'add_user'):
                    await collection.add_user(user)
                else:
                    # Fallback to direct ChromaDB collection access
                    await collection.collection.add(
                        ids=[user.id],
                        metadatas=[user.to_metadata()],
                        documents=[""]  # Metadata only
                    )
            except Exception as e:
                print(f"   Error adding user {user.id}: {e}")
                continue

        self.stats["users"] = count
        print(f"   ✓ Added {count} users")
        return users

    async def _populate_conversations(self,
                                     count: int,
                                     users: List,
                                     events: List):
        """Populate conversations collection."""
        collection = ConversationsCollection(self.db_manager)
        await collection.initialize()

        conversations = self.generator.generate_conversations(users, events, count)

        for conv in conversations:
            try:
                await collection.save_conversation(
                    session_id=conv["session_id"],
                    messages=conv["messages"],
                    summary=conv["summary"],
                    metadata={
                        "user_id": conv["user_id"],
                        "intent": conv["intent"],
                        "outcome": conv["outcome"],
                        "entities": conv["entities"]
                    }
                )
            except Exception as e:
                print(f"   Error adding conversation {conv['id']}: {e}")
                continue

        self.stats["conversations"] = count
        print(f"   ✓ Added {count} conversations")
        return conversations

    async def _populate_cache(self):
        """Add sample cache entries."""
        collection = CacheCollection(self.db_manager)
        await collection.initialize()

        # Add some common queries
        common_queries = [
            ("jazz tonight", {"results": ["evt_001", "evt_005", "evt_009"]}),
            ("free events", {"results": ["evt_003", "evt_007"]}),
            ("concerts amsterdam", {"results": ["evt_002", "evt_004", "evt_006", "evt_008"]}),
        ]

        for query, result in common_queries:
            try:
                cache_key = f"query:{query.replace(' ', '_')}"
                await collection.set(cache_key, result, ttl_seconds=3600)
            except Exception as e:
                print(f"   Error adding cache entry {query}: {e}")
                continue

        self.stats["cache_entries"] = len(common_queries)
        print(f"   ✓ Added {len(common_queries)} cache entries")

    async def _populate_analytics(self, users: List, events: List):
        """Add sample analytics events."""
        collection = AnalyticsCollection(self.db_manager)
        await collection.initialize()

        # Simulate some queries
        for i in range(50):
            try:
                user = users[i % len(users)] if i < len(users) else None
                await collection.record_event(
                    event_type="query",
                    user_id=user.id if user else None,
                    metadata={
                        "query": self.generator._generate_search_query(),
                        "results": 5
                    },
                    duration_ms=random.uniform(50, 200),
                    cost=0.001
                )
            except Exception as e:
                print(f"   Error adding analytics event {i}: {e}")
                continue

        self.stats["analytics_events"] = 50
        print(f"   ✓ Added 50 analytics events")

    async def _verify_population(self):
        """Verify data was populated correctly."""
        try:
            # Check events
            events = EventsCollection(self.db_manager)
            await events.initialize()
            count = await events.collection.count()
            print(f"   Events: {count}")

            # Check users
            users = UsersCollection(self.db_manager)
            await users.initialize()
            count = await users.collection.count()
            print(f"   Users: {count}")

            # Test a search if search method exists
            if hasattr(events, 'search'):
                try:
                    results = await events.search(
                        query="jazz",
                        limit=5
                    )
                    print(f"   Search test: Found {len(results)} jazz events")
                except Exception as e:
                    print(f"   Search test failed: {e}")
        except Exception as e:
            print(f"   Verification error: {e}")

    def _print_summary(self):
        """Print population summary."""
        print("\n📊 Population Summary:")
        for collection, count in self.stats.items():
            print(f"   {collection}: {count}")

        print("\n🔍 Next steps:")
        print("   1. Test the API endpoints")
        print("   2. Run search queries")
        print("   3. Check analytics dashboard")

# ============================================================================
# MAIN EXECUTION
# ============================================================================

async def main():
    """Main execution function."""
    parser = argparse.ArgumentParser(description="Populate ChromaDB with test data")
    parser.add_argument("--events", type=int, default=100, help="Number of events")
    parser.add_argument("--users", type=int, default=20, help="Number of users")
    parser.add_argument("--organizers", type=int, default=10, help="Number of organizers")
    parser.add_argument("--conversations", type=int, default=30, help="Number of conversations")
    parser.add_argument("--clear", action="store_true", help="Clear existing data")

    args = parser.parse_args()

    # Initialize database
    db_manager = ChromaDBManager()

    try:
        # Run population
        populator = DataPopulator(db_manager)
        await populator.populate_all(
            events_count=args.events,
            users_count=args.users,
            organizers_count=args.organizers,
            conversations_count=args.conversations,
            clear_existing=args.clear
        )
    except Exception as e:
        print(f"❌ Population failed: {e}")
        raise
    finally:
        # Cleanup
        await db_manager.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
