"""
Unit tests for the Budget Manager system.

Tests cover budget level determination, entity budget allocation,
cost tracking, and budget constraint enforcement.
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

from de_onderbuik.search.core.budget_manager import (
    EnrichmentBudgetManager, BudgetLevel, EntityBudgetTracker,
    BudgetConstraintViolationError, BudgetConfig
)


class TestEnrichmentBudgetManager:
    """Test cases for EnrichmentBudgetManager."""
    
    @pytest.fixture
    def budget_manager(self):
        """Create a fresh budget manager instance."""
        return EnrichmentBudgetManager()
    
    @pytest.fixture
    def sample_event_data(self):
        """Sample event data for testing."""
        return {
            'extractedData': [{
                'event_name': 'Test Concert',
                'venue': 'Test Arena',
                'artists': ['Artist 1', 'Artist 2'],
                'date_time': (datetime.now() + timedelta(days=3)).isoformat(),
                'description': 'A great concert'
            }],
            'confidence_score': 0.8
        }
    
    def test_budget_level_determination_imminent_event(self, budget_manager, sample_event_data):
        """Test that imminent events get premium budget."""
        # Make event imminent (within 1 week)
        imminent_date = datetime.now() + timedelta(days=2)
        sample_event_data['extractedData'][0]['date_time'] = imminent_date.isoformat()
        
        budget_level = budget_manager.determine_budget_level(sample_event_data)
        assert budget_level == BudgetLevel.PREMIUM
    
    def test_budget_level_determination_far_future_event(self, budget_manager, sample_event_data):
        """Test that far future events get basic budget."""
        # Make event far in future (>3 months)
        future_date = datetime.now() + timedelta(days=100)
        sample_event_data['extractedData'][0]['date_time'] = future_date.isoformat()
        
        budget_level = budget_manager.determine_budget_level(sample_event_data)
        assert budget_level == BudgetLevel.BASIC
    
    def test_budget_level_determination_high_profile_indicators(self, budget_manager, sample_event_data):
        """Test that high-profile indicators increase budget level."""
        sample_event_data['extractedData'][0]['venue'] = 'Madison Square Garden Arena'
        sample_event_data['extractedData'][0]['event_name'] = 'Festival Tour Special'
        
        budget_level = budget_manager.determine_budget_level(sample_event_data)
        assert budget_level in [BudgetLevel.STANDARD, BudgetLevel.PREMIUM]
    
    def test_budget_level_determination_many_artists(self, budget_manager, sample_event_data):
        """Test that events with many artists get lower budget per artist."""
        sample_event_data['extractedData'][0]['artists'] = [f'Artist {i}' for i in range(12)]
        
        budget_level = budget_manager.determine_budget_level(sample_event_data)
        assert budget_level == BudgetLevel.BASIC  # Should reduce budget due to many artists
    
    def test_budget_level_determination_low_confidence(self, budget_manager, sample_event_data):
        """Test that low confidence events get basic budget."""
        sample_event_data['confidence_score'] = 0.5
        
        budget_level = budget_manager.determine_budget_level(sample_event_data)
        assert budget_level == BudgetLevel.BASIC
    
    def test_entity_budget_allocation_basic_level(self, budget_manager):
        """Test entity budget allocation for basic level."""
        entities = [
            {'entity_name': 'Artist 1', 'entity_type': 'artist', 'lineup_position': 0},
            {'entity_name': 'Artist 2', 'entity_type': 'artist', 'lineup_position': 1},
            {'entity_name': 'Venue 1', 'entity_type': 'venue'}
        ]
        
        budgets = budget_manager.allocate_entity_budgets(entities, BudgetLevel.BASIC)
        
        # Basic level has max 5 searches total, max 1 per entity
        assert sum(budgets.values()) <= 5
        assert all(budget <= 1 for budget in budgets.values())
        assert len(budgets) == 3
        
        # Headliner should get more budget
        assert budgets['Artist 1'] >= budgets['Artist 2']
    
    def test_entity_budget_allocation_premium_level(self, budget_manager):
        """Test entity budget allocation for premium level."""
        entities = [
            {'entity_name': 'Headliner', 'entity_type': 'artist', 'lineup_position': 0},
            {'entity_name': 'Support 1', 'entity_type': 'artist', 'lineup_position': 1},
            {'entity_name': 'Support 2', 'entity_type': 'artist', 'lineup_position': 2}
        ]
        
        budgets = budget_manager.allocate_entity_budgets(entities, BudgetLevel.PREMIUM)
        
        # Premium level has max 30 searches total, max 6 per entity
        assert sum(budgets.values()) <= 30
        assert all(budget <= 6 for budget in budgets.values())
        
        # Headliner should get the most budget (40% of total)
        total_budget = sum(budgets.values())
        headliner_percentage = budgets['Headliner'] / total_budget
        assert headliner_percentage >= 0.3  # Should get at least 30% due to being headliner
    
    def test_entity_budget_allocation_empty_entities(self, budget_manager):
        """Test budget allocation with empty entity list."""
        budgets = budget_manager.allocate_entity_budgets([], BudgetLevel.STANDARD)
        assert budgets == {}
    
    def test_budget_stats_tracking(self, budget_manager):
        """Test budget statistics tracking."""
        initial_stats = budget_manager.get_budget_stats()
        assert initial_stats['events_processed'] == 0
        assert initial_stats['total_searches_allocated'] == 0
        
        # Allocate some budget
        entities = [{'entity_name': 'Test', 'entity_type': 'artist'}]
        budgets = budget_manager.allocate_entity_budgets(entities, BudgetLevel.STANDARD)
        
        # Track usage
        budget_manager.track_budget_usage('Test', 2)
        
        updated_stats = budget_manager.get_budget_stats()
        assert updated_stats['total_searches_allocated'] > 0
        assert updated_stats['total_searches_used'] == 2
        assert updated_stats['cost_savings_estimated'] > 0
    
    def test_budget_stats_efficiency_calculation(self, budget_manager):
        """Test efficiency rate calculation in budget stats."""
        entities = [{'entity_name': 'Test', 'entity_type': 'artist'}]
        budget_manager.allocate_entity_budgets(entities, BudgetLevel.STANDARD)
        budget_manager.track_budget_usage('Test', 3)
        
        stats = budget_manager.get_budget_stats()
        assert 0 <= stats['efficiency_rate'] <= 1
    
    def test_reset_stats(self, budget_manager):
        """Test resetting budget statistics."""
        # Generate some stats
        entities = [{'entity_name': 'Test', 'entity_type': 'artist'}]
        budget_manager.allocate_entity_budgets(entities, BudgetLevel.STANDARD)
        budget_manager.track_budget_usage('Test', 1)
        
        # Reset
        budget_manager.reset_stats()
        
        stats = budget_manager.get_budget_stats()
        assert stats['events_processed'] == 0
        assert stats['total_searches_allocated'] == 0
        assert stats['total_searches_used'] == 0


class TestEntityBudgetTracker:
    """Test cases for EntityBudgetTracker."""
    
    @pytest.fixture
    def budget_tracker(self):
        """Create a budget tracker with sample budgets."""
        budgets = {
            'Artist 1': 5,
            'Artist 2': 3,
            'Venue 1': 2
        }
        return EntityBudgetTracker(budgets)
    
    def test_initialization(self, budget_tracker):
        """Test budget tracker initialization."""
        assert budget_tracker.allocated_budgets['Artist 1'] == 5
        assert budget_tracker.used_budgets['Artist 1'] == 0
        assert budget_tracker.get_remaining_budget('Artist 1') == 5
    
    def test_can_spend_check(self, budget_tracker):
        """Test budget availability check."""
        assert budget_tracker.can_spend('Artist 1', 3)  # Has 5, wants 3
        assert not budget_tracker.can_spend('Artist 1', 6)  # Has 5, wants 6
        assert not budget_tracker.can_spend('Unknown', 1)  # Not in budget
    
    def test_spend_budget_success(self, budget_tracker):
        """Test successful budget spending."""
        assert budget_tracker.spend_budget('Artist 1', 3)
        assert budget_tracker.used_budgets['Artist 1'] == 3
        assert budget_tracker.get_remaining_budget('Artist 1') == 2
    
    def test_spend_budget_constraint_violation(self, budget_tracker):
        """Test budget constraint violation."""
        with pytest.raises(BudgetConstraintViolationError):
            budget_tracker.spend_budget('Artist 1', 6)  # Exceeds budget of 5
    
    def test_spend_budget_unknown_entity(self, budget_tracker):
        """Test spending budget for unknown entity."""
        with pytest.raises(BudgetConstraintViolationError):
            budget_tracker.spend_budget('Unknown Artist', 1)
    
    def test_multiple_spending_operations(self, budget_tracker):
        """Test multiple budget spending operations."""
        budget_tracker.spend_budget('Artist 1', 2)
        budget_tracker.spend_budget('Artist 1', 2)
        
        assert budget_tracker.used_budgets['Artist 1'] == 4
        assert budget_tracker.get_remaining_budget('Artist 1') == 1
        
        # Should not be able to spend more than remaining
        with pytest.raises(BudgetConstraintViolationError):
            budget_tracker.spend_budget('Artist 1', 2)
    
    def test_usage_summary(self, budget_tracker):
        """Test usage summary generation."""
        budget_tracker.spend_budget('Artist 1', 3)
        budget_tracker.spend_budget('Artist 2', 1)
        
        summary = budget_tracker.get_usage_summary()
        
        assert summary['total_allocated'] == 10  # 5 + 3 + 2
        assert summary['total_used'] == 4  # 3 + 1
        assert summary['remaining'] == 6  # 10 - 4
        assert summary['efficiency'] == 0.4  # 4/10
        assert 'execution_time' in summary
        assert summary['entity_usage']['Artist 1'] == 3
        assert summary['entity_remaining']['Artist 1'] == 2


class TestBudgetConfig:
    """Test cases for BudgetConfig dataclass."""
    
    def test_budget_config_creation(self):
        """Test BudgetConfig creation and attributes."""
        config = BudgetConfig(
            max_searches=10,
            max_per_entity=3,
            priority_weight=0.8,
            cache_preference=0.7
        )
        
        assert config.max_searches == 10
        assert config.max_per_entity == 3
        assert config.priority_weight == 0.8
        assert config.cache_preference == 0.7


class TestBudgetLevels:
    """Test cases for BudgetLevel enum and configurations."""
    
    def test_budget_level_enum_values(self):
        """Test BudgetLevel enum values."""
        assert BudgetLevel.BASIC.value == "basic"
        assert BudgetLevel.STANDARD.value == "standard"
        assert BudgetLevel.PREMIUM.value == "premium"
    
    def test_budget_level_configurations(self):
        """Test that all budget levels have valid configurations."""
        manager = EnrichmentBudgetManager()
        
        for level in BudgetLevel:
            assert level in manager.BUDGET_LEVELS
            config = manager.BUDGET_LEVELS[level]
            
            assert isinstance(config, BudgetConfig)
            assert config.max_searches > 0
            assert config.max_per_entity > 0
            assert 0 <= config.priority_weight <= 1
            assert 0 <= config.cache_preference <= 1
    
    def test_budget_level_hierarchy(self):
        """Test that budget levels form a proper hierarchy."""
        manager = EnrichmentBudgetManager()
        
        basic_config = manager.BUDGET_LEVELS[BudgetLevel.BASIC]
        standard_config = manager.BUDGET_LEVELS[BudgetLevel.STANDARD]
        premium_config = manager.BUDGET_LEVELS[BudgetLevel.PREMIUM]
        
        # Premium should have highest limits
        assert premium_config.max_searches >= standard_config.max_searches >= basic_config.max_searches
        assert premium_config.max_per_entity >= standard_config.max_per_entity >= basic_config.max_per_entity


@pytest.mark.integration
class TestBudgetManagerIntegration:
    """Integration tests for budget manager components."""
    
    def test_full_budget_workflow(self):
        """Test complete budget management workflow."""
        manager = EnrichmentBudgetManager()
        
        # Sample event data
        event_data = {
            'extractedData': [{
                'event_name': 'Integration Test Concert',
                'venue': 'Test Venue',
                'artists': ['Headliner', 'Support Act'],
                'date_time': (datetime.now() + timedelta(days=7)).isoformat()
            }],
            'confidence_score': 0.9
        }
        
        # Determine budget level
        budget_level = manager.determine_budget_level(event_data)
        assert budget_level in [BudgetLevel.BASIC, BudgetLevel.STANDARD, BudgetLevel.PREMIUM]
        
        # Create entities
        entities = [
            {'entity_name': 'Headliner', 'entity_type': 'artist', 'lineup_position': 0},
            {'entity_name': 'Support Act', 'entity_type': 'artist', 'lineup_position': 1},
            {'entity_name': 'Test Venue', 'entity_type': 'venue'}
        ]
        
        # Allocate budgets
        entity_budgets = manager.allocate_entity_budgets(entities, budget_level)
        assert len(entity_budgets) == 3
        assert all(budget > 0 for budget in entity_budgets.values())
        
        # Create tracker and spend budget
        tracker = EntityBudgetTracker(entity_budgets)
        
        # Simulate API usage
        tracker.spend_budget('Headliner', 2)
        tracker.spend_budget('Support Act', 1)
        
        # Verify tracking
        summary = tracker.get_usage_summary()
        assert summary['total_used'] == 3
        assert summary['efficiency'] > 0
        
        # Update manager stats
        manager.track_budget_usage('Headliner', 2)
        manager.track_budget_usage('Support Act', 1)
        
        # Verify manager stats
        stats = manager.get_budget_stats()
        assert stats['total_searches_used'] == 3
        assert stats['cost_savings_estimated'] > 0
    
    def test_budget_constraint_enforcement(self):
        """Test that budget constraints are properly enforced."""
        manager = EnrichmentBudgetManager()
        
        entities = [{'entity_name': 'Test Artist', 'entity_type': 'artist'}]
        budgets = manager.allocate_entity_budgets(entities, BudgetLevel.BASIC)
        
        tracker = EntityBudgetTracker(budgets)
        max_budget = budgets['Test Artist']
        
        # Should be able to spend up to max budget
        for i in range(max_budget):
            assert tracker.can_spend('Test Artist', 1)
            tracker.spend_budget('Test Artist', 1)
        
        # Should not be able to exceed budget
        assert not tracker.can_spend('Test Artist', 1)
        
        with pytest.raises(BudgetConstraintViolationError):
            tracker.spend_budget('Test Artist', 1)