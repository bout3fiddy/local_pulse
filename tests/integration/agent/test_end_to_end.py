"""
End-to-end tests for agent workflows with mocked LLMs.

These tests verify complete agent workflows from input to output,
using mocked LLMs to avoid API costs during testing.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime
import json

from local_pulse.agent.schemas import (
    ResearchInput,
    ResearchOutput,
    EventDiscoveryInput,
    EventDiscoveryOutput,
)


class MockLLM:
    """Mock LLM that returns predictable responses for testing."""
    
    def __init__(self, responses):
        """Initialize with a list of responses to return in sequence."""
        self.responses = responses
        self.call_count = 0
    
    def invoke(self, messages):
        """Return the next response in the sequence."""
        if self.call_count < len(self.responses):
            response = self.responses[self.call_count]
            self.call_count += 1
            return response
        return Mock(content="No more responses")
    
    def bind_tools(self, tools):
        """Return self for tool binding."""
        return self


class TestEventDiscoveryE2E:
    """End-to-end tests for event discovery workflows."""
    
    @patch('local_pulse.agent.graphs.event_discovery.ChatOpenAI')
    def test_discover_jazz_events(self, mock_llm_class):
        """Test discovering jazz events end-to-end - simplified."""
        # Setup a simple mock that just returns a final answer
        mock_llm = Mock()
        mock_llm_class.return_value = mock_llm
        
        # Mock a simple response without tool calls
        mock_response = Mock()
        mock_response.content = "I found some great jazz events for you this weekend!"
        mock_llm.invoke.return_value = mock_response
        
        # Create input
        discovery_input = EventDiscoveryInput(
            query="Find jazz concerts this weekend"
        )
        
        # Test the brain function directly
        from local_pulse.agent.graphs.event_discovery import call_agent_brain
        
        state = {
            "input": discovery_input.query,
            "messages": [],
            "intermediate_steps": [],
            "output": None,
            "error": None,
            "metadata": {},
            "events_found": [],
            "query_filters": {},
            "needs_enrichment": False
        }
        
        # Call the brain
        brain_result = call_agent_brain(state)
        
        # Should get a final answer without tools
        assert brain_result["next_action"] == "end"
        assert brain_result["output"] == mock_response.content
        assert len(brain_result["messages"]) == 1
    
    @patch('local_pulse.agent.graphs.event_discovery.ChatOpenAI')
    def test_analyze_poster_workflow(self, mock_llm_class):
        """Test poster analysis workflow end-to-end - simplified."""
        # Setup mock LLM with poster analysis response
        mock_llm = Mock()
        mock_llm_class.return_value = mock_llm
        
        mock_response = Mock()
        mock_response.content = """I've analyzed your poster and found:
**Electronic Music Festival 2024**
- Date: February 15, 2024
- Venue: Melkweg, Amsterdam
- Featuring: Carl Cox, Charlotte de Witte"""
        mock_llm.invoke.return_value = mock_response
        
        # Create input with image URL
        discovery_input = EventDiscoveryInput(
            query="What event is in this poster?",
            image_url="https://example.com/poster.jpg"
        )
        
        # Test directly
        from local_pulse.agent.graphs.event_discovery import call_agent_brain
        
        state = {
            "input": discovery_input.query,
            "messages": [],
            "intermediate_steps": [],
            "output": None,
            "metadata": {"image_url": discovery_input.image_url}
        }
        
        # Execute workflow
        brain_result = call_agent_brain(state)
        
        # Should get a direct response
        assert brain_result["next_action"] == "end"
        assert "Electronic Music Festival 2024" in brain_result["output"]
        assert "Carl Cox" in brain_result["output"]


class TestResearchAgentE2E:
    """End-to-end tests for research agent workflows."""
    
    @patch('local_pulse.agent.graphs.research_agent.ChatOpenAI')
    def test_comprehensive_research(self, mock_llm_class):
        """Test comprehensive research workflow - simplified."""
        # Setup mock LLM
        mock_llm = Mock()
        mock_llm_class.return_value = mock_llm
        
        # Create a comprehensive response
        mock_response = Mock()
        mock_response.content = """Based on my research about techno events at Melkweg:

**Techno Events at Melkweg**
I found upcoming techno events at this historic venue.

**Venue Information:**
Melkweg is a legendary music venue in Amsterdam, established in 1970. 
With a capacity of 1,500 people.

The venue continues to be a cornerstone of Amsterdam's vibrant techno scene."""
        
        mock_llm.invoke.return_value = mock_response
        
        # Create research input
        research_input = ResearchInput(
            query="Tell me about techno events at Melkweg",
            include_enrichment=True,
            search_web=True
        )
        
        # Test research agent
        from local_pulse.agent.graphs.research_agent import ResearchAgent
        agent = ResearchAgent()
        
        state = {
            "input": research_input.query,
            "messages": [],
            "intermediate_steps": [],
            "research_findings": [],
            "venues_researched": [],
            "artists_researched": []
        }
        
        # Execute reasoning
        result = agent.reason(state)
        
        # Verify the response
        assert len(result["messages"]) > 0
        final_message = result["messages"][-1]
        assert "Techno Events at Melkweg" in final_message.content
        assert "1970" in final_message.content
        assert "capacity" in final_message.content.lower()


class TestErrorHandlingE2E:
    """Test error handling in end-to-end scenarios."""
    
    @patch('local_pulse.agent.graphs.event_discovery.ChatOpenAI')
    def test_llm_failure_handling(self, mock_llm_class):
        """Test handling when LLM fails."""
        # Setup LLM to fail
        mock_llm_class.side_effect = Exception("OpenAI API error")
        
        # Try to execute
        from local_pulse.agent.graphs.event_discovery import call_agent_brain
        
        state = {
            "input": "Find events",
            "messages": [],
            "intermediate_steps": []
        }
        
        result = call_agent_brain(state)
        
        # Should handle error gracefully
        assert result["error"] == "OpenAI API error"
        assert result["next_action"] == "end"
        assert "error" in result["output"].lower()
    
    def test_tool_failure_handling(self):
        """Test handling when a tool fails - simplified."""
        # Test tool error handling directly
        from local_pulse.agent.graphs.event_discovery import execute_tools
        
        # Create a state with an invalid tool name
        state = {
            "tool_call": {
                "tool_name": "invalid_tool",
                "tool_input": {"query": "test"}
            },
            "intermediate_steps": []
        }
        
        result = execute_tools(state)
        
        # Should capture error
        assert "error" in result
        assert "Unknown tool" in result["error"]


# Test markers for pytest
pytestmark = [
    pytest.mark.e2e,
    pytest.mark.mock_llm
]
