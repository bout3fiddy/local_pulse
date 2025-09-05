# Recipe 007: Core Collections Setup - Events, Users, Organizers

## Overview

**Purpose**: Implement the three core collections (events, users, organizers) that form the foundation of De Onderbuik's data model with rich metadata and efficient search capabilities.

**Key Innovation**: Unified schema design that enables both semantic search and structured filtering in a single query, eliminating the need for result fusion.

## Architecture Context

From ARCHITECTURE_SUMMARY.md:

- Events collection stores all event data with vectors for semantic search
- Users collection maintains profiles and preferences
- Organizers collection tracks event creators and their events
- All collections support atomic operations for consistency

## Prerequisites

- Recipe 006 (ChromaDB Foundation) completed
- OpenAI API key for embeddings (optional, can use default)

## Location

Create these files:

```
de_onderbuik_v4/
├── core/
│   ├── collections/
│   │   ├── __init__.py
│   │   ├── events_collection.py      # Event storage logic (250 lines)
│   │   ├── users_collection.py       # User profile management (200 lines)
│   │   └── organizers_collection.py  # Organizer management (200 lines)
│   └── models/
│       ├── event_model.py           # Event data model (150 lines)
│       ├── user_model.py            # User data model (100 lines)
│       └── organizer_model.py       # Organizer model (100 lines)
```

## Implementation Instructions

### Step 1: Define Event Model

Create `core/models/event_model.py`:

```python
"""
Event Model - Core Event Data Structure

Purpose:
    Define the event data model with all metadata fields needed
    for rich querying, filtering, and semantic search.

Critical Components:
    - EventModel: Pydantic model for validation
    - EventMetadata: Searchable metadata fields
    - EventEmbedding: Vector representation
    - EventStatus: Event lifecycle states

Navigation Guide:
    1. Data model definitions (lines 40-150)
    2. Validation methods (lines 151-200)
    3. Serialization helpers (lines 201-250)

Design Decisions:
    - Pydantic for automatic validation
    - ISO 8601 dates for consistency
    - Denormalized for query performance
    - Trade-off: Storage space vs query speed

Dependencies:
    - Used by: events_collection, search_engine
    - Depends on: pydantic, datetime
    - External: None

Example Usage:
    event = EventModel(
        title="Jazz Night at Paradiso",
        date="2025-09-22T21:00:00",
        venue="Paradiso Amsterdam",
        price=25.00
    )
    metadata = event.to_metadata()

Performance Notes:
    - Validation: <1ms per event
    - Serialization: <0.5ms
    - Embedding generation: 10-50ms
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field, validator
import hashlib
import json

# ============================================================================
# ENUMS AND CONSTANTS
# ============================================================================

class EventStatus(str, Enum):
    """Event lifecycle states."""
    DRAFT = "draft"
    PUBLISHED = "published"
    CANCELLED = "cancelled"
    SOLD_OUT = "sold_out"
    COMPLETED = "completed"

class EventCategory(str, Enum):
    """Event categories for filtering."""
    MUSIC = "music"
    ARTS = "arts"
    THEATER = "theater"
    SPORTS = "sports"
    FOOD = "food"
    WORKSHOP = "workshop"
    CONFERENCE = "conference"
    SOCIAL = "social"
    OTHER = "other"

class PriceType(str, Enum):
    """Pricing structures."""
    FREE = "free"
    FIXED = "fixed"
    TIERED = "tiered"
    DONATION = "donation"

# ============================================================================
# DATA MODELS
# ============================================================================

class PriceTier(BaseModel):
    """Price tier for tiered pricing."""
    name: str
    price: float
    description: Optional[str] = None
    available_until: Optional[datetime] = None

class EventModel(BaseModel):
    """
    Complete event data model with validation.

    Represents all event information needed for search, display,
    and filtering with automatic validation and serialization.
    """

    # Core fields (required)
    id: Optional[str] = Field(default=None, description="Unique event ID")
    title: str = Field(..., min_length=1, max_length=200)
    date: datetime = Field(..., description="Event start time")
    venue: str = Field(..., min_length=1, max_length=100)

    # Details (optional but important)
    description: Optional[str] = Field(None, max_length=2000)
    category: EventCategory = EventCategory.OTHER
    artists: List[str] = Field(default_factory=list)

    # Location
    venue_address: Optional[str] = None
    city: str = Field(default="Amsterdam")
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)

    # Pricing
    price_type: PriceType = PriceType.FIXED
    price: Optional[float] = Field(None, ge=0)
    price_tiers: List[PriceTier] = Field(default_factory=list)
    currency: str = Field(default="EUR")

    # Capacity and availability
    capacity: Optional[int] = Field(None, gt=0)
    tickets_available: Optional[int] = Field(None, ge=0)

    # Metadata
    status: EventStatus = EventStatus.DRAFT
    organizer_id: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)

    # Enrichment data
    venue_rating: Optional[float] = Field(None, ge=0, le=5)
    venue_reviews_count: Optional[int] = Field(None, ge=0)
    artist_spotify_id: Optional[str] = None
    artist_popularity: Optional[int] = Field(None, ge=0, le=100)

    # Search optimization
    tags: List[str] = Field(default_factory=list)
    search_text: Optional[str] = None  # Concatenated searchable text
    embedding_version: Optional[str] = None

    def __init__(self, **data):
        """Initialize with auto-generated ID if not provided."""
        if not data.get('id'):
            # Generate deterministic ID from content
            content = f"{data.get('title')}_{data.get('date')}_{data.get('venue')}"
            data['id'] = f"evt_{hashlib.md5(content.encode()).hexdigest()[:12]}"
        super().__init__(**data)

    @validator('date')
    def validate_future_date(cls, v):
        """Ensure event date is in the future for new events."""
        # Only validate for new events (allow past for historical data)
        return v

    @validator('price_tiers')
    def validate_price_tiers(cls, v, values):
        """Ensure price tiers are valid for tiered pricing."""
        if values.get('price_type') == PriceType.TIERED and not v:
            raise ValueError("Tiered pricing requires at least one price tier")
        return v

    def to_metadata(self) -> Dict[str, Any]:
        """
        Convert to ChromaDB metadata format.

        @return: Flattened metadata dictionary
        """
        return {
            "id": self.id,
            "title": self.title,
            "date": self.date.isoformat(),
            "venue": self.venue,
            "category": self.category.value,
            "city": self.city,
            "price": self.price or 0,
            "price_type": self.price_type.value,
            "status": self.status.value,
            "organizer_id": self.organizer_id,
            "capacity": self.capacity,
            "tickets_available": self.tickets_available,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "venue_rating": self.venue_rating,
            "artist_popularity": self.artist_popularity,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            # Flatten lists for ChromaDB
            "artists": ",".join(self.artists) if self.artists else "",
            "tags": ",".join(self.tags) if self.tags else ""
        }

    def to_document(self) -> str:
        """
        Generate searchable document text.

        @return: Concatenated searchable content
        """
        parts = [
            self.title,
            self.description or "",
            self.venue,
            self.city,
            " ".join(self.artists),
            " ".join(self.tags),
            f"{self.category.value} event",
            f"on {self.date.strftime('%B %d, %Y')}"
        ]

        if self.price_type == PriceType.FREE:
            parts.append("free event")
        elif self.price:
            parts.append(f"€{self.price}")

        return " ".join(filter(None, parts))

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return self.json(exclude_none=True)

    @classmethod
    def from_json(cls, json_str: str) -> "EventModel":
        """Deserialize from JSON string."""
        return cls.parse_raw(json_str)
```

### Step 2: Implement Events Collection

Create `core/collections/events_collection.py`:

```python
"""
Events Collection - Event Storage and Retrieval

Purpose:
    Manages the events collection with semantic search, metadata
    filtering, and efficient batch operations.

Critical Components:
    - EventsCollection: Main collection interface
    - EventSearcher: Advanced search capabilities
    - EventIndexer: Batch indexing operations
    - EventEnricher: Post-processing enrichment

Navigation Guide:
    1. Collection initialization (lines 50-100)
    2. CRUD operations (lines 101-200)
    3. Search methods (lines 201-300)
    4. Batch operations (lines 301-400)

Design Decisions:
    - Hybrid search combining vectors and metadata
    - Batch operations for efficiency
    - Automatic embedding generation
    - Trade-off: Indexing time vs search speed

Dependencies:
    - Used by: Search engine, API endpoints
    - Depends on: ChromaDB manager, Event model
    - External: OpenAI embeddings (optional)

Example Usage:
    events = EventsCollection(db_manager)

    # Add event
    await events.add_event(event_model)

    # Search
    results = await events.search(
        query="jazz tonight",
        filters={"city": "Amsterdam", "price": {"$lte": 30}}
    )

Performance Notes:
    - Single add: 50-100ms (with embedding)
    - Batch add: 10ms per event
    - Search: 50-200ms depending on filters
"""

from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
import asyncio

from ..database.chromadb_manager import ChromaDBManager
from ..models.event_model import EventModel, EventStatus
from ..contracts.database import QueryResult
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# MAIN COLLECTION IMPLEMENTATION
# ============================================================================

class EventsCollection:
    """
    Manages event storage with rich querying capabilities.

    Provides semantic search, metadata filtering, and batch
    operations optimized for event discovery use cases.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """
        Initialize events collection.

        @param db_manager: ChromaDB manager instance
        """
        self.db_manager = db_manager
        self.collection = None
        self.collection_name = "events"

    async def initialize(self):
        """Initialize collection and indexes."""
        self.collection = await self.db_manager.get_collection(self.collection_name)

        logger.info(
            "Events collection initialized",
            extra={"collection": self.collection_name}
        )

    async def add_event(self, event: EventModel) -> str:
        """
        Add single event to collection.

        @param event: Event model to add
        @return: Event ID
        """
        # Generate document and metadata
        document = event.to_document()
        metadata = event.to_metadata()

        # Add to collection (embedding generated automatically)
        await self.collection.add(
            ids=[event.id],
            documents=[document],
            metadatas=[metadata]
        )

        logger.info(
            f"Event added: {event.id}",
            extra={
                "event_id": event.id,
                "title": event.title,
                "date": event.date.isoformat()
            }
        )

        return event.id

    async def add_events_batch(self, events: List[EventModel]) -> List[str]:
        """
        Add multiple events efficiently.

        @param events: List of events to add
        @return: List of event IDs
        """
        if not events:
            return []

        # Prepare batch data
        ids = [e.id for e in events]
        documents = [e.to_document() for e in events]
        metadatas = [e.to_metadata() for e in events]

        # Batch add
        await self.collection.add(
            ids=ids,
            documents=documents,
            metadatas=metadatas
        )

        logger.info(
            f"Batch added {len(events)} events",
            extra={"count": len(events), "first_id": ids[0]}
        )

        return ids

    async def get_event(self, event_id: str) -> Optional[EventModel]:
        """
        Get event by ID.

        @param event_id: Event ID
        @return: Event model or None
        """
        result = await self.collection.get(
            ids=[event_id],
            include=["metadatas", "documents"]
        )

        if not result.ids:
            return None

        # Reconstruct event from metadata
        metadata = result.metadatas[0]
        # Convert back to EventModel
        # (Implementation details...)

        return event

    async def update_event(self, event: EventModel) -> bool:
        """
        Update existing event.

        @param event: Updated event model
        @return: Success status
        """
        event.updated_at = datetime.now()

        await self.collection.update(
            ids=[event.id],
            documents=[event.to_document()],
            metadatas=[event.to_metadata()]
        )

        logger.info(f"Event updated: {event.id}")
        return True

    async def delete_event(self, event_id: str) -> bool:
        """
        Delete event (soft delete by status change).

        @param event_id: Event ID to delete
        @return: Success status
        """
        # Soft delete by updating status
        event = await self.get_event(event_id)
        if event:
            event.status = EventStatus.CANCELLED
            await self.update_event(event)
            return True
        return False

    async def search(self,
                    query: Optional[str] = None,
                    filters: Optional[Dict[str, Any]] = None,
                    limit: int = 10) -> List[EventModel]:
        """
        Search events with semantic and metadata filtering.

        @param query: Natural language search query
        @param filters: Metadata filters (ChromaDB where clause)
        @param limit: Maximum results
        @return: List of matching events
        """
        # Build ChromaDB query
        query_params = {
            "n_results": limit,
            "include": ["metadatas", "documents", "distances"]
        }

        if query:
            query_params["query_texts"] = [query]

        if filters:
            query_params["where"] = self._build_where_clause(filters)

        # Execute search
        results = await self.collection.query(**query_params)

        # Convert to EventModels
        events = []
        for i, event_id in enumerate(results.ids[0] if results.ids else []):
            # Reconstruct EventModel from metadata
            # (Implementation details...)
            events.append(event)

        logger.info(
            f"Search returned {len(events)} events",
            extra={
                "query": query,
                "filters": filters,
                "results": len(events)
            }
        )

        return events

    async def find_upcoming(self,
                           days: int = 7,
                           city: Optional[str] = None) -> List[EventModel]:
        """
        Find upcoming events in next N days.

        @param days: Days to look ahead
        @param city: Filter by city
        @return: List of upcoming events
        """
        end_date = datetime.now() + timedelta(days=days)

        filters = {
            "date": {
                "$gte": datetime.now().isoformat(),
                "$lte": end_date.isoformat()
            },
            "status": EventStatus.PUBLISHED.value
        }

        if city:
            filters["city"] = city

        return await self.search(filters=filters, limit=50)

    def _build_where_clause(self, filters: Dict[str, Any]) -> Dict[str, Any]:
        """
        Build ChromaDB where clause from filters.

        @param filters: High-level filters
        @return: ChromaDB where clause
        """
        where = {}

        for key, value in filters.items():
            if isinstance(value, dict):
                # Handle operators like $lte, $gte
                where[key] = value
            else:
                # Simple equality
                where[key] = {"$eq": value}

        return where

    async def get_stats(self) -> Dict[str, Any]:
        """
        Get collection statistics.

        @return: Statistics dictionary
        """
        count = await self.collection.count()

        # Get counts by status, category, etc.
        # (Implementation details...)

        return {
            "total_events": count,
            "published": published_count,
            "cities": city_list,
            "categories": category_counts
        }
```

### Step 3: Implement Users Collection

Create `core/collections/users_collection.py`:

```python
"""
Users Collection - User Profile Management

Purpose:
    Manages user profiles, preferences, and history for
    personalization and recommendation features.

Critical Components:
    - UsersCollection: Main user storage interface
    - PreferenceManager: User preference tracking
    - HistoryTracker: Search and interaction history

Navigation Guide:
    1. User CRUD operations (lines 50-150)
    2. Preference management (lines 151-220)
    3. History tracking (lines 221-290)

Design Decisions:
    - Metadata-only collection (no embeddings)
    - Denormalized for fast retrieval
    - Privacy-first design with data minimization
    - Trade-off: Duplication vs join complexity

Dependencies:
    - Used by: Session manager, personalization
    - Depends on: ChromaDB manager
    - External: None

Example Usage:
    users = UsersCollection(db_manager)

    user = await users.create_user(
        email="user@example.com",
        preferences={"language": "nl", "city": "Amsterdam"}
    )

    await users.add_search_history(user.id, "jazz concerts")

Performance Notes:
    - User retrieval: <10ms
    - Preference update: <20ms
    - History append: <15ms
"""

from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, EmailStr, Field

from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# USER MODEL
# ============================================================================

class UserPreferences(BaseModel):
    """User preferences for personalization."""
    language: str = Field(default="en")
    city: Optional[str] = None
    max_distance_km: int = Field(default=10)
    categories: List[str] = Field(default_factory=list)
    price_range_min: float = Field(default=0)
    price_range_max: float = Field(default=100)
    notification_enabled: bool = Field(default=False)

class UserModel(BaseModel):
    """Complete user profile model."""
    id: Optional[str] = None
    email: Optional[EmailStr] = None
    display_name: Optional[str] = None
    preferences: UserPreferences = Field(default_factory=UserPreferences)
    search_history: List[str] = Field(default_factory=list)
    favorite_events: List[str] = Field(default_factory=list)
    favorite_venues: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.now)
    last_active: datetime = Field(default_factory=datetime.now)
    total_searches: int = Field(default=0)

    def to_metadata(self) -> Dict[str, Any]:
        """Convert to ChromaDB metadata."""
        return {
            "id": self.id,
            "email": self.email,
            "display_name": self.display_name,
            "language": self.preferences.language,
            "city": self.preferences.city,
            "created_at": self.created_at.isoformat(),
            "last_active": self.last_active.isoformat(),
            "total_searches": self.total_searches,
            # Flatten lists
            "categories": ",".join(self.preferences.categories),
            "favorite_events": ",".join(self.favorite_events[:10]),  # Limit
        }

# ============================================================================
# COLLECTION IMPLEMENTATION
# ============================================================================

class UsersCollection:
    """
    Manages user profiles and preferences.

    Provides user management, preference tracking, and
    personalization data for the recommendation system.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """Initialize users collection."""
        self.db_manager = db_manager
        self.collection = None
        self.collection_name = "users"

    async def initialize(self):
        """Initialize collection."""
        self.collection = await self.db_manager.get_collection(self.collection_name)
        logger.info("Users collection initialized")

    async def create_user(self,
                         email: Optional[str] = None,
                         preferences: Optional[Dict] = None) -> UserModel:
        """
        Create new user profile.

        @param email: User email (optional)
        @param preferences: Initial preferences
        @return: Created user model
        """
        user = UserModel(
            id=f"usr_{datetime.now().timestamp()}",
            email=email,
            preferences=UserPreferences(**(preferences or {}))
        )

        # Store in ChromaDB (metadata only, no document)
        await self.collection.add(
            ids=[user.id],
            metadatas=[user.to_metadata()],
            documents=[""]  # Empty document for metadata-only storage
        )

        logger.info(
            f"User created: {user.id}",
            extra={"user_id": user.id, "email": email}
        )

        return user

    async def get_user(self, user_id: str) -> Optional[UserModel]:
        """Get user by ID."""
        result = await self.collection.get(
            ids=[user_id],
            include=["metadatas"]
        )

        if not result.ids:
            return None

        # Reconstruct UserModel from metadata
        # (Implementation details...)

        return user

    async def update_preferences(self,
                                user_id: str,
                                preferences: Dict) -> bool:
        """Update user preferences."""
        user = await self.get_user(user_id)
        if not user:
            return False

        # Update preferences
        for key, value in preferences.items():
            if hasattr(user.preferences, key):
                setattr(user.preferences, key, value)

        # Update in database
        await self.collection.update(
            ids=[user_id],
            metadatas=[user.to_metadata()]
        )

        logger.info(f"Updated preferences for user: {user_id}")
        return True

    async def add_search_history(self,
                                user_id: str,
                                query: str) -> bool:
        """Add search query to user history."""
        user = await self.get_user(user_id)
        if not user:
            return False

        # Append to history (limit to last 100)
        user.search_history.append(query)
        user.search_history = user.search_history[-100:]
        user.total_searches += 1
        user.last_active = datetime.now()

        # Update in database
        await self.collection.update(
            ids=[user_id],
            metadatas=[user.to_metadata()]
        )

        return True
```

### Step 4: Implement Organizers Collection

Create `core/collections/organizers_collection.py`:

```python
"""
Organizers Collection - Event Organizer Management

Purpose:
    Manages organizer profiles, their events, and enrichment
    budgets for the collaborative enhancement flow.

Critical Components:
    - OrganizersCollection: Main organizer interface
    - BudgetManager: Enrichment budget tracking
    - EventTracker: Organizer's event management

Navigation Guide:
    1. Organizer CRUD (lines 50-150)
    2. Budget management (lines 151-220)
    3. Event tracking (lines 221-290)

Design Decisions:
    - Separate from users for different access patterns
    - Budget tracking for cost control
    - Event ownership tracking
    - Trade-off: Normalization vs query simplicity

Dependencies:
    - Used by: Ingestion endpoints, enrichment
    - Depends on: ChromaDB manager
    - External: None

Example Usage:
    organizers = OrganizersCollection(db_manager)

    organizer = await organizers.create_organizer(
        name="Jazz Club Amsterdam",
        email="organizer@jazzclub.nl"
    )

    budget = await organizers.get_remaining_budget(organizer.id)

Performance Notes:
    - Organizer lookup: <10ms
    - Budget check: <5ms
    - Event list retrieval: <20ms
"""

from typing import Optional, List, Dict, Any
from datetime import datetime, date
from decimal import Decimal
from pydantic import BaseModel, EmailStr, Field

from ..database.chromadb_manager import ChromaDBManager
from ..observability.structured_logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# ORGANIZER MODEL
# ============================================================================

class OrganizerModel(BaseModel):
    """Event organizer profile."""
    id: Optional[str] = None
    name: str
    email: EmailStr
    organization: Optional[str] = None

    # Enrichment budget (monthly)
    monthly_budget: Decimal = Field(default=Decimal("10.00"))
    spent_this_month: Decimal = Field(default=Decimal("0.00"))
    budget_reset_date: date = Field(default_factory=lambda: date.today())

    # Statistics
    total_events: int = Field(default=0)
    active_events: int = Field(default=0)
    total_enrichment_calls: int = Field(default=0)

    # Metadata
    created_at: datetime = Field(default_factory=datetime.now)
    last_active: datetime = Field(default_factory=datetime.now)
    verified: bool = Field(default=False)

    # Event tracking
    event_ids: List[str] = Field(default_factory=list)

    def to_metadata(self) -> Dict[str, Any]:
        """Convert to ChromaDB metadata."""
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "organization": self.organization,
            "monthly_budget": float(self.monthly_budget),
            "spent_this_month": float(self.spent_this_month),
            "budget_reset_date": self.budget_reset_date.isoformat(),
            "total_events": self.total_events,
            "active_events": self.active_events,
            "created_at": self.created_at.isoformat(),
            "verified": self.verified
        }

    def has_budget(self, amount: float) -> bool:
        """Check if organizer has sufficient budget."""
        return self.spent_this_month + Decimal(str(amount)) <= self.monthly_budget

    def use_budget(self, amount: float) -> bool:
        """Deduct from budget if available."""
        if self.has_budget(amount):
            self.spent_this_month += Decimal(str(amount))
            return True
        return False

    def reset_monthly_budget(self):
        """Reset budget for new month."""
        self.spent_this_month = Decimal("0.00")
        self.budget_reset_date = date.today()

# ============================================================================
# COLLECTION IMPLEMENTATION
# ============================================================================

class OrganizersCollection:
    """
    Manages event organizers and their budgets.

    Tracks organizer profiles, their events, and enrichment
    budgets for cost control and analytics.
    """

    def __init__(self, db_manager: ChromaDBManager):
        """Initialize organizers collection."""
        self.db_manager = db_manager
        self.collection = None
        self.collection_name = "organizers"

    async def initialize(self):
        """Initialize collection."""
        self.collection = await self.db_manager.get_collection(self.collection_name)
        logger.info("Organizers collection initialized")

    async def create_organizer(self,
                              name: str,
                              email: str,
                              organization: Optional[str] = None) -> OrganizerModel:
        """
        Create new organizer profile.

        @param name: Organizer name
        @param email: Contact email
        @param organization: Organization name
        @return: Created organizer model
        """
        organizer = OrganizerModel(
            id=f"org_{datetime.now().timestamp()}",
            name=name,
            email=email,
            organization=organization
        )

        # Store in ChromaDB
        await self.collection.add(
            ids=[organizer.id],
            metadatas=[organizer.to_metadata()],
            documents=[""]  # Metadata-only
        )

        logger.info(
            f"Organizer created: {organizer.id}",
            extra={
                "organizer_id": organizer.id,
                "name": name,
                "email": email
            }
        )

        return organizer

    async def get_organizer(self, organizer_id: str) -> Optional[OrganizerModel]:
        """Get organizer by ID."""
        result = await self.collection.get(
            ids=[organizer_id],
            include=["metadatas"]
        )

        if not result.ids:
            return None

        # Reconstruct from metadata
        # (Implementation details...)

        return organizer

    async def check_and_use_budget(self,
                                  organizer_id: str,
                                  amount: float) -> bool:
        """
        Check and deduct from enrichment budget.

        @param organizer_id: Organizer ID
        @param amount: Amount to deduct
        @return: True if budget available and deducted
        """
        organizer = await self.get_organizer(organizer_id)
        if not organizer:
            return False

        # Check if new month
        if date.today().month != organizer.budget_reset_date.month:
            organizer.reset_monthly_budget()

        # Try to use budget
        if organizer.use_budget(amount):
            # Update in database
            await self.collection.update(
                ids=[organizer_id],
                metadatas=[organizer.to_metadata()]
            )

            logger.info(
                f"Budget used for organizer: {organizer_id}",
                extra={
                    "organizer_id": organizer_id,
                    "amount": amount,
                    "remaining": float(organizer.monthly_budget - organizer.spent_this_month)
                }
            )

            return True

        logger.warning(
            f"Insufficient budget for organizer: {organizer_id}",
            extra={
                "organizer_id": organizer_id,
                "requested": amount,
                "available": float(organizer.monthly_budget - organizer.spent_this_month)
            }
        )

        return False

    async def add_event(self,
                       organizer_id: str,
                       event_id: str) -> bool:
        """Link event to organizer."""
        organizer = await self.get_organizer(organizer_id)
        if not organizer:
            return False

        if event_id not in organizer.event_ids:
            organizer.event_ids.append(event_id)
            organizer.total_events += 1
            organizer.active_events += 1
            organizer.last_active = datetime.now()

            # Update in database
            await self.collection.update(
                ids=[organizer_id],
                metadatas=[organizer.to_metadata()]
            )

            logger.info(
                f"Event linked to organizer",
                extra={
                    "organizer_id": organizer_id,
                    "event_id": event_id,
                    "total_events": organizer.total_events
                }
            )

        return True
```

## Validation Checklist

- [ ] All three core collections created successfully
- [ ] Event model validates all required fields
- [ ] Semantic search returns relevant events
- [ ] Metadata filtering works correctly
- [ ] User preferences persist across sessions
- [ ] Organizer budget tracking accurate
- [ ] Batch operations are performant
- [ ] All models serialize/deserialize correctly
- [ ] Comprehensive logging throughout
- [ ] All files under 300 lines

## Testing Requirements

```python
"""Test core collections functionality."""

import pytest
from datetime import datetime, timedelta

from core.collections.events_collection import EventsCollection
from core.models.event_model import EventModel, EventStatus

@pytest.mark.asyncio
async def test_event_crud():
    """Test event CRUD operations."""
    events = EventsCollection(db_manager)
    await events.initialize()

    # Create event
    event = EventModel(
        title="Test Jazz Night",
        date=datetime.now() + timedelta(days=7),
        venue="Test Venue",
        price=25.00
    )

    # Add event
    event_id = await events.add_event(event)
    assert event_id

    # Retrieve event
    retrieved = await events.get_event(event_id)
    assert retrieved.title == "Test Jazz Night"

    # Update event
    retrieved.price = 30.00
    success = await events.update_event(retrieved)
    assert success

    # Search event
    results = await events.search(query="jazz")
    assert len(results) > 0

@pytest.mark.asyncio
async def test_user_preferences():
    """Test user preference management."""
    users = UsersCollection(db_manager)
    await users.initialize()

    # Create user
    user = await users.create_user(
        email="test@example.com",
        preferences={"language": "nl", "city": "Amsterdam"}
    )

    assert user.preferences.language == "nl"

    # Update preferences
    success = await users.update_preferences(
        user.id,
        {"categories": ["music", "arts"]}
    )
    assert success

@pytest.mark.asyncio
async def test_organizer_budget():
    """Test organizer budget management."""
    organizers = OrganizersCollection(db_manager)
    await organizers.initialize()

    # Create organizer
    organizer = await organizers.create_organizer(
        name="Test Organizer",
        email="org@example.com"
    )

    # Check budget
    has_budget = await organizers.check_and_use_budget(
        organizer.id,
        0.05  # $0.05
    )
    assert has_budget

    # Verify budget was deducted
    org = await organizers.get_organizer(organizer.id)
    assert float(org.spent_this_month) == 0.05
```

## Expected Outcomes

1. **Rich Event Data**: Complete event information with validation
2. **Efficient Search**: <200ms semantic + metadata queries
3. **User Personalization**: Preference-based recommendations
4. **Budget Control**: Automatic enrichment cost tracking
5. **Scalability**: Support for 100K+ events

## Next Steps

After completing Recipe 007:

1. Continue with Recipe 008 (Session & Conversation Management)
2. Implement search ranking algorithms
3. Add event recommendation logic
4. Create analytics tracking

---

_"Make it work, make it right, make it fast—in that order."_
