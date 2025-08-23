"""
Research Agent Graph

This graph implements a more advanced agent that can perform complex research tasks,
combining multiple tools to answer sophisticated queries about events, venues, and artists.
"""

import os
from typing import Dict, Any, List, Literal, Optional
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolExecutor, ToolInvocation

from .base import AgentState
from ..tools import (
    search_events_tool,
    analyze_poster_tool,
    enrich_event_tool,
    parse_query_tool,
    web_search_tool,
)
from ...utils.logger import get_logger

logger = get_logger()


class ResearchAgentState(AgentState):
    """State specific to research agent with enhanced tracking."""
    research_topic: str
    research_findings: List[Dict[str, Any]]
    venues_researched: List[str]
    artists_researched: List[str]
    synthesis_complete: bool


def create_research_prompt() -> str:
    """Create the system prompt for the research agent."""
    return """You are an advanced research assistant for Local Pulse, specializing in comprehensive event research.
Your goal is to provide detailed, well-researched answers about events, venues, and artists in Amsterdam.

Available tools:
1. search_events - Search the event database for events
2. parse_query - Parse natural language queries into structured filters
3. enrich_event - Get detailed information about specific events
4. web_search - Search the web for current information
5. analyze_poster - Extract event data from poster images

Research Strategy:
1. Parse the user's query to understand the research topic
2. Search the database for relevant events
3. Enrich promising events with venue and artist details
4. Use web search to fill any information gaps
5. Synthesize findings into a comprehensive response

Guidelines:
- Be thorough but efficient - don't make unnecessary tool calls
- Prioritize database information, supplement with web search
- Provide context and explanations for your findings
- If researching venues or artists, gather comprehensive details
- Always cite your sources (database vs web)

Your responses should be informative, well-structured, and actionable."""


class ResearchAgent:
    """
    The research agent implementation with tool binding and structured reasoning.
    """
    
    def __init__(self):
        """Initialize the research agent with LLM and tools."""
        self.llm = self._create_llm()
        self.tools = self._get_tools()
        # Note: bind_tools is not available in older versions of langchain-openai
        # We'll handle tool calls manually in the reason method
        self.llm_with_tools = self.llm
        
    def _create_llm(self) -> ChatOpenAI:
        """Create the LLM instance for the agent."""
        return ChatOpenAI(
            model=os.getenv("AGENT_MODEL", "gpt-3.5-turbo"),
            temperature=0.3,  # Lower temperature for research tasks
            base_url=os.getenv("OPENROUTER_BASE_URL", "https://api.openai.com/v1"),
            api_key=os.getenv("OPENROUTER_API_KEY", os.getenv("OPENAI_API_KEY"))
        )
    
    def _get_tools(self) -> List:
        """Get the list of available tools."""
        return [
            search_events_tool,
            parse_query_tool,
            enrich_event_tool,
            web_search_tool,
            analyze_poster_tool,
        ]
    
    def reason(self, state: ResearchAgentState) -> Dict[str, Any]:
        """
        Main reasoning function for the research agent.
        
        Analyzes the current state and decides on the next action.
        """
        logger.info("🔬 Research agent: Analyzing state and planning next action")
        
        try:
            # Build the prompt with current context
            messages = self._build_messages(state)
            
            # Get LLM response with potential tool calls
            response = self.llm_with_tools.invoke(messages)
            
            # Update state with new message
            new_messages = list(state.get("messages", []))
            new_messages.append(response)
            
            return {
                "messages": new_messages,
            }
            
        except Exception as e:
            logger.error(f"Error in research agent reasoning: {e}")
            error_msg = f"Research error: {str(e)}"
            return {
                "messages": [AIMessage(content=error_msg)],
                "error": error_msg,
            }
    
    def _build_messages(self, state: ResearchAgentState) -> List[BaseMessage]:
        """Build the message history for the LLM."""
        messages = [
            SystemMessage(content=create_research_prompt()),
            HumanMessage(content=state["input"])
        ]
        
        # Add existing messages
        messages.extend(state.get("messages", []))
        
        # Add research context if available
        if state.get("research_findings"):
            findings_summary = self._summarize_findings(state["research_findings"])
            messages.append(SystemMessage(
                content=f"Research findings so far:\n{findings_summary}"
            ))
        
        return messages
    
    def _summarize_findings(self, findings: List[Dict[str, Any]]) -> str:
        """Summarize research findings for context."""
        summary_parts = []
        for finding in findings[-5:]:  # Last 5 findings
            if "tool" in finding:
                summary_parts.append(
                    f"- {finding['tool']}: {finding.get('summary', 'Completed')}"
                )
        return "\n".join(summary_parts)


# Create research agent instance lazily
_research_agent = None

def get_research_agent():
    """Get or create the research agent instance."""
    global _research_agent
    if _research_agent is None:
        _research_agent = ResearchAgent()
    return _research_agent


def agent_node(state: ResearchAgentState) -> Dict[str, Any]:
    """
    The main agent node that performs reasoning.
    
    This node is called repeatedly in the graph to make decisions.
    """
    return get_research_agent().reason(state)


def tool_node(state: ResearchAgentState) -> Dict[str, Any]:
    """
    Execute tools based on the agent's decisions.
    
    This node runs the tools that the agent has decided to use.
    """
    logger.info("🛠️ Executing research tools")
    
    messages = state.get("messages", [])
    last_message = messages[-1] if messages else None
    
    if not last_message or not hasattr(last_message, "tool_calls"):
        return {"error": "No tool calls found"}
    
    # Create tool executor
    tool_executor = ToolExecutor(get_research_agent().tools)
    
    # Execute each tool call
    tool_results = []
    for tool_call in last_message.tool_calls:
        logger.info(f"Executing tool: {tool_call['name']}")
        
        # Create tool invocation
        invocation = ToolInvocation(
            tool=tool_call["name"],
            tool_input=tool_call["args"]
        )
        
        # Execute tool
        try:
            result = tool_executor.invoke(invocation)
            tool_results.append({
                "tool": tool_call["name"],
                "input": tool_call["args"],
                "result": result
            })
            
            # Track specific research progress
            if tool_call["name"] == "enrich_event" and result.get("success"):
                # Track enriched venues and artists
                venue_info = result.get("enriched_venue")
                if venue_info:
                    venues = state.get("venues_researched", [])
                    venues.append(venue_info.get("name", "Unknown"))
                    
                artists_info = result.get("enriched_artists", [])
                artists = state.get("artists_researched", [])
                for artist in artists_info:
                    artists.append(artist.get("name", "Unknown"))
                    
        except Exception as e:
            logger.error(f"Tool execution error: {e}")
            tool_results.append({
                "tool": tool_call["name"],
                "error": str(e)
            })
    
    # Create tool response message
    tool_message = AIMessage(
        content=f"Executed {len(tool_results)} tools",
        tool_results=tool_results
    )
    
    # Update state
    new_messages = list(state.get("messages", []))
    new_messages.append(tool_message)
    
    new_findings = list(state.get("research_findings", []))
    new_findings.extend(tool_results)
    
    return {
        "messages": new_messages,
        "research_findings": new_findings,
        "intermediate_steps": state.get("intermediate_steps", []) + tool_results
    }


def should_continue(state: ResearchAgentState) -> Literal["tools", "end"]:
    """
    Determine whether to continue research or provide final answer.
    
    This function checks if the agent has made tool calls or has a final response.
    """
    messages = state.get("messages", [])
    if not messages:
        return "end"
    
    last_message = messages[-1]
    
    # Check if last message has tool calls
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "tools"
    
    # Check if we've done enough research (prevent infinite loops)
    steps = state.get("intermediate_steps", [])
    if len(steps) > 10:  # Maximum 10 tool calls
        logger.warning("Maximum research steps reached")
        return "end"
    
    # Check for explicit completion signals
    if isinstance(last_message, AIMessage):
        content = last_message.content.lower()
        if any(phrase in content for phrase in ["final answer:", "in conclusion", "to summarize"]):
            return "end"
    
    return "end"


def synthesize_response(state: ResearchAgentState) -> Dict[str, Any]:
    """
    Synthesize all research findings into a final response.
    
    This node creates a comprehensive answer based on all gathered information.
    """
    logger.info("📝 Synthesizing research findings")
    
    # Get the last AI message as the potential final response
    messages = state.get("messages", [])
    final_response = None
    
    for message in reversed(messages):
        if isinstance(message, AIMessage) and not hasattr(message, "tool_calls"):
            final_response = message.content
            break
    
    if not final_response:
        # Create a summary if no final response exists
        findings = state.get("research_findings", [])
        if findings:
            summary_parts = ["Based on my research:"]
            for finding in findings:
                if finding.get("result") and finding["result"].get("success"):
                    tool_name = finding["tool"]
                    if tool_name == "search_events":
                        events = finding["result"].get("events", [])
                        summary_parts.append(f"- Found {len(events)} relevant events")
                    elif tool_name == "enrich_event":
                        summary_parts.append("- Gathered detailed venue and artist information")
                    elif tool_name == "web_search":
                        summary_parts.append("- Found additional web information")
            final_response = "\n".join(summary_parts)
        else:
            final_response = "I couldn't find specific information about your query."
    
    return {
        "output": final_response,
        "synthesis_complete": True
    }


def build_research_agent_graph() -> StateGraph:
    """
    Build and compile the research agent graph.
    
    This creates a sophisticated graph for complex research tasks.
    """
    logger.info("🔬 Building research agent graph")
    
    # Create the graph
    graph = StateGraph(ResearchAgentState)
    
    # Add nodes
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)
    graph.add_node("synthesize", synthesize_response)
    
    # Set entry point
    graph.set_entry_point("agent")
    
    # Add conditional edges
    graph.add_conditional_edges(
        "agent",
        should_continue,
        {
            "tools": "tools",
            "end": "synthesize"
        }
    )
    
    # Tools loop back to agent
    graph.add_edge("tools", "agent")
    
    # Synthesize leads to end
    graph.add_edge("synthesize", END)
    
    # Compile the graph
    return graph.compile()


# Create the compiled research agent graph
research_agent_graph = build_research_agent_graph()
