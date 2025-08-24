"""
Unit tests for web search tools.

These tests verify web search functionality with mocked external APIs
to ensure fast, cost-free testing.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock, AsyncMock
import os
import asyncio

from local_pulse.agent.tools.web_tools import (
    web_search_tool,
    create_tavily_client,
)


class TestWebSearchTool:
    """Test suite for the web_search_tool."""
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.web_tools._tavily_client')
    async def test_web_search_with_tavily(self, mock_tavily):
        """Test web search when Tavily is configured."""
        # Setup mock Tavily results
        mock_tavily.search.return_value = {
            "results": [
                {
                    "title": "Jazz Festival Amsterdam",
                    "content": "Annual jazz festival featuring international artists",
                    "url": "https://example.com/jazz-festival",
                    "score": 0.95
                },
                {
                    "title": "Paradiso Venue",
                    "content": "Historic music venue in Amsterdam",
                    "url": "https://paradiso.nl",
                    "score": 0.90
                }
            ],
            "answer": "Jazz events in Amsterdam include annual festivals and concerts at historic venues."
        }
        
        # Execute tool
        result = await web_search_tool.ainvoke({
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
        assert "answer" in result
        assert "annual festivals" in result["answer"]
        
        # Verify mock was called
        mock_tavily.search.assert_called_once()
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.web_tools._tavily_client', None)
    async def test_web_search_without_tavily(self):
        """Test web search when Tavily is not configured."""
        # Execute tool without Tavily
        result = await web_search_tool.ainvoke({
            "query": "test query",
            "max_results": 3
        })
        
        # Assertions
        assert result["success"] is False
        assert "TAVILY_API_KEY missing" in result["error"]
        assert result["results"] == []
        assert result["count"] == 0
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.web_tools._tavily_client')
    async def test_web_search_error_handling(self, mock_tavily):
        """Test error handling in web search."""
        # Setup mock to raise exception
        mock_tavily.search.side_effect = Exception("API error")
        
        # Execute tool
        result = await web_search_tool.ainvoke({
            "query": "test query",
            "max_results": 3
        })
        
        # Assertions
        assert result["success"] is False
        assert "API error" in result["error"]
        assert result["results"] == []
    
    @pytest.mark.asyncio
    @patch('local_pulse.agent.tools.web_tools._tavily_client')
    async def test_web_search_with_custom_max_results(self, mock_tavily):
        """Test web search with custom max_results parameter."""
        # Setup mock
        mock_tavily.search.return_value = {
            "results": [
                {"title": f"Result {i}", "content": f"Content {i}", "url": f"url{i}", "score": 0.9}
                for i in range(10)
            ]
        }
        
        # Execute with max_results=7
        result = await web_search_tool.ainvoke({
            "query": "test query",
            "max_results": 7
        })
        
        # Assertions
        assert result["success"] is True
        assert result["count"] == 7
        assert len(result["results"]) == 7


class TestTavilyCreation:
    """Test suite for Tavily client creation."""
    
    @patch.dict(os.environ, {"TAVILY_API_KEY": "test_api_key"})
    @patch('local_pulse.agent.tools.web_tools.TavilyClient')
    def test_create_tavily_with_api_key(self, mock_tavily_class):
        """Test Tavily client creation when API key is present."""
        # Setup mock
        mock_tavily_instance = Mock()
        mock_tavily_class.return_value = mock_tavily_instance
        
        # Create client
        client = create_tavily_client()
        
        # Assertions
        assert client is not None
        assert client == mock_tavily_instance
        mock_tavily_class.assert_called_once_with(api_key="test_api_key")
    
    @patch.dict(os.environ, {}, clear=True)
    def test_create_tavily_without_api_key(self):
        """Test Tavily client creation when API key is missing."""
        # Create client without API key
        client = create_tavily_client()
        
        # Assertions
        assert client is None