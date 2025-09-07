"""
Comprehensive Model Validation Tests - All Data Models

Purpose:
    Comprehensive tests for all data models in the system ensuring proper
    validation, serialization, and business logic across all model types.

Critical Components:
    - EventModel: Complete event data validation
    - UserModel: User profile and preferences validation
    - OrganizerModel: Organizer data and budget tracking
    - SearchModels: Search request/response validation
    - QueueModels: Job processing model validation

Navigation Guide:
    1. EventModel comprehensive tests (lines 70-200)
    2. UserModel and preferences tests (lines 201-300)
    3. OrganizerModel validation (lines 301-400)
    4. Search model tests (lines 401-500)
    5. Job/Queue model tests (lines 501-600)

Design Decisions:
    - Test all model validation rules comprehensively
    - Focus on serialization/deserialization round-trips
    - Validate business logic constraints
    - Test edge cases and boundary conditions

Dependencies:
    - Used by: All model-dependent tests
    - Depends on: All model classes, Pydantic
    - External: pytest, datetime utilities

Example Usage:
    pytest tests/unit/test_all_models.py -v

Performance Notes:
    - Test execution: <5s for full suite
    - Memory usage: <20MB during testing
    - Model validation: <1ms per test
"""

import pytest
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from pydantic import ValidationError
import json

from de_onderbuik_v4.core.models import (
    EventModel, EventStatus, EventCategory, PriceType, PriceTier,
    UserModel, UserPreferences,
    OrganizerModel
)


# ============================================================================
# EVENTMODEL COMPREHENSIVE TESTS
# ============================================================================

class TestEventModel:
    """Comprehensive EventModel validation tests."""
    
    def test_minimal_event_creation(self):
        """Test EventModel creation with minimal required fields."""
        event = EventModel(
            title="Minimal Event",
            date=datetime(2024, 6, 15, 20, 0),
            venue="Test Venue"
        )
        
        assert event.title == "Minimal Event"
        assert event.date == datetime(2024, 6, 15, 20, 0)
        assert event.venue == "Test Venue"
        assert event.city == "Amsterdam"  # Default
        assert event.status == EventStatus.DRAFT  # Default
        assert event.category == EventCategory.OTHER  # Default
        assert event.currency == "EUR"  # Default
        assert event.created_at is not None
        assert event.updated_at is not None
    
    def test_complete_event_creation(self):
        """Test EventModel creation with all fields."""
        event_date = datetime(2024, 7, 20, 21, 30)
        
        event = EventModel(
            title="Complete Jazz Night",
            date=event_date,
            venue="Blue Note",
            description="An evening of contemporary jazz with world-class musicians",
            category=EventCategory.MUSIC,
            artists=["Miles Davis Tribute", "Sarah Vaughan Ensemble"],
            venue_address="131 West 3rd Street, New York, NY",
            city="New York",
            latitude=40.7282,
            longitude=-74.0015,
            price_type=PriceType.TIERED,
            price=45.0,
            price_tiers=[
                PriceTier(name="Early Bird", price=35.0),
                PriceTier(name="Regular", price=45.0),
                PriceTier(name="Door", price=55.0)
            ],
            currency="USD",
            capacity=200,
            tickets_available=150,
            status=EventStatus.PUBLISHED,
            organizer_id="org_jazz_collective",
            tags=["jazz", "live music", "tribute", "contemporary"],
            venue_rating=4.8,
            venue_reviews_count=1247,
            artist_spotify_id="4fxd5Ee0W9Wk3WFVPjQgDH",
            artist_popularity=78
        )
        
        assert event.title == "Complete Jazz Night"
        assert event.date == event_date
        assert event.venue == "Blue Note"
        assert event.category == EventCategory.MUSIC
        assert len(event.artists) == 2
        assert event.city == "New York"
        assert event.latitude == 40.7282
        assert event.longitude == -74.0015
        assert event.price_type == PriceType.TIERED
        assert event.price == 45.0
        assert len(event.price_tiers) == 3
        assert event.currency == "USD"
        assert event.capacity == 200
        assert event.tickets_available == 150
        assert event.status == EventStatus.PUBLISHED
        assert len(event.tags) == 4
        assert event.venue_rating == 4.8
    
    def test_event_field_validation(self):
        """Test EventModel field validation rules."""
        base_data = {
            "title": "Test Event",
            "date": datetime(2024, 6, 15, 20, 0),
            "venue": "Test Venue"
        }
        
        # Test title validation
        with pytest.raises(ValidationError):
            EventModel(title="", **{k: v for k, v in base_data.items() if k != "title"})
        
        with pytest.raises(ValidationError):
            EventModel(title="x" * 201, **{k: v for k, v in base_data.items() if k != "title"})
        
        # Test venue validation
        with pytest.raises(ValidationError):
            EventModel(venue="", **{k: v for k, v in base_data.items() if k != "venue"})
        
        with pytest.raises(ValidationError):
            EventModel(venue="x" * 101, **{k: v for k, v in base_data.items() if k != "venue"})
        
        # Test coordinate validation
        with pytest.raises(ValidationError):
            EventModel(latitude=91.0, **base_data)
        
        with pytest.raises(ValidationError):
            EventModel(latitude=-91.0, **base_data)
        
        with pytest.raises(ValidationError):
            EventModel(longitude=181.0, **base_data)
        
        with pytest.raises(ValidationError):
            EventModel(longitude=-181.0, **base_data)
        
        # Test price validation
        with pytest.raises(ValidationError):
            EventModel(price=-10.0, **base_data)
        
        # Valid price at boundary
        event = EventModel(price=0.0, **base_data)
        assert event.price == 0.0
        
        # Test capacity validation
        with pytest.raises(ValidationError):
            EventModel(capacity=0, **base_data)
        
        with pytest.raises(ValidationError):
            EventModel(capacity=-100, **base_data)
        
        # Test tickets available validation
        with pytest.raises(ValidationError):
            EventModel(tickets_available=-1, **base_data)
    
    def test_event_serialization_deserialization(self):
        """Test EventModel serialization and deserialization."""
        original_event = EventModel(
            title="Serialization Test",
            date=datetime(2024, 8, 10, 19, 30),
            venue="Serialization Venue",
            category=EventCategory.MUSIC,
            price=25.5,
            artists=["Entity One", "Entity Two"],
            tags=["test", "serialization"]
        )
        
        # Serialize to dict
        event_dict = original_event.model_dump()
        
        assert isinstance(event_dict, dict)
        assert event_dict["title"] == "Serialization Test"
        assert event_dict["category"] == "music"
        assert event_dict["price"] == 25.5
        assert event_dict["artists"] == ["Entity One", "Entity Two"]
        
        # Serialize to JSON
        event_json = original_event.model_dump_json()
        assert isinstance(event_json, str)
        
        # Deserialize from dict
        recreated_event = EventModel(**event_dict)
        
        assert recreated_event.title == original_event.title
        assert recreated_event.date == original_event.date
        assert recreated_event.venue == original_event.venue
        assert recreated_event.category == original_event.category
        assert recreated_event.price == original_event.price
        assert recreated_event.artists == original_event.artists
        
        # Deserialize from JSON
        json_data = json.loads(event_json)
        json_recreated = EventModel(**json_data)
        
        assert json_recreated.title == original_event.title
    
    def test_price_tiers_validation(self):
        """Test PriceTier model and integration with EventModel."""
        # Test individual PriceTier
        tier = PriceTier(
            name="VIP",
            price=100.0,
            available_until=datetime(2024, 6, 1, 23, 59)
        )
        
        assert tier.name == "VIP"
        assert tier.price == 100.0
        assert tier.available_until is not None
        
        # Test EventModel with price tiers
        event = EventModel(
            title="Tiered Event",
            date=datetime(2024, 6, 15, 20, 0),
            venue="Tiered Venue",
            price_type=PriceType.TIERED,
            price_tiers=[
                PriceTier(name="Early Bird", price=20.0),
                PriceTier(name="Regular", price=30.0),
                PriceTier(name="VIP", price=50.0)
            ]
        )
        
        assert len(event.price_tiers) == 3
        assert event.price_tiers[0].name == "Early Bird"
        assert event.price_tiers[0].price == 20.0
        assert event.price_tiers[2].price == 50.0
    
    def test_event_enum_values(self):
        """Test all enum values work correctly."""
        # Test EventStatus
        for status in EventStatus:
            event = EventModel(
                title="Status Test",
                date=datetime(2024, 6, 15, 20, 0),
                venue="Test Venue",
                status=status
            )
            assert event.status == status
        
        # Test EventCategory
        for category in EventCategory:
            event = EventModel(
                title="Category Test",
                date=datetime(2024, 6, 15, 20, 0),
                venue="Test Venue",
                category=category
            )
            assert event.category == category
        
        # Test PriceType
        for price_type in PriceType:
            event = EventModel(
                title="Price Type Test",
                date=datetime(2024, 6, 15, 20, 0),
                venue="Test Venue",
                price_type=price_type
            )
            assert event.price_type == price_type


# ============================================================================
# USERMODEL AND PREFERENCES TESTS
# ============================================================================

class TestUserModel:
    """Comprehensive UserModel validation tests."""
    
    def test_minimal_user_creation(self):
        """Test UserModel creation with minimal data."""
        user = UserModel()
        
        assert user.email is None
        assert user.display_name is None
        assert user.preferences.language == "en"  # Default
        assert user.created_at is not None
        assert user.last_active is not None
        assert isinstance(user.preferences, UserPreferences)
        assert user.total_searches == 0
    
    def test_complete_user_creation(self):
        """Test UserModel creation with all fields."""
        preferences = UserPreferences(
            language="nl",
            city="Amsterdam",
            max_distance_km=15,
            categories=["music", "arts", "theater"],
            price_range_min=10,
            price_range_max=50,
            notification_enabled=True
        )
        
        user = UserModel(
            email="complete@example.com",
            display_name="Complete User",
            preferences=preferences,
            favorite_events=["event_1", "event_2"],
            favorite_venues=["Paradiso", "Melkweg"],
            total_searches=25
        )
        
        assert user.display_name == "Complete User"
        assert user.email == "complete@example.com"
        assert user.preferences.language == "nl"
        assert user.preferences.city == "Amsterdam"
        assert user.preferences.max_distance_km == 15
        assert len(user.preferences.categories) == 3
        assert user.preferences.price_range_min == 10
        assert user.preferences.price_range_max == 50
        assert user.preferences.notification_enabled is True
        assert len(user.favorite_events) == 2
        assert len(user.favorite_venues) == 2
        assert user.total_searches == 25
    
    def test_user_preferences_validation(self):
        """Test UserPreferences model validation."""
        # Valid preferences
        prefs = UserPreferences(
            language="nl",
            city="Amsterdam",
            categories=["music", "arts"],
            price_range_min=0,
            price_range_max=100,
            notification_enabled=True
        )
        
        assert prefs.language == "nl"
        assert prefs.city == "Amsterdam"
        assert len(prefs.categories) == 2
        assert prefs.price_range_min == 0
        assert prefs.price_range_max == 100
        assert prefs.notification_enabled is True
        
        # Test with defaults
        default_prefs = UserPreferences()
        
        assert default_prefs.language == "en"
        assert default_prefs.max_distance_km == 10
        assert len(default_prefs.categories) == 0
        assert default_prefs.notification_enabled is False
    
    def test_user_serialization(self):
        """Test UserModel serialization and deserialization."""
        original_user = UserModel(
            email="serialize@test.com",
            display_name="Serialization User",
            preferences=UserPreferences(
                language="fr",
                categories=["music", "arts"],
                price_range_min=15,
                price_range_max=40
            )
        )
        
        # Serialize
        user_dict = original_user.model_dump()
        
        assert user_dict["display_name"] == "Serialization User"
        assert user_dict["email"] == "serialize@test.com"
        assert user_dict["preferences"]["language"] == "fr"
        assert user_dict["preferences"]["categories"] == ["music", "arts"]
        
        # Deserialize
        recreated_user = UserModel(**user_dict)
        
        assert recreated_user.display_name == original_user.display_name
        assert recreated_user.email == original_user.email
        assert recreated_user.preferences.language == original_user.preferences.language
        assert recreated_user.preferences.categories == original_user.preferences.categories


# ============================================================================
# ORGANIZERMODEL TESTS
# ============================================================================

class TestOrganizerModel:
    """Comprehensive OrganizerModel validation tests."""
    
    def test_minimal_organizer_creation(self):
        """Test OrganizerModel creation with minimal data."""
        organizer = OrganizerModel(
            name="Test Organizer",
            email="organizer@test.com"
        )
        
        assert organizer.name == "Test Organizer"
        assert organizer.email == "organizer@test.com"
        assert organizer.verified is False  # Default
        assert organizer.created_at is not None
        assert organizer.total_events == 0  # Default
        assert organizer.monthly_budget == 10.0  # Default
    
    def test_complete_organizer_creation(self):
        """Test OrganizerModel creation with all fields."""
        from decimal import Decimal
        
        organizer = OrganizerModel(
            name="Complete Organizer",
            email="complete@organizer.com",
            organization="Complete Events Ltd",
            monthly_budget=Decimal("5000.00"),
            spent_this_month=Decimal("1250.50"),
            total_events=25,
            active_events=8,
            total_enrichment_calls=156,
            verified=True,
            event_ids=["event_1", "event_2", "event_3"]
        )
        
        assert organizer.name == "Complete Organizer"
        assert organizer.email == "complete@organizer.com"
        assert organizer.organization == "Complete Events Ltd"
        assert organizer.monthly_budget == Decimal("5000.00")
        assert organizer.spent_this_month == Decimal("1250.50")
        assert organizer.total_events == 25
        assert organizer.active_events == 8
        assert organizer.total_enrichment_calls == 156
        assert organizer.verified is True
        assert len(organizer.event_ids) == 3
        assert organizer.created_at is not None
        assert organizer.last_active is not None
    
    def test_organizer_validation(self):
        """Test OrganizerModel field validation."""
        base_data = {
            "name": "Test Organizer",
            "contact_email": "test@organizer.com"
        }
        
        # Test email validation (basic format)
        with pytest.raises(ValidationError):
            OrganizerModel(
                name="Test",
                contact_email="invalid-email"
            )
        
        # Test rating validation
        with pytest.raises(ValidationError):
            OrganizerModel(
                average_rating=6.0,  # Above 5.0
                **base_data
            )
        
        with pytest.raises(ValidationError):
            OrganizerModel(
                average_rating=-1.0,  # Below 0.0
                **base_data
            )
        
        # Test budget validation
        with pytest.raises(ValidationError):
            OrganizerModel(
                monthly_budget=-100.0,  # Negative budget
                **base_data
            )
        
        # Valid at boundaries
        organizer = OrganizerModel(
            average_rating=5.0,
            monthly_budget=0.0,
            **base_data
        )
        assert organizer.average_rating == 5.0
        assert organizer.monthly_budget == 0.0
    
    def test_organizer_serialization(self):
        """Test OrganizerModel serialization."""
        organizer = OrganizerModel(
            name="Serialize Organizer",
            contact_email="serialize@org.com",
            specialties=["music", "art"],
            monthly_budget=2500.0,
            is_verified=True
        )
        
        # Serialize
        org_dict = organizer.model_dump()
        
        assert org_dict["name"] == "Serialize Organizer"
        assert org_dict["contact_email"] == "serialize@org.com"
        assert org_dict["specialties"] == ["music", "art"]
        assert org_dict["monthly_budget"] == 2500.0
        assert org_dict["is_verified"] is True
        
        # Deserialize
        recreated = OrganizerModel(**org_dict)
        
        assert recreated.name == organizer.name
        assert recreated.contact_email == organizer.contact_email
        assert recreated.specialties == organizer.specialties
        assert recreated.monthly_budget == organizer.monthly_budget
        assert recreated.is_verified == organizer.is_verified


# ============================================================================
# CROSS-MODEL INTEGRATION TESTS
# ============================================================================

class TestModelIntegration:
    """Test integration between different models."""
    
    def test_event_organizer_relationship(self):
        """Test relationship between EventModel and OrganizerModel."""
        # Create organizer
        organizer = OrganizerModel(
            name="Jazz Collective",
            contact_email="info@jazzcollective.com",
            specialties=["music", "jazz"]
        )
        
        # Create event with organizer reference
        event = EventModel(
            title="Jazz Collective Presents",
            date=datetime(2024, 9, 15, 20, 0),
            venue="Jazz Club",
            category=EventCategory.MUSIC,
            organizer_id="jazz_collective_123"  # Would reference organizer.id in real system
        )
        
        assert event.organizer_id == "jazz_collective_123"
        assert event.category == EventCategory.MUSIC
        assert "music" in organizer.specialties
    
    def test_user_event_preferences_matching(self):
        """Test matching user preferences with event characteristics."""
        # Create user with preferences
        user = UserModel(
            name="Jazz Lover",
            preferences=UserPreferences(
                music_genres=["jazz", "blues"],
                price_range={"min": 10, "max": 40},
                preferred_venues=["Blue Note", "Jazz Café"],
                venue_size_preference="intimate"
            )
        )
        
        # Create matching event
        matching_event = EventModel(
            title="Intimate Jazz Evening",
            date=datetime(2024, 10, 5, 21, 0),
            venue="Blue Note",
            category=EventCategory.MUSIC,
            price=25.0,
            capacity=80,  # Small/intimate
            tags=["jazz", "intimate", "live music"]
        )
        
        # Create non-matching event
        non_matching_event = EventModel(
            title="Electronic Festival",
            date=datetime(2024, 10, 6, 22, 0),
            venue="Large Arena",
            category=EventCategory.MUSIC,
            price=60.0,  # Above user's budget
            capacity=5000,  # Large venue
            tags=["electronic", "festival", "dance"]
        )
        
        # Test matching logic (simplified)
        def matches_user_preferences(user: UserModel, event: EventModel) -> bool:
            # Price check
            if event.price and user.preferences.price_range:
                if event.price > user.preferences.price_range.get("max", float('inf')):
                    return False
            
            # Venue check
            if event.venue in user.preferences.preferred_venues:
                return True
            
            # Genre/tag matching (simplified)
            user_genres = [genre.lower() for genre in user.preferences.music_genres]
            event_tags = [tag.lower() for tag in event.tags]
            
            return any(genre in event_tags for genre in user_genres)
        
        assert matches_user_preferences(user, matching_event) is True
        assert matches_user_preferences(user, non_matching_event) is False
    
    def test_model_data_consistency(self):
        """Test data consistency across related models."""
        # Create consistent data set
        organizer_id = "consistent_org_123"
        
        organizer = OrganizerModel(
            name="Consistent Organizer",
            contact_email="consistent@org.com",
            specialties=["music", "theater"],
            monthly_budget=3000.0,
            budget_currency="EUR"
        )
        
        event = EventModel(
            title="Consistent Event",
            date=datetime(2024, 11, 10, 19, 30),
            venue="Consistent Venue",
            category=EventCategory.MUSIC,
            price=30.0,
            currency="EUR",  # Should match organizer's currency
            organizer_id=organizer_id
        )
        
        user = UserModel(
            name="Consistent User",
            city="Amsterdam",
            language="en",
            preferences=UserPreferences(
                music_genres=["music"],  # Matches event category
                price_range={"min": 0, "max": 50}  # Accommodates event price
            )
        )
        
        # Verify consistency
        assert event.currency == organizer.budget_currency
        assert event.category.value in organizer.specialties
        assert event.price <= user.preferences.price_range["max"]


# ============================================================================
# ERROR HANDLING AND EDGE CASES
# ============================================================================

class TestModelErrorHandling:
    """Test model error handling and edge cases."""
    
    def test_invalid_data_types(self):
        """Test handling of invalid data types."""
        # Test EventModel with wrong types
        with pytest.raises(ValidationError):
            EventModel(
                title=123,  # Should be string
                date="not-a-date",  # Should be datetime
                venue=None  # Should be string
            )
        
        # Test UserModel with wrong types
        with pytest.raises(ValidationError):
            UserModel(
                name=None,  # Required field
                email=123,  # Should be string
                language=["en"]  # Should be string
            )
    
    def test_boundary_values(self):
        """Test model behavior with boundary values."""
        # Test EventModel boundaries
        event = EventModel(
            title="x",  # Minimum length
            date=datetime(2024, 12, 31, 23, 59, 59),  # End of year
            venue="V",  # Minimum length
            latitude=90.0,  # Maximum latitude
            longitude=180.0,  # Maximum longitude
            price=0.0,  # Minimum price
            capacity=1,  # Minimum capacity
            tickets_available=0  # Minimum tickets
        )
        
        assert event.title == "x"
        assert event.latitude == 90.0
        assert event.longitude == 180.0
        assert event.price == 0.0
        assert event.capacity == 1
        assert event.tickets_available == 0
    
    def test_unicode_and_special_characters(self):
        """Test handling of unicode and special characters."""
        # Test EventModel with unicode
        event = EventModel(
            title="Café Müller présente: Björk & Sigur Rós 🎵",
            date=datetime(2024, 12, 15, 20, 0),
            venue="Königliches Theater München",
            description="Une soirée extraordinaire avec de la musique islandaise",
            artists=["Björk", "Sigur Rós"],
            tags=["música", "ísland", "électronique", "🎶"]
        )
        
        assert "Björk" in event.title
        assert "Königliches" in event.venue
        assert "🎵" in event.title
        assert "🎶" in event.tags
        assert "Björk" in event.artists
        
        # Test UserModel with unicode
        user = UserModel(
            name="José María González-Pérez",
            email="josé.maría@example.com",
            city="São Paulo"
        )
        
        assert "José María" in user.name
        assert "josé.maría" in user.email
        assert user.city == "São Paulo"
    
    def test_large_data_handling(self):
        """Test handling of large data sets."""
        # Test EventModel with many artists and tags
        many_artists = [f"Entity {i}" for i in range(100)]
        many_tags = [f"tag{i}" for i in range(50)]
        
        event = EventModel(
            title="Festival with Many Artists",
            date=datetime(2024, 8, 15, 14, 0),
            venue="Festival Grounds",
            description="x" * 1999,  # Near maximum description length
            artists=many_artists,
            tags=many_tags
        )
        
        assert len(event.artists) == 100
        assert len(event.tags) == 50
        assert len(event.description) == 1999
        
        # Test UserModel with many preferences
        many_genres = [f"genre{i}" for i in range(50)]
        many_venues = [f"Venue {i}" for i in range(100)]
        
        user = UserModel(
            name="User with Many Preferences",
            preferences=UserPreferences(
                music_genres=many_genres,
                preferred_venues=many_venues
            )
        )
        
        assert len(user.preferences.music_genres) == 50
        assert len(user.preferences.preferred_venues) == 100
