"""
Base state definitions for Local Pulse agents.

This module defines the core state structure that all agents use to manage
their execution context and reasoning process.
"""

from typing import TypedDict, List, Dict, Any, Optional, Annotated, Sequence
from langchain_core.messages import BaseMessage
from langchain_core.pydantic_v1 import BaseModel, Field
import operator


class AgentState(TypedDict):
    """
    Base state for all Local Pulse agents.
    
    This state is passed between nodes in the graph and contains all the
    information needed for the agent to reason and make decisions.
    """
    # User input
    input: str
    
    # Conversation history
    messages: Annotated[Sequence[BaseMessage], operator.add]
    
    # Intermediate reasoning steps
    intermediate_steps: List[Dict[str, Any]]
    
    # Final output
    output: Optional[str]
    
    # Error tracking
    error: Optional[str]
    
    # Metadata
    metadata: Dict[str, Any]


class ToolCall(BaseModel):
    """Represents a tool call decision by the agent."""
    tool_name: str = Field(description="Name of the tool to call")
    tool_input: Dict[str, Any] = Field(description="Input arguments for the tool")
    reasoning: str = Field(description="Agent's reasoning for using this tool")


class ToolResult(BaseModel):
    """Represents the result of a tool execution."""
    tool_name: str = Field(description="Name of the tool that was called")
    success: bool = Field(description="Whether the tool executed successfully")
    result: Any = Field(description="The tool's output")
    error: Optional[str] = Field(default=None, description="Error message if tool failed")
