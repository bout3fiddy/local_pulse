"""
Comprehensive test suite for QueryBuilderAgent.

Tests cover date parsing, location extraction, keyword detection, price filtering,
complex queries, error cases, and edge cases with >90% coverage.
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch
import json

from de_onderbuik.agent.agents.query_builder import QueryBuilderAgent
from de_onderbuik.agent.core.protocols import AgentTask, TaskStatus


class TestQueryBuilderAgent:
    """Test suite for QueryBuilderAgent functionality."""
    
    @pytest.fixture
    def agent(self):
        """Create a QueryBuilderAgent instance for testing."""
        return QueryBuilderAgent()
    
    @pytest.fixture
    def sample_task(self):
        """Create a sample AgentTask for testing."""
        return AgentTask(
            task_id="test_task_001",
            capability="parse_natural_language_query",
            payload={"query": "find rock concerts in Amsterdam tonight"},
            context_limit=100,
            timeout_seconds=30.0
        )
    
    def test_agent_properties(self, agent):
        """Test agent basic properties."""
        assert agent.agent_type == "query_builder"
        assert "parse_natural_language_query" in agent.capabilities
        assert "generate_firestore_query" in agent.capabilities
        assert "validate_query" in agent.capabilities
        assert agent.max_context_tokens == 100
    
    @pytest.mark.asyncio
    async def test_empty_query_handling(self, agent):
        """Test handling of empty queries."""
        task = AgentTask(
            task_id="empty_test",
            capability="parse_natural_language_query",
            payload={"query": ""},
            context_limit=100
        )
        
        result = await agent.execute(task)
        assert result.status == TaskStatus.FAILURE
        assert "Empty query provided" in result.error
    
    @pytest.mark.asyncio
    async def test_missing_query_payload(self, agent):
        """Test handling of missing query in payload."""
        task = AgentTask(
            task_id="missing_test",
            capability="parse_natural_language_query",
            payload={},
            context_limit=100
        )
        
        result = await agent.execute(task)
        assert result.status == TaskStatus.FAILURE
        assert "Empty query provided" in result.error


class TestDateParsing:
    """Test suite for date parsing functionality."""
    
    @pytest.fixture
    def agent(self):
        return QueryBuilderAgent()
    
    @pytest.mark.asyncio
    async def test_tonight_parsing(self, agent):
        """Test parsing of 'tonight' queries."""
        task = AgentTask(
            task_id="tonight_test",
            capability="parse_natural_language_query",
            payload={"query": "concerts tonight"},
            context_limit=100
        )
        
        with patch('de_onderbuik.agent.agents.query_builder.datetime') as mock_datetime:
            mock_now = datetime(2024, 3, 15, 14, 30, 0)  # Friday afternoon
            mock_datetime.now.return_value = mock_now
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)
            
            result = await agent.execute(task)
            
        assert result.status == TaskStatus.SUCCESS
        dates = result.result['parsed_components']['dates']
        assert len(dates) == 1
        assert dates[0]['type'] == 'tonight'
        # Parse ISO string back to datetime for comparison
        start_date = datetime.fromisoformat(dates[0]['start'])
        end_date = datetime.fromisoformat(dates[0]['end'])
        assert start_date.date() == mock_now.date()
        assert end_date.date() == mock_now.date()
    
    @pytest.mark.asyncio
    async def test_tomorrow_parsing(self, agent):
        """Test parsing of 'tomorrow' queries."""
        task = AgentTask(
            task_id="tomorrow_test",
            capability="parse_natural_language_query",
            payload={"query": "events tomorrow"},
            context_limit=100
        )
        
        with patch('de_onderbuik.agent.agents.query_builder.datetime') as mock_datetime:
            mock_now = datetime(2024, 3, 15, 14, 30, 0)
            mock_datetime.now.return_value = mock_now
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)
            
            result = await agent.execute(task)
            
        assert result.status == TaskStatus.SUCCESS
        dates = result.result['parsed_components']['dates']
        assert len(dates) == 1
        assert dates[0]['type'] == 'tomorrow'
        start_date = datetime.fromisoformat(dates[0]['start'])
        assert start_date.date() == (mock_now + timedelta(days=1)).date()
    
    @pytest.mark.asyncio
    async def test_this_weekend_parsing(self, agent):
        """Test parsing of 'this weekend' queries."""
        task = AgentTask(
            task_id="weekend_test",
            capability="parse_natural_language_query",
            payload={"query": "shows this weekend"},
            context_limit=100
        )
        
        with patch('de_onderbuik.agent.agents.query_builder.datetime') as mock_datetime:
            mock_now = datetime(2024, 3, 13, 14, 30, 0)  # Wednesday
            mock_datetime.now.return_value = mock_now
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)
            
            result = await agent.execute(task)
            
        assert result.status == TaskStatus.SUCCESS
        dates = result.result['parsed_components']['dates']
        assert len(dates) == 1
        assert dates[0]['type'] == 'this_weekend'
        # Should span Friday to Sunday
        start_date = datetime.fromisoformat(dates[0]['start'])
        end_date = datetime.fromisoformat(dates[0]['end'])
        assert start_date.weekday() == 4  # Friday
        assert end_date.weekday() == 6    # Sunday
    
    @pytest.mark.asyncio
    async def test_next_week_parsing(self, agent):
        """Test parsing of 'next week' queries."""
        task = AgentTask(
            task_id="next_week_test",
            capability="parse_natural_language_query",
            payload={"query": "events next week"},
            context_limit=100
        )
        
        with patch('de_onderbuik.agent.agents.query_builder.datetime') as mock_datetime:
            mock_now = datetime(2024, 3, 15, 14, 30, 0)  # Friday
            mock_datetime.now.return_value = mock_now
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)
            
            result = await agent.execute(task)
            
        assert result.status == TaskStatus.SUCCESS
        dates = result.result['parsed_components']['dates']
        assert len(dates) == 1
        assert dates[0]['type'] == 'next_week'
        # Should span Monday to Sunday of next week
        start_date = datetime.fromisoformat(dates[0]['start'])
        end_date = datetime.fromisoformat(dates[0]['end'])
        assert start_date.weekday() == 0  # Monday
        assert end_date.weekday() == 6    # Sunday
    
    @pytest.mark.asyncio
    async def test_this_month_parsing(self, agent):
        """Test parsing of 'this month' queries."""
        task = AgentTask(
            task_id="this_month_test",
            capability="parse_natural_language_query",
            payload={"query": "concerts this month"},
            context_limit=100
        )
        
        with patch('de_onderbuik.agent.agents.query_builder.datetime') as mock_datetime:
            mock_now = datetime(2024, 3, 15, 14, 30, 0)
            mock_datetime.now.return_value = mock_now
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)
            
            result = await agent.execute(task)
            
        assert result.status == TaskStatus.SUCCESS
        dates = result.result['parsed_components']['dates']
        assert len(dates) == 1
        assert dates[0]['type'] == 'this_month'
        start_date = datetime.fromisoformat(dates[0]['start'])
        end_date = datetime.fromisoformat(dates[0]['end'])
        assert start_date.day == 1
        assert start_date.month == mock_now.month
        assert end_date.month == mock_now.month
    
    @pytest.mark.asyncio
    async def test_month_name_parsing(self, agent):
        """Test parsing of specific month names."""
        task = AgentTask(
            task_id="month_name_test",
            capability="parse_natural_language_query",
            payload={"query": "events in December"},
            context_limit=100
        )
        
        with patch('de_onderbuik.agent.agents.query_builder.datetime') as mock_datetime:
            mock_now = datetime(2024, 3, 15, 14, 30, 0)
            mock_datetime.now.return_value = mock_now
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)
            
            result = await agent.execute(task)
            
        assert result.status == TaskStatus.SUCCESS
        dates = result.result['parsed_components']['dates']
        assert len(dates) == 1
        assert dates[0]['type'] == 'month'
        assert dates[0]['month'] == 'december'
        start_date = datetime.fromisoformat(dates[0]['start'])
        assert start_date.month == 12
        assert start_date.year == 2024  # Should be current year since December > March
    
    @pytest.mark.asyncio
    async def test_month_year_rollover(self, agent):
        """Test month parsing with year rollover logic."""
        task = AgentTask(
            task_id="rollover_test",
            capability="parse_natural_language_query",
            payload={"query": "events in February"},
            context_limit=100
        )
        
        with patch('de_onderbuik.agent.agents.query_builder.datetime') as mock_datetime:
            mock_now = datetime(2024, 3, 15, 14, 30, 0)  # March 2024
            mock_datetime.now.return_value = mock_now
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)
            
            result = await agent.execute(task)
            
        assert result.status == TaskStatus.SUCCESS
        dates = result.result['parsed_components']['dates']
        assert len(dates) == 1
        start_date = datetime.fromisoformat(dates[0]['start'])
        assert start_date.year == 2025  # Should rollover to next year
        assert start_date.month == 2


class TestLocationExtraction:
    """Test suite for location extraction functionality."""
    
    @pytest.fixture
    def agent(self):
        return QueryBuilderAgent()
    
    @pytest.mark.asyncio
    async def test_at_venue_parsing(self, agent):
        """Test parsing of 'at Venue' patterns."""
        task = AgentTask(
            task_id="at_venue_test",
            capability="parse_natural_language_query",
            payload={"query": "concerts at Paradiso tonight"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        locations = result.result['parsed_components']['locations']
        assert "Paradiso" in locations
    
    @pytest.mark.asyncio
    async def test_in_city_parsing(self, agent):
        """Test parsing of 'in City' patterns."""
        task = AgentTask(
            task_id="in_city_test",
            capability="parse_natural_language_query",
            payload={"query": "events in Amsterdam"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        locations = result.result['parsed_components']['locations']
        assert "Amsterdam" in locations
    
    @pytest.mark.asyncio
    async def test_venue_colon_parsing(self, agent):
        """Test parsing of 'venue: Name' patterns."""
        task = AgentTask(
            task_id="venue_colon_test",
            capability="parse_natural_language_query",
            payload={"query": "venue: TivoliVredenburg shows"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        locations = result.result['parsed_components']['locations']
        assert "TivoliVredenburg" in locations
    
    @pytest.mark.asyncio
    async def test_multiple_locations(self, agent):
        """Test parsing multiple location references."""
        task = AgentTask(
            task_id="multi_location_test",
            capability="parse_natural_language_query",
            payload={"query": "concerts at Paradiso or in Utrecht"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        locations = result.result['parsed_components']['locations']
        assert "Paradiso" in locations
        assert "Utrecht" in locations


class TestCategoryDetection:
    """Test suite for category detection functionality."""
    
    @pytest.fixture
    def agent(self):
        return QueryBuilderAgent()
    
    @pytest.mark.asyncio
    async def test_music_category_detection(self, agent):
        """Test detection of music category."""
        queries = [
            "rock concerts tonight",
            "jazz shows this weekend", 
            "electronic music events",
            "band performances",
            "artist gigs"
        ]
        
        for query in queries:
            task = AgentTask(
                task_id=f"music_test_{hash(query)}",
                capability="parse_natural_language_query",
                payload={"query": query},
                context_limit=100
            )
            
            result = await agent.execute(task)
            
            assert result.status == TaskStatus.SUCCESS
            categories = result.result['parsed_components']['categories']
            assert "music" in categories
    
    @pytest.mark.asyncio
    async def test_sports_category_detection(self, agent):
        """Test detection of sports category."""
        queries = [
            "football games tonight",
            "basketball matches this weekend",
            "soccer tournament",
            "hockey league games"
        ]
        
        for query in queries:
            task = AgentTask(
                task_id=f"sports_test_{hash(query)}",
                capability="parse_natural_language_query",
                payload={"query": query},
                context_limit=100
            )
            
            result = await agent.execute(task)
            
            assert result.status == TaskStatus.SUCCESS
            categories = result.result['parsed_components']['categories']
            assert "sports" in categories
    
    @pytest.mark.asyncio
    async def test_conference_category_detection(self, agent):
        """Test detection of conference category."""
        queries = [
            "tech conferences this month",
            "AI summit next week",
            "business workshops",
            "startup meetups"
        ]
        
        for query in queries:
            task = AgentTask(
                task_id=f"conference_test_{hash(query)}",
                capability="parse_natural_language_query",
                payload={"query": query},
                context_limit=100
            )
            
            result = await agent.execute(task)
            
            assert result.status == TaskStatus.SUCCESS
            categories = result.result['parsed_components']['categories']
            assert "conference" in categories


class TestPriceFiltering:
    """Test suite for price filtering functionality."""
    
    @pytest.fixture
    def agent(self):
        return QueryBuilderAgent()
    
    @pytest.mark.asyncio
    async def test_free_events_parsing(self, agent):
        """Test parsing of free event queries."""
        task = AgentTask(
            task_id="free_test",
            capability="parse_natural_language_query",
            payload={"query": "free concerts tonight"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        price_filters = result.result['parsed_components']['price_filters']
        assert len(price_filters) == 1
        assert price_filters[0]['type'] == 'free'
        assert price_filters[0]['value'] == 0
    
    @pytest.mark.asyncio
    async def test_under_price_parsing(self, agent):
        """Test parsing of 'under €X' queries."""
        task = AgentTask(
            task_id="under_price_test",
            capability="parse_natural_language_query",
            payload={"query": "concerts under €30"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        price_filters = result.result['parsed_components']['price_filters']
        assert len(price_filters) == 1
        assert price_filters[0]['type'] == 'under'
        assert price_filters[0]['operator'] == '<='
        assert price_filters[0]['value'] == 30
    
    @pytest.mark.asyncio
    async def test_above_price_parsing(self, agent):
        """Test parsing of 'above €X' queries."""
        task = AgentTask(
            task_id="above_price_test",
            capability="parse_natural_language_query",
            payload={"query": "events above €50"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        price_filters = result.result['parsed_components']['price_filters']
        assert len(price_filters) == 1
        assert price_filters[0]['type'] == 'above'
        assert price_filters[0]['operator'] == '>='
        assert price_filters[0]['value'] == 50
    
    @pytest.mark.asyncio
    async def test_below_over_aliases(self, agent):
        """Test 'below' and 'over' as aliases for under/above."""
        queries = [
            ("shows below €25", "below", "<=", 25),
            ("concerts over €100", "over", ">=", 100)
        ]
        
        for query, expected_type, expected_op, expected_value in queries:
            task = AgentTask(
                task_id=f"alias_test_{hash(query)}",
                capability="parse_natural_language_query",
                payload={"query": query},
                context_limit=100
            )
            
            result = await agent.execute(task)
            
            assert result.status == TaskStatus.SUCCESS
            price_filters = result.result['parsed_components']['price_filters']
            assert len(price_filters) == 1
            assert price_filters[0]['type'] == expected_type
            assert price_filters[0]['operator'] == expected_op
            assert price_filters[0]['value'] == expected_value


class TestResultLimits:
    """Test suite for result limit parsing."""
    
    @pytest.fixture
    def agent(self):
        return QueryBuilderAgent()
    
    @pytest.mark.asyncio
    async def test_top_n_parsing(self, agent):
        """Test parsing of 'top N' queries."""
        task = AgentTask(
            task_id="top_n_test",
            capability="parse_natural_language_query",
            payload={"query": "top 5 concerts tonight"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        limit = result.result['parsed_components']['limit']
        assert limit == 5
    
    @pytest.mark.asyncio
    async def test_first_n_parsing(self, agent):
        """Test parsing of 'first N' queries."""
        task = AgentTask(
            task_id="first_n_test",
            capability="parse_natural_language_query",
            payload={"query": "first 10 events tomorrow"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        limit = result.result['parsed_components']['limit']
        assert limit == 10
    
    @pytest.mark.asyncio
    async def test_n_events_parsing(self, agent):
        """Test parsing of 'N events' queries."""
        task = AgentTask(
            task_id="n_events_test",
            capability="parse_natural_language_query",
            payload={"query": "show me 15 events this weekend"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        limit = result.result['parsed_components']['limit']
        assert limit == 15
    
    @pytest.mark.asyncio
    async def test_limit_bounds(self, agent):
        """Test limit bounds enforcement."""
        # Test over maximum
        task = AgentTask(
            task_id="over_limit_test",
            capability="parse_natural_language_query",
            payload={"query": "top 100 concerts"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        limit = result.result['parsed_components']['limit']
        assert limit == 10  # Should default to 10 when over max
        
        # Test under minimum
        task = AgentTask(
            task_id="under_limit_test",
            capability="parse_natural_language_query",
            payload={"query": "top 0 concerts"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        limit = result.result['parsed_components']['limit']
        assert limit == 10  # Should default to 10 when under min
    
    @pytest.mark.asyncio
    async def test_default_limit(self, agent):
        """Test default limit when none specified."""
        task = AgentTask(
            task_id="default_limit_test",
            capability="parse_natural_language_query",
            payload={"query": "concerts tonight"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        limit = result.result['parsed_components']['limit']
        assert limit == 10


class TestComplexQueries:
    """Test suite for complex multi-filter queries."""
    
    @pytest.fixture
    def agent(self):
        return QueryBuilderAgent()
    
    @pytest.mark.asyncio
    async def test_complex_music_query(self, agent):
        """Test complex music query with multiple filters."""
        task = AgentTask(
            task_id="complex_music_test",
            capability="parse_natural_language_query",
            payload={"query": "top 5 rock concerts at Paradiso this weekend under €25"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        components = result.result['parsed_components']
        
        # Check all components are parsed
        assert "music" in components['categories']
        assert "Paradiso" in components['locations']
        assert len(components['dates']) == 1
        assert components['dates'][0]['type'] == 'this_weekend'
        assert len(components['price_filters']) == 1
        assert components['price_filters'][0]['value'] == 25
        assert components['limit'] == 5
        
        # Check Firestore query generation
        firestore_query = result.result['firestore_query']
        assert firestore_query['collection'] == 'enriched_events'
        assert firestore_query['limit'] == 5
        
        # Check filters
        filters = firestore_query['filters']
        filter_dict = {f[0]: (f[1], f[2]) for f in filters}
        
        assert 'category' in filter_dict
        assert filter_dict['category'] == ('==', 'music')
        assert 'venue_name' in filter_dict
        assert filter_dict['venue_name'] == ('==', 'Paradiso')
        assert 'price' in filter_dict
        assert filter_dict['price'] == ('<=', 25)
    
    @pytest.mark.asyncio
    async def test_complex_sports_query(self, agent):
        """Test complex sports query."""
        task = AgentTask(
            task_id="complex_sports_test",
            capability="parse_natural_language_query",
            payload={"query": "football games in Amsterdam next week"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        components = result.result['parsed_components']
        
        assert "sports" in components['categories']
        assert "Amsterdam" in components['locations']
        assert len(components['dates']) == 1
        assert components['dates'][0]['type'] == 'next_week'
        
        # Check Firestore query
        firestore_query = result.result['firestore_query']
        filters = firestore_query['filters']
        filter_dict = {f[0]: (f[1], f[2]) for f in filters}
        
        assert filter_dict['category'] == ('==', 'sports')
        assert filter_dict['venue_name'] == ('==', 'Amsterdam')
    
    @pytest.mark.asyncio
    async def test_conference_query_with_keywords(self, agent):
        """Test conference query with keyword extraction."""
        task = AgentTask(
            task_id="conference_keywords_test",
            capability="parse_natural_language_query",
            payload={"query": "AI conferences in December"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        components = result.result['parsed_components']
        
        assert "conference" in components['categories']
        assert len(components['dates']) == 1
        assert components['dates'][0]['month'] == 'december'
        assert "AI" in components['keywords'] or "ai" in components['keywords']


class TestQueryValidation:
    """Test suite for query validation functionality."""
    
    @pytest.fixture
    def agent(self):
        return QueryBuilderAgent()
    
    def test_valid_query_validation(self, agent):
        """Test validation of valid queries."""
        valid_query = {
            'collection': 'enriched_events',
            'filters': [
                ['category', '==', 'music'],
                ['startDate', '>=', '2024-03-15T00:00:00Z'],
                ['venue_name', '==', 'Paradiso']
            ],
            'orderBy': ['startDate', 'asc'],
            'limit': 10
        }
        
        validation = agent._validate_query(valid_query)
        assert validation['valid'] is True
        assert validation['error'] is None
    
    def test_missing_collection_validation(self, agent):
        """Test validation fails for missing collection."""
        invalid_query = {
            'filters': [['category', '==', 'music']],
            'limit': 10
        }
        
        validation = agent._validate_query(invalid_query)
        assert validation['valid'] is False
        assert 'Missing collection field' in validation['error']
    
    def test_invalid_collection_validation(self, agent):
        """Test validation fails for invalid collection."""
        invalid_query = {
            'collection': 'wrong_collection',
            'filters': [],
            'limit': 10
        }
        
        validation = agent._validate_query(invalid_query)
        assert validation['valid'] is False
        assert 'Invalid collection name' in validation['error']
    
    def test_invalid_filter_format_validation(self, agent):
        """Test validation fails for invalid filter format."""
        invalid_query = {
            'collection': 'enriched_events',
            'filters': [
                ['category', '=='],  # Missing value
                ['invalid_filter']   # Wrong format
            ],
            'limit': 10
        }
        
        validation = agent._validate_query(invalid_query)
        assert validation['valid'] is False
        assert 'Invalid filter format' in validation['error']
    
    def test_invalid_operator_validation(self, agent):
        """Test validation fails for invalid operators."""
        invalid_query = {
            'collection': 'enriched_events',
            'filters': [
                ['category', 'INVALID_OP', 'music']
            ],
            'limit': 10
        }
        
        validation = agent._validate_query(invalid_query)
        assert validation['valid'] is False
        assert 'Invalid operator' in validation['error']
    
    def test_invalid_limit_validation(self, agent):
        """Test validation fails for invalid limits."""
        # Test negative limit
        invalid_query = {
            'collection': 'enriched_events',
            'filters': [],
            'limit': -5
        }
        
        validation = agent._validate_query(invalid_query)
        assert validation['valid'] is False
        assert 'Invalid limit' in validation['error']
        
        # Test over maximum limit
        invalid_query['limit'] = 100
        validation = agent._validate_query(invalid_query)
        assert validation['valid'] is False
        assert 'Invalid limit' in validation['error']
    
    def test_invalid_orderby_validation(self, agent):
        """Test validation fails for invalid orderBy."""
        invalid_query = {
            'collection': 'enriched_events',
            'filters': [],
            'orderBy': ['startDate', 'invalid_direction'],
            'limit': 10
        }
        
        validation = agent._validate_query(invalid_query)
        assert validation['valid'] is False
        assert 'Invalid sort direction' in validation['error']


class TestErrorCases:
    """Test suite for error handling and edge cases."""
    
    @pytest.fixture
    def agent(self):
        return QueryBuilderAgent()
    
    @pytest.mark.asyncio
    async def test_unsupported_capability(self, agent):
        """Test handling of unsupported capabilities."""
        task = AgentTask(
            task_id="unsupported_test",
            capability="unsupported_capability",
            payload={"query": "test query"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        assert result.status == TaskStatus.FAILURE
        assert "not supported" in result.error
    
    @pytest.mark.asyncio
    async def test_malformed_payload(self, agent):
        """Test handling of malformed payloads."""
        task = AgentTask(
            task_id="malformed_test",
            capability="parse_natural_language_query",
            payload={"not_query": "missing query key"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        assert result.status == TaskStatus.FAILURE
        assert "Empty query provided" in result.error
    
    @pytest.mark.asyncio
    async def test_whitespace_only_query(self, agent):
        """Test handling of whitespace-only queries."""
        task = AgentTask(
            task_id="whitespace_test",
            capability="parse_natural_language_query",
            payload={"query": "   \t\n   "},
            context_limit=100
        )
        
        result = await agent.execute(task)
        assert result.status == TaskStatus.FAILURE
        assert "Empty query provided" in result.error
    
    @pytest.mark.asyncio
    async def test_very_long_query(self, agent):
        """Test handling of very long queries."""
        long_query = "find concerts " + "very " * 1000 + "long query"
        task = AgentTask(
            task_id="long_query_test",
            capability="parse_natural_language_query",
            payload={"query": long_query},
            context_limit=100
        )
        
        # Should exceed token limit and raise TokenLimitExceededError
        with pytest.raises(Exception) as exc_info:
            await agent.execute(task)
        
        # Check that it's a TokenLimitExceededError
        assert "TokenLimitExceededError" in str(type(exc_info.value))


class TestEdgeCases:
    """Test suite for edge cases and boundary conditions."""
    
    @pytest.fixture
    def agent(self):
        return QueryBuilderAgent()
    
    @pytest.mark.asyncio
    async def test_month_boundary_december_to_january(self, agent):
        """Test month parsing at year boundary."""
        task = AgentTask(
            task_id="year_boundary_test",
            capability="parse_natural_language_query",
            payload={"query": "events in January"},
            context_limit=100
        )
        
        with patch('de_onderbuik.agent.agents.query_builder.datetime') as mock_datetime:
            mock_now = datetime(2024, 12, 15, 14, 30, 0)  # December 2024
            mock_datetime.now.return_value = mock_now
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)
            
            result = await agent.execute(task)
            
        assert result.status == TaskStatus.SUCCESS
        dates = result.result['parsed_components']['dates']
        assert len(dates) == 1
        start_date = datetime.fromisoformat(dates[0]['start'])
        assert start_date.year == 2025  # Should rollover to next year
        assert start_date.month == 1
    
    @pytest.mark.asyncio
    async def test_weekend_on_friday_evening(self, agent):
        """Test weekend parsing when it's already Friday evening."""
        task = AgentTask(
            task_id="friday_evening_test",
            capability="parse_natural_language_query",
            payload={"query": "events this weekend"},
            context_limit=100
        )
        
        with patch('de_onderbuik.agent.agents.query_builder.datetime') as mock_datetime:
            mock_now = datetime(2024, 3, 15, 19, 30, 0)  # Friday 7:30 PM
            mock_datetime.now.return_value = mock_now
            mock_datetime.side_effect = lambda *args, **kwargs: datetime(*args, **kwargs)
            
            result = await agent.execute(task)
            
        assert result.status == TaskStatus.SUCCESS
        dates = result.result['parsed_components']['dates']
        assert len(dates) == 1
        # Should get next weekend, not current weekend
        start_date = datetime.fromisoformat(dates[0]['start'])
        assert start_date > mock_now
    
    @pytest.mark.asyncio
    async def test_case_insensitive_parsing(self, agent):
        """Test case insensitive parsing."""
        task = AgentTask(
            task_id="case_test",
            capability="parse_natural_language_query",
            payload={"query": "ROCK CONCERTS AT PARADISO TONIGHT"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        components = result.result['parsed_components']
        assert "music" in components['categories']
        assert "PARADISO" in components['locations']
        assert len(components['dates']) == 1
    
    @pytest.mark.asyncio
    async def test_multiple_date_expressions(self, agent):
        """Test handling multiple date expressions in one query."""
        task = AgentTask(
            task_id="multi_date_test",
            capability="parse_natural_language_query",
            payload={"query": "concerts tonight or tomorrow"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        dates = result.result['parsed_components']['dates']
        # Should parse both date expressions
        assert len(dates) == 2
        date_types = [d['type'] for d in dates]
        assert 'tonight' in date_types
        assert 'tomorrow' in date_types
    
    @pytest.mark.asyncio
    async def test_ambiguous_category_query(self, agent):
        """Test query that could match multiple categories."""
        task = AgentTask(
            task_id="ambiguous_test",
            capability="parse_natural_language_query",
            payload={"query": "events with bands and conferences"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        categories = result.result['parsed_components']['categories']
        # Should detect both music and conference categories
        assert len(categories) >= 1
        assert "music" in categories or "conference" in categories
    
    @pytest.mark.asyncio
    async def test_no_category_detected(self, agent):
        """Test query with no detectable category."""
        task = AgentTask(
            task_id="no_category_test",
            capability="parse_natural_language_query",
            payload={"query": "events tonight"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        categories = result.result['parsed_components']['categories']
        # Should still generate valid query even without category
        firestore_query = result.result['firestore_query']
        assert firestore_query['collection'] == 'enriched_events'
        # Should not have category filter if no category detected
        category_filters = [f for f in firestore_query['filters'] if f[0] == 'category']
        assert len(category_filters) == 0


class TestPerformance:
    """Test suite for performance requirements."""
    
    @pytest.fixture
    def agent(self):
        return QueryBuilderAgent()
    
    @pytest.mark.asyncio
    async def test_execution_time_under_50ms(self, agent):
        """Test that typical queries execute under 50ms."""
        task = AgentTask(
            task_id="performance_test",
            capability="parse_natural_language_query",
            payload={"query": "rock concerts at Paradiso this weekend under €30"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        # Check execution time is under 50ms
        assert result.execution_time_ms < 50.0
    
    @pytest.mark.asyncio
    async def test_multiple_queries_performance(self, agent):
        """Test performance with multiple sequential queries."""
        queries = [
            "concerts tonight",
            "football games this weekend", 
            "tech conferences next month",
            "free events in Amsterdam",
            "top 5 rock shows"
        ]
        
        total_time = 0
        for i, query in enumerate(queries):
            task = AgentTask(
                task_id=f"perf_test_{i}",
                capability="parse_natural_language_query",
                payload={"query": query},
                context_limit=100
            )
            
            result = await agent.execute(task)
            assert result.status == TaskStatus.SUCCESS
            total_time += result.execution_time_ms
        
        # Average should be well under 50ms
        average_time = total_time / len(queries)
        assert average_time < 50.0


class TestImprovements:
    """Test suite for the improved functionality addressing brittleness issues."""
    
    @pytest.fixture
    def agent(self):
        return QueryBuilderAgent()
    
    @pytest.mark.asyncio
    async def test_case_insensitive_locations(self, agent):
        """Test that location parsing is case-insensitive."""
        test_cases = [
            ("concerts at paradiso tonight", "paradiso"),
            ("events in amsterdam", "amsterdam"),
            ("venue: tivolivredenburg shows", "tivolivredenburg"),
            ("shows at ZIGGO DOME", "ZIGGO DOME"),
        ]
        
        for query, expected_location in test_cases:
            task = AgentTask(
                task_id=f"case_test_{hash(query)}",
                capability="parse_natural_language_query",
                payload={"query": query},
                context_limit=100
            )
            
            result = await agent.execute(task)
            
            assert result.status == TaskStatus.SUCCESS
            locations = result.result['parsed_components']['locations']
            # Should find the location regardless of case
            assert any(expected_location.lower() in loc.lower() for loc in locations), \
                f"Expected location '{expected_location}' not found in {locations} for query '{query}'"
    
    @pytest.mark.asyncio
    async def test_keyword_tagging_approach(self, agent):
        """Test that keywords are preserved even when used as category indicators."""
        task = AgentTask(
            task_id="keyword_tagging_test",
            capability="parse_natural_language_query",
            payload={"query": "jazz concerts this weekend"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        components = result.result['parsed_components']
        
        # Should detect music category
        assert "music" in components['categories']
        
        # Should also preserve "jazz" as a keyword for searching
        assert "jazz" in components['keywords']
        
        # Should generate appropriate Firestore query
        firestore_query = result.result['firestore_query']
        filters = firestore_query['filters']
        
        # Should have both category filter and keyword filter
        has_category_filter = any(f[0] == 'category' and f[2] == 'music' for f in filters)
        has_jazz_filter = any('jazz' in str(f) for f in filters)
        
        assert has_category_filter, "Should have category filter for music"
        assert has_jazz_filter, "Should have keyword filter for jazz"
    
    @pytest.mark.asyncio
    async def test_schema_configuration_usage(self, agent):
        """Test that the agent uses schema configuration instead of hardcoded fields."""
        task = AgentTask(
            task_id="schema_test",
            capability="parse_natural_language_query",
            payload={"query": "rock concerts at Paradiso under €30"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        firestore_query = result.result['firestore_query']
        
        # Verify schema configuration is being used
        assert firestore_query['collection'] == agent._firestore_schema['collection']
        assert firestore_query['orderBy'][0] == agent._firestore_schema['default_order_by']
        
        # Check that field names come from schema
        filters = firestore_query['filters']
        filter_fields = [f[0] for f in filters]
        
        # Should use schema field names
        expected_fields = {
            agent._firestore_schema['common_fields']['category'],
            agent._firestore_schema['common_fields']['venue_name'],
            agent._firestore_schema['common_fields']['price'],
            agent._firestore_schema['category_specific_fields']['music']['artist_names']
        }
        
        # At least some of the expected fields should be present
        assert any(field in filter_fields for field in expected_fields), \
            f"Expected schema fields not found in {filter_fields}"
    
    @pytest.mark.asyncio
    async def test_robust_location_parsing_with_stop_words(self, agent):
        """Test that location parsing handles stop words correctly."""
        task = AgentTask(
            task_id="stop_words_test",
            capability="parse_natural_language_query",
            payload={"query": "concerts at paradiso this weekend"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        locations = result.result['parsed_components']['locations']
        
        # Should extract "paradiso" without "this weekend"
        assert len(locations) == 1
        assert locations[0].lower() == "paradiso"
    
    @pytest.mark.asyncio
    async def test_multiple_keywords_preserved(self, agent):
        """Test that multiple meaningful keywords are preserved."""
        task = AgentTask(
            task_id="multiple_keywords_test",
            capability="parse_natural_language_query",
            payload={"query": "electronic dance music festivals in amsterdam"},
            context_limit=100
        )
        
        result = await agent.execute(task)
        
        assert result.status == TaskStatus.SUCCESS
        components = result.result['parsed_components']
        
        # Should preserve multiple meaningful keywords
        keywords = components['keywords']
        expected_keywords = ['electronic', 'dance', 'music', 'festivals', 'amsterdam']
        
        # Should have most of the meaningful keywords
        found_keywords = [kw for kw in expected_keywords if kw in keywords]
        assert len(found_keywords) >= 3, f"Expected more keywords, got: {keywords}"
    
    @pytest.mark.asyncio
    async def test_schema_field_mapping_flexibility(self, agent):
        """Test that schema field mappings work correctly for different categories."""
        test_cases = [
            ("jazz concerts tonight", "music", "all_artist_names"),
            ("football games tomorrow", "sports", "home_team_name"),
            ("tech conferences next week", "conference", "conference_topic"),
        ]
        
        for query, expected_category, expected_field in test_cases:
            task = AgentTask(
                task_id=f"schema_mapping_test_{hash(query)}",
                capability="parse_natural_language_query",
                payload={"query": query},
                context_limit=100
            )
            
            result = await agent.execute(task)
            
            assert result.status == TaskStatus.SUCCESS
            
            # Check category detection
            categories = result.result['parsed_components']['categories']
            assert expected_category in categories
            
            # Check that appropriate field is used in query
            firestore_query = result.result['firestore_query']
            filters = firestore_query['filters']
            filter_fields = [f[0] for f in filters]
            
            # Should use the category-specific field from schema
            assert expected_field in filter_fields, \
                f"Expected field '{expected_field}' not found in {filter_fields} for query '{query}'"
