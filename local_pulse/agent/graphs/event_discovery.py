"""
Event Discovery Agent Graph

This graph implements an agent that can dynamically discover and provide information
about events based on user queries. It can search the database, analyze posters,
and enrich event data as needed.
"""

from typing import Dict, Any, List, Literal
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolExecutor, ToolInvocation

from .base import AgentState
from ..tools import (
    search_events_tool,
    analyze_poster_tool,
    parse_query_tool,
    web_search_tool,
)
from ...utils.logger import get_logger

logger = get_logger()


# Define specialized state for event discovery
class EventDiscoveryState(AgentState):
    """State specific to event discovery agent."""
    events_found: List[Dict[str, Any]]
    query_filters: Dict[str, Any]
    needs_enrichment: bool


def create_agent_prompt() -> str:
    """Create the system prompt for the event discovery agent."""
    return """You are an intelligent event discovery assistant for Local Pulse.
Your goal is to help users find events in Amsterdam by using the available tools.

Available tools:
1. search_events - Search the event database
2. parse_query - Parse natural language into search filters  
3. web_search - Search the web for additional information
4. analyze_poster - Extract event data from poster images

Guidelines:
- Always start by parsing the user's query to understand their intent
- Search the database first before using web search
- If users mention a poster or image, use the analyze_poster tool
- Provide concise, helpful responses with relevant event details
- If no events are found, suggest alternatives or use web search

Be conversational and helpful in your responses."""


def call_agent_brain(state: EventDiscoveryState) -> Dict[str, Any]:
    """
    The agent's brain - decides what action to take next.
    
    This node uses an LLM to analyze the current state and decide whether to:
    - Use a tool to gather more information
    - Provide a final response to the user
    - Handle errors gracefully
    """
    logger.info("🧠 Agent brain: Analyzing state and deciding next action")
    
    try:
        # Initialize the LLM (using OpenRouter or OpenAI)
        llm = ChatOpenAI(
            model="gpt-3.5-turbo",  # Can be configured
            temperature=0.7,
            base_url=os.getenv("OPENROUTER_BASE_URL", "https://api.openai.com/v1"),
            api_key=os.getenv("OPENROUTER_API_KEY", os.getenv("OPENAI_API_KEY"))
        )
        
        # Prepare messages for the LLM
        messages = [
            SystemMessage(content=create_agent_prompt()),
            HumanMessage(content=state["input"])
        ]
        
        # Add conversation history
        messages.extend(state.get("messages", []))
        
        # Add information about intermediate steps
        if state.get("intermediate_steps"):
            steps_summary = "\n".join([
                f"- Used {step['tool']}: {step.get('result', 'No result')}"
                for step in state["intermediate_steps"]
            ])
            messages.append(SystemMessage(
                content=f"Previous actions taken:\n{steps_summary}"
            ))
        
        # Get LLM response
        response = llm.invoke(messages)
        
        # Parse response to determine next action
        if "TOOL:" in response.content:
            # Agent wants to use a tool
            tool_decision = _parse_tool_decision(response.content, state)
            return {
                "messages": [response],
                "next_action": "use_tool",
                "tool_call": tool_decision
            }
        else:
            # Agent has final answer
            return {
                "messages": [response],
                "output": response.content,
                "next_action": "end"
            }
            
    except Exception as e:
        logger.error(f"Error in agent brain: {e}")
        return {
            "error": str(e),
            "output": "I encountered an error while processing your request. Please try again.",
            "next_action": "end"
        }


def execute_tools(state: EventDiscoveryState) -> Dict[str, Any]:
    """
    Execute the tool chosen by the agent brain.
    
    This node runs the actual tool and returns the results to be
    added to the agent's state for the next reasoning iteration.
    """
    logger.info("🔧 Executing tool")
    
    tool_call = state.get("tool_call")
    if not tool_call:
        return {"error": "No tool specified"}
    
    try:
        # Map tool names to actual tool functions
        tools = {
            "search_events": search_events_tool,
            "parse_query": parse_query_tool,
            "web_search": web_search_tool,
            "analyze_poster": analyze_poster_tool,
        }
        
        tool_name = tool_call.get("tool_name")
        tool_input = tool_call.get("tool_input", {})
        
        if tool_name not in tools:
            return {"error": f"Unknown tool: {tool_name}"}
        
        # Execute the tool
        tool_func = tools[tool_name]
        result = tool_func.invoke(tool_input)
        
        # Update state with tool results
        intermediate_step = {
            "tool": tool_name,
            "input": tool_input,
            "result": result
        }
        
        new_steps = state.get("intermediate_steps", []) + [intermediate_step]
        
        # Special handling for search_events results
        if tool_name == "search_events" and result.get("success"):
            return {
                "intermediate_steps": new_steps,
                "events_found": result.get("events", []),
                "messages": [AIMessage(content=f"Found {len(result.get('events', []))} events")]
            }
        
        return {
            "intermediate_steps": new_steps,
            "messages": [AIMessage(content=f"Tool {tool_name} completed")]
        }
        
    except Exception as e:
        logger.error(f"Error executing tool: {e}")
        return {
            "error": str(e),
            "intermediate_steps": state.get("intermediate_steps", []) + [{
                "tool": tool_call.get("tool_name"),
                "error": str(e)
            }]
        }


def should_continue(state: EventDiscoveryState) -> Literal["tools", "end"]:
    """
    Decide whether to continue with more tool calls or end.
    
    This is a conditional edge function that routes the graph based on
    the agent's decision in the brain node.
    """
    next_action = state.get("next_action")
    
    if next_action == "use_tool":
        return "tools"
    else:
        return "end"


def _parse_tool_decision(llm_response: str, state: EventDiscoveryState) -> Dict[str, Any]:
    """
    Parse the LLM's response to extract tool call information.
    
    This is a simple parser - in production, you'd use more sophisticated
    parsing or structured output from the LLM.
    """
    # Simple parsing logic - can be enhanced
    if "search_events" in llm_response.lower():
        # Extract query from response
        import re
        match = re.search(r'"([^"]+)"', llm_response)
        query = match.group(1) if match else "events"
        return {
            "tool_name": "search_events",
            "tool_input": {"query": query}
        }
    elif "parse_query" in llm_response.lower():
        # Extract query
        import re
        match = re.search(r'"([^"]+)"', llm_response)
        query = match.group(1) if match else state.get("input", "")
        return {
            "tool_name": "parse_query",
            "tool_input": {"query": query}
        }
    elif "web_search" in llm_response.lower():
        # Extract search query
        import re
        match = re.search(r'"([^"]+)"', llm_response)
        query = match.group(1) if match else "Amsterdam events"
        return {
            "tool_name": "web_search",
            "tool_input": {"query": query}
        }
    else:
        # Default to search
        return {
            "tool_name": "search_events",
            "tool_input": {"query": state.get("input", "")}
        }


# Build the event discovery graph
def build_event_discovery_graph() -> StateGraph:
    """
    Build and compile the event discovery agent graph.
    
    This creates the complete state machine with nodes and edges that
    define how the agent reasons about event discovery tasks.
    """
    logger.info("📊 Building event discovery graph")
    
    # Create the graph with the custom state
    graph = StateGraph(EventDiscoveryState)
    
    # Add nodes
    graph.add_node("agent_brain", call_agent_brain)
    graph.add_node("tools", execute_tools)
    
    # Set entry point
    graph.set_entry_point("agent_brain")
    
    # Add conditional edges
    graph.add_conditional_edges(
        "agent_brain",
        should_continue,
        {
            "tools": "tools",
            "end": END
        }
    )
    
    # Add edge from tools back to brain for reasoning loop
    graph.add_edge("tools", "agent_brain")
    
    # Compile the graph
    return graph.compile()


# Create the compiled graph instance
event_discovery_graph = build_event_discovery_graph()


# Add missing import
import os
