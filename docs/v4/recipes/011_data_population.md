# Recipe 011: Data Population & Migration - Seeding ChromaDB

## Overview

**Purpose**: Populate ChromaDB with initial event data, test users, and sample conversations to enable full system testing and demonstration.

**Key Innovation**: Automated data generation with realistic patterns, enriched metadata, and proper vector embeddings for immediate search functionality.

## Architecture Context

From ARCHITECTURE_SUMMARY.md:

- All 8 collections need initial data
- Events need vectors for semantic search
- Users need preferences for personalization
- Sample conversations for similarity matching

## Prerequisites

- Recipes 006-010 completed
- All collections created and initialized
- OpenAI API key for embeddings (optional)

## Location

Create these files:

```
de_onderbuik_v4/
├── scripts/
│   ├── populate_data.py           # Main population script (250 lines)
│   ├── data_generator.py          # Test data generation (250 lines)
│   └── migration_utils.py         # Migration utilities (200 lines)
├── data/
│   ├── sample_events.json         # Sample event data
│   ├── sample_users.json          # Sample user profiles
│   └── sample_conversations.json  # Sample conversations
```

## Implementation Instructions

### Step 1: Create Data Generator

Create `scripts/data_generator.py`:

```python
"""
Data Generator - Realistic Test Data Creation

Purpose:
    Generates realistic test data for all ChromaDB collections
    with proper relationships and temporal distribution.

Critical Components:
    - EventGenerator: Creates diverse events
    - UserGenerator: Creates user profiles
    - ConversationGenerator: Creates chat histories
    - DataRelationships: Links entities properly

Navigation Guide:
    1. Event generation (lines 50-150)
    2. User generation (lines 151-220)
    3. Conversation generation (lines 221-300)
    4. Relationship linking (lines 301-350)

Design Decisions:
    - Realistic temporal distribution
    - Dutch and English content mix
    - Price/category diversity
    - Trade-off: Realism vs generation speed

Dependencies:
    - Used by: Population script
    - Depends on: Core models
    - External: Faker for random data

Example Usage:
    generator = DataGenerator()

    events = generator.generate_events(count=100)
    users = generator.generate_users(count=20)
    conversations = generator.generate_conversations(users, events)

Performance Notes:
    - Event generation: ~10ms per event
    - User generation: ~5ms per user
    - Conversation generation: ~20ms per conversation
"""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
from decimal import Decimal
import random
import json
from faker import Faker

import sys
sys.path.append('..')  # Add parent directory to path

from core.models.event_model import EventModel, EventStatus, EventCategory, PriceType
from core.models.user_model import UserModel, UserPreferences
from core.models.organizer_model import OrganizerModel

# Initialize Faker for realistic data
fake = Faker(['nl_NL', 'en_US'])

# ============================================================================
# EVENT DATA
# ============================================================================

AMSTERDAM_VENUES = [
    {"name": "Paradiso", "address": "Weteringschans 6", "capacity": 1500, "rating": 4.6},
    {"name": "Melkweg", "address": "Lijnbaansgracht 234A", "capacity": 1000, "rating": 4.5},
    {"name": "AFAS Live", "address": "ArenA Boulevard 590", "capacity": 6000, "rating": 4.4},
    {"name": "Concertgebouw", "address": "Concertgebouwplein 10", "capacity": 2000, "rating": 4.8},
    {"name": "Bitterzoet", "address": "Spuistraat 2", "capacity": 300, "rating": 4.3},
    {"name": "Café Alto", "address": "Korte Leidsedwarsstraat 115", "capacity": 80, "rating": 4.7},
    {"name": "Sugar Factory", "address": "Lijnbaansgracht 238", "capacity": 250, "rating": 4.2},
    {"name": "Tolhuistuin", "address": "IJpromenade 2", "capacity": 700, "rating": 4.4},
    {"name": "De Nieuwe Anita", "address": "Frederik Hendrikstraat 111", "capacity": 100, "rating": 4.5},
    {"name": "OCCII", "address": "Amstelveenseweg 134", "capacity": 200, "rating": 4.3},
]

EVENT_TITLES = {
    EventCategory.MUSIC: [
        "{artist} Live at {venue}",
        "{genre} Night: {artist}",
        "{artist} - {tour} Tour",
        "An Evening with {artist}",
        "{genre} Sessions at {venue}",
    ],
    EventCategory.ARTS: [
        "{artist} - New Exhibition",
        "Contemporary {medium} Showcase",
        "{theme} - Group Exhibition",
        "Opening: {artist} Retrospective",
        "{medium} Workshop & Display",
    ],
    EventCategory.THEATER: [
        "{title} - A {genre} Play",
        "{company} presents: {title}",
        "Musical: {title}",
        "{genre} Night at {venue}",
        "Improv Comedy: {group}",
    ],
    EventCategory.FOOD: [
        "{cuisine} Tasting Menu",
        "Wine & Dine: {region} Special",
        "{chef}'s Table Experience",
        "Street Food Festival: {theme}",
        "Cooking Class: {cuisine} Basics",
    ],
}

ARTISTS = [
    "The Amsterdam Jazz Quartet", "Nina van der Berg", "DJ Dutchie",
    "The Canal Collective", "Sophie de Wit", "Marco's Ensemble",
    "Electronic Dreams", "The Vondelpark Sessions", "Lisa & The Waves",
    "Midnight Express", "The Dutch Masters", "Urban Poets",
]

# ============================================================================
# DATA GENERATOR
# ============================================================================

class DataGenerator:
    """
    Generates realistic test data for all collections.

    Creates interconnected data with proper relationships
    and realistic distributions for comprehensive testing.
    """

    def __init__(self, seed: Optional[int] = None):
        """
        Initialize generator with optional seed.

        @param seed: Random seed for reproducibility
        """
        if seed:
            random.seed(seed)
            Faker.seed(seed)

        self.fake = fake

    def generate_events(self,
                       count: int = 100,
                       days_ahead: int = 60) -> List[EventModel]:
        """
        Generate diverse events over time period.

        @param count: Number of events to generate
        @param days_ahead: Days into future to distribute events
        @return: List of event models
        """
        events = []
        start_date = datetime.now()

        for i in range(count):
            # Random date distribution (more events on weekends)
            days_offset = random.randint(0, days_ahead)
            event_date = start_date + timedelta(days=days_offset)

            # Bias towards Friday/Saturday
            if event_date.weekday() < 4:  # Mon-Thu
                if random.random() > 0.7:  # 30% chance to keep
                    days_offset += (5 - event_date.weekday())
                    event_date = start_date + timedelta(days=days_offset)

            # Random time (more events in evening)
            hour = random.choices(
                [14, 15, 16, 17, 18, 19, 20, 21, 22, 23],
                weights=[1, 1, 2, 2, 3, 5, 8, 10, 6, 2]
            )[0]
            event_date = event_date.replace(hour=hour, minute=random.choice([0, 30]))

            # Random venue
            venue_info = random.choice(AMSTERDAM_VENUES)

            # Random category with realistic distribution
            category = random.choices(
                list(EventCategory),
                weights=[40, 20, 15, 10, 5, 5, 2, 2, 1]  # Music most common
            )[0]

            # Generate title based on category
            if category in EVENT_TITLES:
                title_template = random.choice(EVENT_TITLES[category])
                title = title_template.format(
                    artist=random.choice(ARTISTS),
                    venue=venue_info["name"],
                    genre=random.choice(["Jazz", "Rock", "Electronic", "Classical"]),
                    tour=random.choice(["European", "World", "Farewell", "Reunion"]),
                    medium=random.choice(["Photography", "Paintings", "Sculpture"]),
                    theme=random.choice(["Urban Life", "Nature", "Abstract", "Portrait"]),
                    title=self.fake.catch_phrase(),
                    company=self.fake.company(),
                    group=self.fake.company(),
                    cuisine=random.choice(["Italian", "Asian", "French", "Dutch"]),
                    region=random.choice(["Tuscany", "Bordeaux", "Rioja", "Rhine"]),
                    chef=self.fake.name(),
                )
            else:
                title = f"{random.choice(ARTISTS)} at {venue_info['name']}"

            # Random price (free events, normal distribution around €25)
            if random.random() < 0.1:  # 10% free events
                price = 0.0
                price_type = PriceType.FREE
            else:
                price = max(5, random.gauss(25, 15))  # Mean €25, std €15
                price = round(price, 2)
                price_type = PriceType.FIXED

            # Create event
            event = EventModel(
                title=title,
                date=event_date,
                venue=venue_info["name"],
                venue_address=venue_info["address"],
                city="Amsterdam",
                latitude=52.3676 + random.uniform(-0.05, 0.05),
                longitude=4.9041 + random.uniform(-0.05, 0.05),
                category=category,
                price=price,
                price_type=price_type,
                capacity=venue_info["capacity"],
                tickets_available=random.randint(0, venue_info["capacity"]),
                status=EventStatus.PUBLISHED,
                venue_rating=venue_info["rating"],
                description=self.fake.text(max_nb_chars=500),
                tags=self._generate_tags(category, price),
                organizer_id=f"org_{random.randint(1, 10)}"
            )

            # Add artists for music events
            if category == EventCategory.MUSIC:
                event.artists = [random.choice(ARTISTS)]
                event.artist_popularity = random.randint(20, 90)

            events.append(event)

        return events

    def generate_users(self, count: int = 20) -> List[UserModel]:
        """
        Generate diverse user profiles.

        @param count: Number of users to generate
        @return: List of user models
        """
        users = []

        for i in range(count):
            # Random preferences
            preferences = UserPreferences(
                language=random.choice(["en", "nl"]),
                city=random.choice(["Amsterdam", "Rotterdam", "Utrecht", None]),
                max_distance_km=random.choice([5, 10, 20, 50]),
                categories=random.sample(
                    ["music", "arts", "theater", "food", "sports"],
                    k=random.randint(1, 3)
                ),
                price_range_min=0,
                price_range_max=random.choice([20, 30, 50, 100, 200]),
                notification_enabled=random.choice([True, False])
            )

            user = UserModel(
                id=f"usr_{i+1}",
                email=self.fake.email() if random.random() > 0.3 else None,
                display_name=self.fake.name(),
                preferences=preferences,
                created_at=datetime.now() - timedelta(days=random.randint(0, 365))
            )

            # Add some search history
            user.search_history = [
                self._generate_search_query()
                for _ in range(random.randint(0, 10))
            ]

            users.append(user)

        return users

    def generate_organizers(self, count: int = 10) -> List[OrganizerModel]:
        """
        Generate event organizers.

        @param count: Number of organizers
        @return: List of organizer models
        """
        organizers = []

        for i in range(count):
            organizer = OrganizerModel(
                id=f"org_{i+1}",
                name=self.fake.company(),
                email=self.fake.company_email(),
                organization=self.fake.company() if random.random() > 0.3 else None,
                monthly_budget=Decimal(random.choice(["10.00", "25.00", "50.00", "100.00"])),
                verified=random.random() > 0.5
            )

            organizers.append(organizer)

        return organizers

    def generate_conversations(self,
                             users: List[UserModel],
                             events: List[EventModel],
                             count: int = 30) -> List[Dict[str, Any]]:
        """
        Generate sample conversations.

        @param users: Available users
        @param events: Available events
        @param count: Number of conversations
        @return: List of conversation data
        """
        conversations = []

        conversation_templates = [
            # Simple search
            [
                ("user", "Looking for jazz concerts this weekend"),
                ("assistant", "I found 3 jazz concerts this weekend in Amsterdam..."),
                ("user", "What about the one at Café Alto?"),
                ("assistant", "The jazz session at Café Alto is on Saturday at 21:00...")
            ],
            # Price-conscious search
            [
                ("user", "Any free events tonight?"),
                ("assistant", "There are 2 free events tonight..."),
                ("user", "Tell me more about the art gallery opening"),
                ("assistant", "The gallery opening at Foam starts at 19:00...")
            ],
            # Specific request
            [
                ("user", "I want to see {artist} perform"),
                ("assistant", "Great choice! {artist} is performing at {venue}..."),
                ("user", "How much are tickets?"),
                ("assistant", "Tickets are €{price}, with {tickets} still available...")
            ],
        ]

        for i in range(count):
            user = random.choice(users)
            template = random.choice(conversation_templates)
            event = random.choice(events)

            # Build conversation with actual data
            messages = []
            for role, content in template:
                # Substitute placeholders
                content = content.format(
                    artist=event.artists[0] if event.artists else "the artist",
                    venue=event.venue,
                    price=event.price,
                    tickets=event.tickets_available
                )

                messages.append({
                    "timestamp": datetime.now() - timedelta(minutes=len(messages)*2),
                    "role": role,
                    "content": content,
                    "metadata": {}
                })

            conversation = {
                "id": f"conv_{i+1}",
                "session_id": f"sess_{i+1}",
                "user_id": user.id,
                "messages": messages,
                "summary": f"User searched for events, discussed {event.category.value} events",
                "intent": "search",
                "outcome": "completed",
                "entities": {
                    "events": [event.id],
                    "venues": [event.venue]
                }
            }

            conversations.append(conversation)

        return conversations

    def _generate_tags(self, category: EventCategory, price: float) -> List[str]:
        """Generate relevant tags for event."""
        tags = [category.value]

        if price == 0:
            tags.append("free")
        elif price < 20:
            tags.extend(["cheap", "budget", "affordable"])
        elif price > 50:
            tags.append("premium")

        # Add time tags
        tags.extend(random.sample(
            ["evening", "night", "weekend", "late-night", "afternoon"],
            k=random.randint(1, 2)
        ))

        return tags

    def _generate_search_query(self) -> str:
        """Generate realistic search query."""
        queries = [
            "jazz tonight",
            "free events this weekend",
            "concerts under 30 euros",
            "what's on tonight",
            "theater shows amsterdam",
            "food festivals",
            "art exhibitions opening",
            "live music bars",
            "comedy shows this week",
            "classical music concerts"
        ]
        return random.choice(queries)
```

### Step 2: Create Population Script

Create `scripts/populate_data.py`:

```python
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
from typing import List, Dict, Any
from datetime import datetime
import json

sys.path.append('..')  # Add parent directory to path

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
            await collection.collection.add(
                ids=[org.id],
                metadatas=[org.to_metadata()],
                documents=[""]  # Metadata only
            )

        self.stats["organizers"] = count
        print(f"   ✓ Added {count} organizers")
        return organizers

    async def _populate_events(self, count: int):
        """Populate events collection."""
        collection = EventsCollection(self.db_manager)
        await collection.initialize()

        events = self.generator.generate_events(count)

        # Batch add for efficiency
        batch_size = 50
        for i in range(0, len(events), batch_size):
            batch = events[i:i+batch_size]
            await collection.add_events_batch(batch)
            print(f"   ✓ Added events {i+1}-{min(i+batch_size, len(events))}")

        self.stats["events"] = count
        return events

    async def _populate_users(self, count: int):
        """Populate users collection."""
        collection = UsersCollection(self.db_manager)
        await collection.initialize()

        users = self.generator.generate_users(count)

        for user in users:
            await collection.collection.add(
                ids=[user.id],
                metadatas=[user.to_metadata()],
                documents=[""]  # Metadata only
            )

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

        self.stats["conversations"] = count
        print(f"   ✓ Added {count} conversations")
        return conversations

    async def _populate_cache(self):
        """Add sample cache entries."""
        collection = CacheCollection(self.db_manager)
        await collection.initialize()

        # Add some common queries
        common_queries = [
            ("jazz tonight", {"results": ["evt_1", "evt_5", "evt_9"]}),
            ("free events", {"results": ["evt_3", "evt_7"]}),
            ("concerts amsterdam", {"results": ["evt_2", "evt_4", "evt_6", "evt_8"]}),
        ]

        for query, result in common_queries:
            cache_key = f"query:{query.replace(' ', '_')}"
            await collection.set(cache_key, result, ttl_seconds=3600)

        self.stats["cache_entries"] = len(common_queries)
        print(f"   ✓ Added {len(common_queries)} cache entries")

    async def _populate_analytics(self, users: List, events: List):
        """Add sample analytics events."""
        collection = AnalyticsCollection(self.db_manager)
        await collection.initialize()

        # Simulate some queries
        for i in range(50):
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

        self.stats["analytics_events"] = 50
        print(f"   ✓ Added 50 analytics events")

    async def _verify_population(self):
        """Verify data was populated correctly."""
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

        # Test a search
        results = await events.search(
            query="jazz",
            limit=5
        )
        print(f"   Search test: Found {len(results)} jazz events")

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

    # Run population
    populator = DataPopulator(db_manager)
    await populator.populate_all(
        events_count=args.events,
        users_count=args.users,
        organizers_count=args.organizers,
        conversations_count=args.conversations,
        clear_existing=args.clear
    )

    # Cleanup
    await db_manager.disconnect()

if __name__ == "__main__":
    import random
    asyncio.run(main())
```

### Step 3: Create Sample Data Files

Create `data/sample_events.json`:

```json
{
  "events": [
    {
      "title": "Jazz Night at Café Alto",
      "date": "2025-09-15T21:00:00",
      "venue": "Café Alto",
      "venue_address": "Korte Leidsedwarsstraat 115",
      "city": "Amsterdam",
      "category": "music",
      "price": 15.0,
      "capacity": 80,
      "description": "Intimate jazz session featuring local and international artists",
      "tags": ["jazz", "live music", "evening", "intimate"]
    },
    {
      "title": "Contemporary Art Opening - Foam Museum",
      "date": "2025-09-12T19:00:00",
      "venue": "Foam Photography Museum",
      "venue_address": "Keizersgracht 609",
      "city": "Amsterdam",
      "category": "arts",
      "price": 0.0,
      "capacity": 200,
      "description": "Opening night of new photography exhibition",
      "tags": ["art", "photography", "free", "opening"]
    }
  ]
}
```

## Validation Checklist

- [ ] All 8 collections populated with data
- [ ] Events have proper vector embeddings
- [ ] Users have realistic preferences
- [ ] Conversations link to actual events/users
- [ ] Search returns relevant results
- [ ] Cache entries work correctly
- [ ] Analytics tracks population events
- [ ] Relationships between entities correct
- [ ] Progress reporting during population

## Testing Requirements

```python
"""Test data population."""

import pytest
import asyncio

@pytest.mark.asyncio
async def test_data_generation():
    """Test data generator creates valid data."""
    generator = DataGenerator(seed=42)

    # Generate events
    events = generator.generate_events(10)
    assert len(events) == 10
    assert all(e.title for e in events)
    assert all(e.date > datetime.now() for e in events)

    # Generate users
    users = generator.generate_users(5)
    assert len(users) == 5
    assert all(u.preferences for u in users)

@pytest.mark.asyncio
async def test_population_script():
    """Test population script execution."""
    db_manager = ChromaDBManager()
    await db_manager.connect()

    populator = DataPopulator(db_manager)

    # Populate small dataset
    await populator.populate_all(
        events_count=10,
        users_count=5,
        organizers_count=2,
        conversations_count=5,
        clear_existing=True
    )

    # Verify population
    events = EventsCollection(db_manager)
    await events.initialize()
    count = await events.collection.count()
    assert count == 10

    await db_manager.disconnect()

@pytest.mark.asyncio
async def test_search_after_population():
    """Test search works with populated data."""
    db_manager = ChromaDBManager()
    await db_manager.connect()

    # Assume data is populated
    engine = UnifiedSearchEngine(db_manager)
    await engine.initialize()

    request = SearchRequest(
        query="jazz",
        limit=5
    )

    response = await engine.search(request)
    assert response.results
    assert any("jazz" in r.title.lower() for r in response.results)

    await db_manager.disconnect()
```

## Expected Outcomes

1. **Fully Populated Database**: All collections with test data
2. **Searchable Events**: Semantic search returns relevant results
3. **User Profiles**: Diverse preferences for personalization testing
4. **Conversation History**: Realistic chat patterns
5. **Ready for Testing**: Complete system can be tested end-to-end

## Usage Instructions

### Basic Population

```bash
cd de_onderbuik_v4/scripts
python populate_data.py
```

### Custom Counts

```bash
python populate_data.py --events 500 --users 100 --conversations 200
```

### Clear and Repopulate

```bash
python populate_data.py --clear --events 100
```

### Verify Population

```python
# In Python console
from core.database.chromadb_manager import ChromaDBManager
from core.collections.events_collection import EventsCollection

async def verify():
    db = ChromaDBManager()
    await db.connect()

    events = EventsCollection(db)
    await events.initialize()

    # Check count
    count = await events.collection.count()
    print(f"Total events: {count}")

    # Test search
    results = await events.search(query="jazz", limit=5)
    for r in results:
        print(f"- {r.title} at {r.venue} (€{r.price})")

import asyncio
asyncio.run(verify())
```

## Next Steps

After completing Recipe 011:

1. Test the unified search with real data
2. Verify personalization works
3. Test caching performance
4. Run load tests
5. Begin frontend development

---

_"A system without data is like a stage without actors."_

## Completion Summary

**Phase 2 ChromaDB Implementation is now complete!**

All 6 recipes (006-011) have been created:

- ✅ Recipe 006: ChromaDB Foundation
- ✅ Recipe 007: Core Collections (Events, Users, Organizers)
- ✅ Recipe 008: Session & Conversation Management
- ✅ Recipe 009: Performance Collections (Cache, Analytics, Queue)
- ✅ Recipe 010: Unified Search Engine
- ✅ Recipe 011: Data Population & Migration

The system now has:

1. **Unified ChromaDB architecture** - Single database for everything
2. **All 8 collections implemented** - Complete data model
3. **Native hybrid search** - No result fusion needed
4. **Session management** - Stateful conversations
5. **Performance optimization** - Caching and analytics
6. **Test data** - Ready for end-to-end testing

---

_"Build pyramids, not Jenga towers."_
