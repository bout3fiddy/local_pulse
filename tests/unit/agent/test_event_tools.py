"""
Unit tests for event-related agent tools.

These tests verify that our tools work correctly in isolation,
mocking external dependencies to ensure fast, reliable testing.
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from datetime import datetime
import asyncio

from local_pulse.agent.tools.conversation import search_events_tool, QueryFilter, QueryParser
from local_pulse.agent.tools.analysis import analyze_poster_tool
from local_pulse.agent.tools.enrichment import enrich_event_data_tool


class TestSearchEventsTool:
    """Test suite for the search_events_tool."""
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.conversation.EventSearcher')
    @patch('local_pulse.agent.tools.conversation.QueryParser')
    async def test_search_with_filters(self, mock_parser_class, mock_searcher_class):
        """Test searching with specific filters."""
        # Create a proper QueryFilter object for the mock to return
        test_filter = QueryFilter(
            event_types=["concert"],
            venues=["Paradiso"],
            date_range=("2024-01-20", "2024-01-21")
        )
        
        # Mock the parser instance and its parse method (now async)
        mock_parser_instance = Mock()
        mock_parser_instance.parse = AsyncMock(return_value=test_filter)
        mock_parser_class.return_value = mock_parser_instance
        
        # Mock the searcher instance and its methods
        mock_searcher_instance = Mock()
        mock_searcher_instance.search_by_filters = AsyncMock(return_value=[
            {
                "eventName": "Test Concert",
                "venue": {"name": "Paradiso"},
                "date": "2024-01-20"
            }
        ])
        mock_searcher_class.return_value = mock_searcher_instance
        
        # Execute tool using invoke (tools are LangChain BaseTool objects)
        result = await search_events_tool.ainvoke({
            "query": "concerts at Paradiso tomorrow",
            "limit": 5
        })
        
        # Assertions
        assert result["success"] is True
        assert result["count"] == 1
        assert len(result["events"]) == 1
        assert result["events"][0]["eventName"] == "Test Concert"
        assert result["filters_applied"]["venues"] == ["Paradiso"]
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.conversation.EventSearcher')
    @patch('local_pulse.agent.tools.conversation.QueryParser')
    async def test_search_general_query(self, mock_parser_class, mock_searcher_class):
        """Test searching with a general query (no specific filters)."""
        # Create an empty QueryFilter for general queries
        empty_filter = QueryFilter()
        
        # Mock the parser instance and its parse method (now async)
        mock_parser_instance = Mock()
        mock_parser_instance.parse = AsyncMock(return_value=empty_filter)
        mock_parser_class.return_value = mock_parser_instance
        
        # Mock the searcher instance and its methods
        mock_searcher_instance = Mock()
        mock_searcher_instance.get_recent_events = AsyncMock(return_value=[
            {"eventName": "Event 1"},
            {"eventName": "Event 2"}
        ])
        mock_searcher_class.return_value = mock_searcher_instance
        
        # Execute tool using ainvoke
        result = await search_events_tool.ainvoke({
            "query": "what's happening",
            "limit": 10
        })
        
        # Assertions
        assert result["success"] is True
        assert result["count"] == 2
        assert len(result["events"]) == 2
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.conversation.EventSearcher')
    @patch('local_pulse.agent.tools.conversation.QueryParser')
    async def test_search_error_handling(self, mock_parser_class, mock_searcher_class):
        """Test error handling in search tool."""
        # Mock the parser instance to raise exception
        mock_parser_instance = Mock()
        mock_parser_instance.parse.side_effect = Exception("Database error")
        mock_parser_class.return_value = mock_parser_instance
        
        # Execute tool using ainvoke
        result = await search_events_tool.ainvoke({
            "query": "test query",
            "limit": 5
        })
        
        # Assertions
        assert result["success"] is False
        assert "Database error" in result["error"]
        assert result["events"] == []


class TestAnalyzePosterTool:
    """Test suite for the analyze_poster_tool."""
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.analysis.get_config')
    @patch('local_pulse.agent.tools.analysis.PosterDetector')
    @patch('local_pulse.agent.tools.analysis.MultimodalAnalyzer')
    @patch('local_pulse.agent.tools.analysis.cv2')
    @patch('local_pulse.agent.tools.analysis.Path')
    async def test_analyze_poster_success(self, mock_path, mock_cv2, mock_analyzer_class, mock_detector_class, mock_get_config):
        """Test successful poster analysis."""
        # Mock path exists
        mock_path.return_value.exists.return_value = True
        
        # Mock config
        mock_get_config.return_value = {"openrouter_api_key": "test_key"}
        
        # Mock image loading
        mock_cv2.imread.return_value = Mock(shape=(100, 100, 3))
        mock_cv2.imencode.return_value = (True, Mock())
        
        # Mock detector
        mock_detector = mock_detector_class.return_value
        mock_detector.detect_posters = AsyncMock(return_value=[{"bbox": [0, 0, 100, 100]}])
        mock_detector.extract_crops.return_value = [Mock()]
        
        # Mock analyzer
        mock_analyzer = mock_analyzer_class.return_value
        mock_analyzer.analyze = AsyncMock(return_value={
            "eventName": "Jazz Night",
            "venue": {"name": "Blue Note"},
            "date": "2024-02-15",
            "extractionConfidence": 0.95
        })
        
        # Execute tool using ainvoke
        result = await analyze_poster_tool.ainvoke({
            "image_path": "/path/to/poster.jpg",
            "config": {"openrouter_api_key": "test_key"}
        })
        
        # Assertions
        assert result["success"] is True
        assert len(result["events"]) == 1
        assert result["events"][0]["eventName"] == "Jazz Night"
        assert result["confidence"] == 0.95
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.analysis.get_config')
    @patch('local_pulse.agent.tools.analysis.PosterDetector')
    @patch('local_pulse.agent.tools.analysis.MultimodalAnalyzer')
    @patch('local_pulse.agent.tools.analysis.cv2')
    @patch('local_pulse.agent.tools.analysis.Path')
    async def test_analyze_poster_no_data(self, mock_path, mock_cv2, mock_analyzer_class, mock_detector_class, mock_get_config):
        """Test poster analysis with no extracted data."""
        # Mock path exists
        mock_path.return_value.exists.return_value = True
        
        # Mock config
        mock_get_config.return_value = {"openrouter_api_key": "test_key"}
        
        # Mock image loading
        mock_cv2.imread.return_value = Mock(shape=(100, 100, 3))
        mock_cv2.imencode.return_value = (True, Mock())
        
        # Mock detector
        mock_detector = mock_detector_class.return_value
        mock_detector.detect_posters = AsyncMock(return_value=[])
        mock_detector.extract_crops.return_value = [Mock()]
        
        # Mock analyzer returning None
        mock_analyzer = mock_analyzer_class.return_value
        mock_analyzer.analyze = AsyncMock(return_value=None)
        
        # Execute tool using ainvoke
        result = await analyze_poster_tool.ainvoke({
            "image_path": "/path/to/poster.jpg",
            "config": {"openrouter_api_key": "test_key"}
        })
        
        # Assertions
        assert result["success"] is False
        assert len(result["events"]) == 0
        assert result["confidence"] == 0.0
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.analysis.Path')
    async def test_analyze_poster_error(self, mock_path):
        """Test error handling in poster analysis."""
        # Mock path not exists
        mock_path.return_value.exists.return_value = False
        
        # Execute tool using ainvoke
        result = await analyze_poster_tool.ainvoke({
            "image_path": "/nonexistent/poster.jpg"
        })
        
        # Assertions
        assert result["success"] is False
        assert "not found" in result["error"]
        assert result["events"] == []


class TestEnrichEventTool:
    """Test suite for the enrich_event_data_tool."""
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.enrichment.get_enrichment_engine')
    async def test_enrich_event_success(self, mock_get_engine):
        """Test successful event enrichment."""
        # Mock engine
        mock_engine = Mock()
        mock_get_engine.return_value = mock_engine
        
        # Mock query generator
        mock_engine.query_generator.generate_all_queries = AsyncMock(return_value={
            "venue": ["venue query 1", "venue query 2"],
            "Artist Name": ["artist query 1", "artist query 2"]
        })
        
        # Mock enrichment methods
        from local_pulse.data.schemas import CachedVenue, CachedArtist, EnrichmentStatus
        
        mock_engine.enrich_venue = AsyncMock(return_value=CachedVenue(
            name="Test Venue",
            city="Amsterdam",
            address="123 Test St",
            enrichment_status=EnrichmentStatus.SUCCESS
        ))
        
        mock_engine.enrich_artist = AsyncMock(return_value=CachedArtist(
            name="Artist Name",
            genres=["Jazz", "Blues"],
            social_link="https://instagram.com/artist",
            enrichment_status=EnrichmentStatus.SUCCESS
        ))
        
        # Execute tool using ainvoke
        result = await enrich_event_data_tool.ainvoke({
            "event_data": {
                "eventName": "Test Event",
                "venue": {"name": "Test Venue", "locationDetails": "Amsterdam"},
                "artists": ["Artist Name"]
            },
            "event_id": "test_123"
        })
        
        # Assertions
        assert result["success"] is True
        assert result["enriched_venue"] is not None
        assert result["enriched_venue"]["name"] == "Test Venue"
        assert len(result["enriched_artists"]) == 1
        assert result["enriched_artists"][0]["name"] == "Artist Name"
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.enrichment.get_enrichment_engine')
    async def test_enrich_event_failure(self, mock_get_engine):
        """Test enrichment failure handling."""
        # Mock engine to raise exception
        mock_get_engine.side_effect = Exception("Enrichment service error")
        
        # Execute tool using ainvoke
        result = await enrich_event_data_tool.ainvoke({
            "event_data": {"eventName": "Test Event"},
            "event_id": "test_123"
        })
        
        # Assertions
        assert result["success"] is False
        assert "Enrichment service error" in result["error"]
        assert result["enriched_venue"] is None
        assert result["enriched_artists"] == []


class TestParseQueryTool:
    """Test suite for the parse_query_tool (QueryParser.parse)."""
    
    @pytest.mark.asyncio
    async def test_parse_query_success(self):
        """Test successful query parsing."""
        # Execute tool (parse_query_tool is now QueryParser.parse)
        result = await QueryParser.parse("jazz concerts this weekend at Paradiso")
        
        # Assertions - parse returns a QueryFilter object
        assert isinstance(result, QueryFilter)
        assert "jazz" in result.event_types or "jazz" in result.keywords
        assert "Paradiso" in result.venues
        assert result.date_range is not None
    
    @pytest.mark.asyncio
    async def test_parse_query_error(self):
        """Test error handling in query parsing."""
        # Test with empty string
        result = await QueryParser.parse("")
        
        # Should still return a QueryFilter, just empty
        assert isinstance(result, QueryFilter)
        assert result.venues == []
        assert result.artists == []