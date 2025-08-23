"""
Unit tests for web search tools.

These tests verify web search functionality with mocked external APIs
to ensure fast, cost-free testing.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import os

from local_pulse.agent.tools.web_tools import (
    web_search_tool,
    search_venue_info_tool,
    search_artist_info_tool,
    create_tavily_search_tool,
)


class TestWebSearchTool:
    """Test suite for the web_search_tool."""
    
    @patch('local_pulse.agent.tools.web_tools._tavily_tool')
    def test_web_search_with_tavily(self, mock_tavily):
        """Test web search when Tavily is configured."""
        # Setup mock Tavily results
        mock_tavily.invoke.return_value = [
            {
                "title": "Jazz Festival Amsterdam",
                "content": "Annual jazz festival featuring international artists",
                "url": "https://example.com/jazz-festival"
            },
            {
                "title": "Paradiso Venue",
                "content": "Historic music venue in Amsterdam",
                "url": "https://paradiso.nl"
            }
        ]
        
        # Execute tool
        result = web_search_tool.invoke({
            "query": "jazz events Amsterdam",
            "max_results": 2
        })
        
        # Assertions
        assert result["success"] is True
        assert result["query"] == "jazz events Amsterdam"
        assert result["count"] == 2
        assert len(result["results"]) == 2
        assert result["results"][0]["title"] == "Jazz Festival Amsterdam"
        assert result["results"][1]["url"] == "https://paradiso.nl"
        
        # Verify mock was called
        mock_tavily.invoke.assert_called_once_with({"query": "jazz events Amsterdam"})
    
    @patch('local_pulse.agent.tools.web_tools._tavily_tool', None)
    def test_web_search_without_tavily(self):
        """Test web search when Tavily is not configured."""
        # Execute tool without Tavily
        result = web_search_tool.invoke({
            "query": "test query",
            "max_results": 3
        })
        
        # Assertions
        assert result["success"] is False
        assert "TAVILY_API_KEY missing" in result["error"]
        assert result["results"] == []
        assert result["count"] == 0
    
    @patch('local_pulse.agent.tools.web_tools._tavily_tool')
    def test_web_search_error_handling(self, mock_tavily):
        """Test error handling in web search."""
        # Setup mock to raise exception
        mock_tavily.invoke.side_effect = Exception("API error")
        
        # Execute tool
        result = web_search_tool.invoke({
            "query": "test query",
            "max_results": 3
        })
        
        # Assertions
        assert result["success"] is False
        assert "API error" in result["error"]
        assert result["results"] == []


class TestVenueSearchTool:
    """Test suite for the search_venue_info_tool."""
    
    @patch('local_pulse.agent.tools.web_tools.web_search_tool')
    def test_search_venue_info_success(self, mock_web_search):
        """Test successful venue information search."""
        # Setup mock
        mock_web_search.return_value = {
            "success": True,
            "results": [
                {
                    "title": "Paradiso Amsterdam",
                    "snippet": "Capacity: 1500, Address: Weteringschans 6",
                    "url": "https://paradiso.nl/info"
                }
            ]
        }
        
        # Execute tool
        result = search_venue_info_tool.invoke({
            "venue_name": "Paradiso",
            "location": "Amsterdam"
        })
        
        # Assertions
        assert result["success"] is True
        assert result["venue_name"] == "Paradiso"
        assert result["location"] == "Amsterdam"
        assert len(result["search_results"]) == 1
        assert "Capacity: 1500" in result["search_results"][0]["snippet"]
        
        # Verify web search was called with correct query
        mock_web_search.assert_called_once_with(
            "Paradiso venue Amsterdam capacity address events",
            max_results=5
        )
    
    @patch('local_pulse.agent.tools.web_tools.web_search_tool')
    def test_search_venue_info_failure(self, mock_web_search):
        """Test venue search when web search fails."""
        # Setup mock to return failure
        mock_web_search.return_value = {
            "success": False,
            "error": "Search failed",
            "results": []
        }
        
        # Execute tool
        result = search_venue_info_tool.invoke({
            "venue_name": "Unknown Venue",
            "location": "Amsterdam"
        })
        
        # Assertions
        assert result["success"] is False
        assert "Search failed" in result["error"]


class TestArtistSearchTool:
    """Test suite for the search_artist_info_tool."""
    
    @patch('local_pulse.agent.tools.web_tools.web_search_tool')
    def test_search_artist_info_success(self, mock_web_search):
        """Test successful artist information search."""
        # Setup mock
        mock_web_search.return_value = {
            "success": True,
            "results": [
                {
                    "title": "Jazz Artist Profile",
                    "snippet": "Genre: Contemporary Jazz, Latest Album: Blue Dreams",
                    "url": "https://artist.com/profile"
                },
                {
                    "title": "Tour Dates 2024",
                    "snippet": "Upcoming concerts in Amsterdam, Paris, Berlin",
                    "url": "https://artist.com/tour"
                }
            ]
        }
        
        # Execute tool
        result = search_artist_info_tool.invoke({
            "artist_name": "Jazz Artist",
            "genre": "jazz"
        })
        
        # Assertions
        assert result["success"] is True
        assert result["artist_name"] == "Jazz Artist"
        assert result["genre"] == "jazz"
        assert len(result["search_results"]) == 2
        assert "Contemporary Jazz" in result["search_results"][0]["snippet"]
        assert "Amsterdam" in result["search_results"][1]["snippet"]
        
        # Verify web search was called
        mock_web_search.assert_called_once_with(
            "Jazz Artist jazz music artist tour dates albums",
            max_results=5
        )
    
    @patch('local_pulse.agent.tools.web_tools.web_search_tool')
    def test_search_artist_info_no_genre(self, mock_web_search):
        """Test artist search without genre specification."""
        # Setup mock
        mock_web_search.return_value = {
            "success": True,
            "results": [{"title": "Artist Info", "snippet": "Info", "url": "url"}]
        }
        
        # Execute tool without genre
        result = search_artist_info_tool.invoke({
            "artist_name": "Some Artist",
            "genre": ""
        })
        
        # Assertions
        assert result["success"] is True
        assert result["artist_name"] == "Some Artist"
        
        # Verify query doesn't have double spaces
        mock_web_search.assert_called_once_with(
            "Some Artist  music artist tour dates albums",
            max_results=5
        )


class TestTavilyCreation:
    """Test suite for Tavily tool creation."""
    
    @patch.dict(os.environ, {"TAVILY_API_KEY": "test_api_key"})
    @patch('local_pulse.agent.tools.web_tools.TavilySearchResults')
    def test_create_tavily_with_api_key(self, mock_tavily_class):
        """Test Tavily tool creation when API key is present."""
        # Setup mock
        mock_tavily_instance = Mock()
        mock_tavily_class.return_value = mock_tavily_instance
        
        # Create tool
        tool = create_tavily_search_tool()
        
        # Assertions
        assert tool is not None
        assert tool == mock_tavily_instance
        mock_tavily_class.assert_called_once_with(
            max_results=3,
            api_key="test_api_key"
        )
    
    @patch.dict(os.environ, {}, clear=True)
    def test_create_tavily_without_api_key(self):
        """Test Tavily tool creation when API key is missing."""
        # Create tool without API key
        tool = create_tavily_search_tool()
        
        # Assertions
        assert tool is None
