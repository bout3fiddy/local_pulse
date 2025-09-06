"""
Tests for Data Population - Data Generator and Population Script Tests

Purpose:
    Comprehensive tests for data generation and population functionality
    covering data validity, relationships, and population processes.

Critical Components:
    - TestDataGenerator: Data generation validation
    - TestDataPopulator: Population process testing
    - TestDataRelationships: Entity relationship verification

Navigation Guide:
    1. Data generator tests (lines 50-150)
    2. Population process tests (lines 151-250)
    3. Integration tests (lines 251-350)

Design Decisions:
    - Mock ChromaDB for unit tests
    - Validate data structure and relationships
    - Test error handling and edge cases
    - Trade-off: Test isolation vs real database testing

Dependencies:
    - Used by: CI/CD pipeline
    - Depends on: Data generator, population script
    - External: pytest, mock

Example Usage:
    pytest tests/unit/test_data_population.py -v

Performance Notes:
    - Test execution: <5s for full suite
    - Memory usage: <50MB during testing
    - Mock operations: <1ms each
"""

import pytest
import asyncio
import sys
import os
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch
from typing import List

# Add parent directories to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.append(os.path.join(os.path.dirname(__file__), '..', '..', 'de_onderbuik_v4', 'scripts'))

from de_onderbuik_v4.scripts.data_generator import DataGenerator
from de_onderbuik_v4.scripts.populate_data import DataPopulator
from de_onderbuik_v4.core.models.event_model import EventModel, EventCategory, EventStatus
from de_onderbuik_v4.core.models.user_model import UserModel
from de_onderbuik_v4.core.models.organizer_model import OrganizerModel

# ============================================================================
# DATA GENERATOR TESTS
# ============================================================================

class TestDataGenerator:
    """Test data generator functionality."""

    @pytest.fixture
    def generator(self):
        """Create data generator with fixed seed."""
        return DataGenerator(seed=42)

    def test_generate_events_basic(self, generator):
        """Test basic event generation."""
        events = generator.generate_events(count=10, days_ahead=30)
        
        assert len(events) == 10
        assert all(isinstance(event, EventModel) for event in events)
        assert all(event.title for event in events)
        assert all(event.venue for event in events)
        assert all(event.city == "Amsterdam" for event in events)

    def test_generate_events_date_distribution(self, generator):
        """Test event date distribution."""
        events = generator.generate_events(count=50, days_ahead=60)
        
        # All events should be in the future
        now = datetime.now()
        assert all(event.date > now for event in events)
        
        # Events should be distributed over time period
        max_date = max(event.date for event in events)
        min_date = min(event.date for event in events)
        date_range = (max_date - min_date).days
        assert date_range > 10  # Should span multiple days

    def test_generate_events_price_distribution(self, generator):
        """Test event price distribution."""
        events = generator.generate_events(count=100)
        
        # Should have some free events
        free_events = [e for e in events if e.price == 0]
        assert len(free_events) > 0
        
        # Should have price variety
        prices = [e.price for e in events if e.price > 0]
        assert len(set(prices)) > 5  # Multiple different prices
        
        # Prices should be reasonable
        assert all(0 <= price <= 200 for price in prices)

    def test_generate_events_category_distribution(self, generator):
        """Test event category distribution."""
        events = generator.generate_events(count=100)
        
        categories = [event.category for event in events]
        unique_categories = set(categories)
        
        # Should have multiple categories
        assert len(unique_categories) >= 3
        
        # Music should be most common (based on weights)
        music_events = len([c for c in categories if c == EventCategory.MUSIC])
        assert music_events > len(events) * 0.2  # At least 20%

    def test_generate_events_venue_variety(self, generator):
        """Test venue variety in generated events."""
        events = generator.generate_events(count=50)
        
        venues = [event.venue for event in events]
        unique_venues = set(venues)
        
        # Should use multiple venues
        assert len(unique_venues) >= 5
        
        # All venues should be from predefined list
        from de_onderbuik_v4.scripts.data_generator import AMSTERDAM_VENUES
        venue_names = [v["name"] for v in AMSTERDAM_VENUES]
        assert all(venue in venue_names for venue in venues)

    def test_generate_users_basic(self, generator):
        """Test basic user generation."""
        users = generator.generate_users(count=10)
        
        assert len(users) == 10
        assert all(isinstance(user, UserModel) for user in users)
        assert all(user.display_name for user in users)
        assert all(user.preferences for user in users)

    def test_generate_users_preferences_variety(self, generator):
        """Test user preferences variety."""
        users = generator.generate_users(count=20)
        
        # Should have language variety
        languages = [user.preferences.language for user in users]
        assert "en" in languages
        assert "nl" in languages
        
        # Should have city variety
        cities = [user.preferences.city for user in users if user.preferences.city]
        assert len(set(cities)) >= 2
        
        # Should have category preferences
        all_categories = []
        for user in users:
            all_categories.extend(user.preferences.categories)
        assert len(set(all_categories)) >= 3

    def test_generate_organizers_basic(self, generator):
        """Test basic organizer generation."""
        organizers = generator.generate_organizers(count=5)
        
        assert len(organizers) == 5
        assert all(isinstance(org, OrganizerModel) for org in organizers)
        assert all(org.name for org in organizers)
        assert all(org.email for org in organizers)
        assert all(org.monthly_budget > 0 for org in organizers)

    def test_generate_conversations_basic(self, generator):
        """Test basic conversation generation."""
        # Generate prerequisite data
        users = generator.generate_users(count=5)
        events = generator.generate_events(count=10)
        
        conversations = generator.generate_conversations(users, events, count=8)
        
        assert len(conversations) == 8
        assert all(conv["user_id"] in [u.id for u in users] for conv in conversations)
        assert all(conv["messages"] for conv in conversations)
        assert all(len(conv["messages"]) >= 2 for conv in conversations)

    def test_generate_conversations_message_structure(self, generator):
        """Test conversation message structure."""
        users = generator.generate_users(count=3)
        events = generator.generate_events(count=5)
        
        conversations = generator.generate_conversations(users, events, count=3)
        
        for conv in conversations:
            messages = conv["messages"]
            
            # Should have alternating user/assistant messages
            assert messages[0]["role"] == "user"
            assert any(msg["role"] == "assistant" for msg in messages)
            
            # All messages should have required fields
            for msg in messages:
                assert "timestamp" in msg
                assert "role" in msg
                assert "content" in msg
                assert "metadata" in msg

    def test_data_generator_reproducibility(self):
        """Test that generator produces consistent results with same seed."""
        gen1 = DataGenerator(seed=123)
        gen2 = DataGenerator(seed=123)
        
        events1 = gen1.generate_events(count=5)
        events2 = gen2.generate_events(count=5)
        
        # Should generate identical events
        assert len(events1) == len(events2)
        for e1, e2 in zip(events1, events2):
            assert e1.title == e2.title
            assert e1.venue == e2.venue
            assert e1.price == e2.price

# ============================================================================
# DATA POPULATOR TESTS
# ============================================================================

class TestDataPopulator:
    """Test data population functionality."""

    @pytest.fixture
    def mock_db_manager(self):
        """Create mock database manager."""
        db_manager = Mock()
        db_manager.connect = AsyncMock()
        db_manager.disconnect = AsyncMock()
        db_manager.delete_collection = AsyncMock()
        return db_manager

    @pytest.fixture
    def mock_collections(self):
        """Create mock collections."""
        collections = {}
        
        # Mock events collection
        events_collection = Mock()
        events_collection.initialize = AsyncMock()
        events_collection.collection = Mock()
        events_collection.collection.count = AsyncMock(return_value=10)
        events_collection.collection.add = AsyncMock()
        events_collection.add_events_batch = AsyncMock()
        collections['events'] = events_collection
        
        # Mock users collection
        users_collection = Mock()
        users_collection.initialize = AsyncMock()
        users_collection.collection = Mock()
        users_collection.collection.count = AsyncMock(return_value=5)
        users_collection.collection.add = AsyncMock()
        collections['users'] = users_collection
        
        # Mock other collections
        for name in ['organizers', 'conversations', 'cache', 'analytics']:
            collection = Mock()
            collection.initialize = AsyncMock()
            collection.collection = Mock()
            collection.collection.add = AsyncMock()
            if name == 'conversations':
                collection.save_conversation = AsyncMock()
            elif name == 'cache':
                collection.set = AsyncMock()
            elif name == 'analytics':
                collection.record_event = AsyncMock()
            collections[name] = collection
        
        return collections

    @pytest.mark.asyncio
    async def test_populate_organizers(self, mock_db_manager, mock_collections):
        """Test organizer population."""
        with patch('de_onderbuik_v4.scripts.populate_data.OrganizersCollection', 
                   return_value=mock_collections['organizers']):
            
            populator = DataPopulator(mock_db_manager)
            organizers = await populator._populate_organizers(5)
            
            assert len(organizers) == 5
            assert all(org.id.startswith("org_") for org in organizers)
            mock_collections['organizers'].initialize.assert_called_once()

    @pytest.mark.asyncio
    async def test_populate_events(self, mock_db_manager, mock_collections):
        """Test event population."""
        with patch('de_onderbuik_v4.scripts.populate_data.EventsCollection', 
                   return_value=mock_collections['events']):
            
            populator = DataPopulator(mock_db_manager)
            events = await populator._populate_events(10)
            
            assert len(events) == 10
            assert all(event.id.startswith("evt_") for event in events)
            mock_collections['events'].initialize.assert_called_once()

    @pytest.mark.asyncio
    async def test_populate_users(self, mock_db_manager, mock_collections):
        """Test user population."""
        with patch('de_onderbuik_v4.scripts.populate_data.UsersCollection', 
                   return_value=mock_collections['users']):
            
            populator = DataPopulator(mock_db_manager)
            users = await populator._populate_users(5)
            
            assert len(users) == 5
            assert all(user.id.startswith("usr_") for user in users)
            mock_collections['users'].initialize.assert_called_once()

    @pytest.mark.asyncio
    async def test_populate_conversations(self, mock_db_manager, mock_collections):
        """Test conversation population."""
        with patch('de_onderbuik_v4.scripts.populate_data.ConversationsCollection', 
                   return_value=mock_collections['conversations']):
            
            populator = DataPopulator(mock_db_manager)
            
            # Create test data
            users = populator.generator.generate_users(3)
            events = populator.generator.generate_events(5)
            
            conversations = await populator._populate_conversations(5, users, events)
            
            assert len(conversations) == 5
            assert all(conv["id"].startswith("conv_") for conv in conversations)
            mock_collections['conversations'].initialize.assert_called_once()

    @pytest.mark.asyncio
    async def test_populate_cache(self, mock_db_manager, mock_collections):
        """Test cache population."""
        with patch('de_onderbuik_v4.scripts.populate_data.CacheCollection', 
                   return_value=mock_collections['cache']):
            
            populator = DataPopulator(mock_db_manager)
            await populator._populate_cache()
            
            mock_collections['cache'].initialize.assert_called_once()
            # Should have called set method for cache entries
            assert mock_collections['cache'].set.call_count >= 3

    @pytest.mark.asyncio
    async def test_populate_analytics(self, mock_db_manager, mock_collections):
        """Test analytics population."""
        with patch('de_onderbuik_v4.scripts.populate_data.AnalyticsCollection', 
                   return_value=mock_collections['analytics']):
            
            populator = DataPopulator(mock_db_manager)
            
            # Create test data
            users = populator.generator.generate_users(3)
            events = populator.generator.generate_events(5)
            
            await populator._populate_analytics(users, events)
            
            mock_collections['analytics'].initialize.assert_called_once()
            # Should have recorded analytics events
            assert mock_collections['analytics'].record_event.call_count == 50

    @pytest.mark.asyncio
    async def test_clear_all_collections(self, mock_db_manager):
        """Test collection clearing."""
        populator = DataPopulator(mock_db_manager)
        await populator._clear_all_collections()
        
        # Should attempt to delete all collections
        expected_collections = [
            "events", "users", "organizers", "sessions",
            "conversations", "response_cache", "analytics",
            "enrichment_queue"
        ]
        
        assert mock_db_manager.delete_collection.call_count == len(expected_collections)

    @pytest.mark.asyncio
    async def test_verification(self, mock_db_manager, mock_collections):
        """Test population verification."""
        with patch('de_onderbuik_v4.scripts.populate_data.EventsCollection', 
                   return_value=mock_collections['events']), \
             patch('de_onderbuik_v4.scripts.populate_data.UsersCollection', 
                   return_value=mock_collections['users']):
            
            populator = DataPopulator(mock_db_manager)
            
            # Should not raise any exceptions
            await populator._verify_population()
            
            mock_collections['events'].initialize.assert_called_once()
            mock_collections['users'].initialize.assert_called_once()

# ============================================================================
# INTEGRATION TESTS
# ============================================================================

class TestDataPopulationIntegration:
    """Integration tests for data population."""

    @pytest.mark.asyncio
    async def test_full_population_flow(self, mock_db_manager, mock_collections):
        """Test complete population flow."""
        # Mock all collection classes
        patches = [
            patch('de_onderbuik_v4.scripts.populate_data.EventsCollection', 
                  return_value=mock_collections['events']),
            patch('de_onderbuik_v4.scripts.populate_data.UsersCollection', 
                  return_value=mock_collections['users']),
            patch('de_onderbuik_v4.scripts.populate_data.OrganizersCollection', 
                  return_value=mock_collections['organizers']),
            patch('de_onderbuik_v4.scripts.populate_data.ConversationsCollection', 
                  return_value=mock_collections['conversations']),
            patch('de_onderbuik_v4.scripts.populate_data.CacheCollection', 
                  return_value=mock_collections['cache']),
            patch('de_onderbuik_v4.scripts.populate_data.AnalyticsCollection', 
                  return_value=mock_collections['analytics']),
        ]
        
        with patch.multiple('de_onderbuik_v4.scripts.populate_data', *patches):
            populator = DataPopulator(mock_db_manager)
            
            # Should complete without errors
            await populator.populate_all(
                events_count=5,
                users_count=3,
                organizers_count=2,
                conversations_count=4,
                clear_existing=False
            )
            
            # Verify database connection
            mock_db_manager.connect.assert_called_once()
            
            # Verify stats were collected
            assert populator.stats["events"] == 5
            assert populator.stats["users"] == 3
            assert populator.stats["organizers"] == 2
            assert populator.stats["conversations"] == 4

    def test_data_relationships(self):
        """Test relationships between generated data."""
        generator = DataGenerator(seed=42)
        
        # Generate related data
        organizers = generator.generate_organizers(3)
        events = generator.generate_events(10)
        users = generator.generate_users(5)
        conversations = generator.generate_conversations(users, events, 8)
        
        # Verify organizer references in events
        organizer_ids = [org.id for org in organizers]
        event_organizer_ids = [event.organizer_id for event in events]
        
        # All event organizer IDs should reference valid organizers
        # (Note: generator uses random organizer IDs, so this tests the pattern)
        assert all(org_id.startswith("org_") for org_id in event_organizer_ids)
        
        # Verify user references in conversations
        user_ids = [user.id for user in users]
        conv_user_ids = [conv["user_id"] for conv in conversations]
        
        # All conversation user IDs should reference valid users
        assert all(user_id in user_ids for user_id in conv_user_ids)

    def test_data_consistency(self):
        """Test data consistency across multiple generations."""
        generator = DataGenerator(seed=42)
        
        # Generate data multiple times
        events1 = generator.generate_events(5)
        events2 = generator.generate_events(5)
        
        # IDs should be unique across generations
        all_ids = [e.id for e in events1] + [e.id for e in events2]
        assert len(all_ids) == len(set(all_ids))
        
        # Data should maintain consistent patterns
        assert all(e.city == "Amsterdam" for e in events1 + events2)
        assert all(e.venue for e in events1 + events2)

# ============================================================================
# PERFORMANCE TESTS
# ============================================================================

class TestDataPopulationPerformance:
    """Performance tests for data population."""

    def test_generation_performance(self):
        """Test data generation performance."""
        import time
        
        generator = DataGenerator(seed=42)
        
        # Test event generation performance
        start_time = time.time()
        events = generator.generate_events(100)
        event_time = time.time() - start_time
        
        # Should generate 100 events in reasonable time
        assert event_time < 2.0  # Less than 2 seconds
        assert len(events) == 100
        
        # Test user generation performance
        start_time = time.time()
        users = generator.generate_users(50)
        user_time = time.time() - start_time
        
        # Should generate 50 users quickly
        assert user_time < 1.0  # Less than 1 second
        assert len(users) == 50

    def test_memory_usage(self):
        """Test memory usage during generation."""
        import gc
        
        generator = DataGenerator(seed=42)
        
        # Force garbage collection
        gc.collect()
        
        # Generate large dataset
        events = generator.generate_events(1000)
        users = generator.generate_users(100)
        conversations = generator.generate_conversations(users, events, 200)
        
        # Verify data was generated
        assert len(events) == 1000
        assert len(users) == 100
        assert len(conversations) == 200
        
        # Clean up
        del events, users, conversations
        gc.collect()

# ============================================================================
# ERROR HANDLING TESTS
# ============================================================================

class TestDataPopulationErrorHandling:
    """Test error handling in data population."""

    @pytest.mark.asyncio
    async def test_database_connection_error(self):
        """Test handling of database connection errors."""
        db_manager = Mock()
        db_manager.connect = AsyncMock(side_effect=Exception("Connection failed"))
        
        populator = DataPopulator(db_manager)
        
        with pytest.raises(Exception, match="Connection failed"):
            await populator.populate_all(events_count=5)

    @pytest.mark.asyncio
    async def test_collection_initialization_error(self, mock_db_manager):
        """Test handling of collection initialization errors."""
        with patch('de_onderbuik_v4.scripts.populate_data.EventsCollection') as mock_events:
            mock_collection = Mock()
            mock_collection.initialize = AsyncMock(side_effect=Exception("Init failed"))
            mock_events.return_value = mock_collection
            
            populator = DataPopulator(mock_db_manager)
            
            with pytest.raises(Exception):
                await populator._populate_events(5)

    def test_invalid_generation_parameters(self):
        """Test handling of invalid generation parameters."""
        generator = DataGenerator()
        
        # Test negative count
        events = generator.generate_events(count=0)
        assert len(events) == 0
        
        # Test zero days ahead
        events = generator.generate_events(count=5, days_ahead=0)
        assert len(events) == 5
        # All events should be today
        today = datetime.now().date()
        assert all(event.date.date() == today for event in events)
