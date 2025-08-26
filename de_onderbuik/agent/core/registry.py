"""
Central registry system for agent lifecycle management and discovery.

This module provides the AgentRegistry class that manages agent registration,
discovery, health monitoring, and provides mechanisms for finding the best
agent for a given capability.
"""

import asyncio
import logging
from de_onderbuik.utils.logging_config import get_logger
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Any

from de_onderbuik.agent.core.base_agent import BaseAgent
from de_onderbuik.agent.core.protocols import AgentTask, TaskStatus
from de_onderbuik.agent.core.exceptions import ValidationError

logger = get_logger(__name__)


class AgentRegistry:
    """
    Central registry for agent discovery, management, and health monitoring.
    
    This class provides thread-safe operations for registering agents,
    discovering agents by capability, and monitoring agent health status.
    """
    
    def __init__(self):
        """Initialize the agent registry."""
        self._agents: Dict[str, BaseAgent] = {}
        self._capabilities_index: Dict[str, Set[str]] = {}
        self._health_status: Dict[str, Dict[str, Any]] = {}
        self._registration_order: List[str] = []
        self._lock = asyncio.Lock()
    
    async def register_agent(self, agent: BaseAgent, validate: bool = True) -> None:
        """
        Register an agent with optional validation.
        
        Args:
            agent: The agent to register
            validate: Whether to validate the agent before registration
            
        Raises:
            ValidationError: If agent is invalid or already registered
        """
        async with self._lock:
            if agent.agent_type in self._agents:
                raise ValidationError(
                    'registry', 'registration',
                    'agent_type',
                    f"Agent type '{agent.agent_type}' already registered"
                )
            
            if validate:
                await self._validate_agent(agent)
            
            # Register the agent
            self._agents[agent.agent_type] = agent
            self._registration_order.append(agent.agent_type)
            
            # Index capabilities
            for capability in agent.capabilities:
                if capability not in self._capabilities_index:
                    self._capabilities_index[capability] = set()
                self._capabilities_index[capability].add(agent.agent_type)
            
            # Initialize health status
            self._health_status[agent.agent_type] = {
                'registered_at': datetime.now(),
                'last_execution': None,
                'status': 'healthy',
                'error_count': 0,
                'success_count': 0,
                'consecutive_errors': 0,
                'avg_execution_time': 0.0,
                'last_error': None
            }
            
            logger.info(f"Registered agent: {agent.agent_type} with capabilities: {agent.capabilities}")
    
    async def unregister_agent(self, agent_type: str) -> None:
        """
        Remove an agent from the registry.
        
        Args:
            agent_type: The type of agent to unregister
            
        Raises:
            ValidationError: If agent type is not found
        """
        async with self._lock:
            if agent_type not in self._agents:
                raise ValidationError(
                    'registry', 'unregistration',
                    'agent_type',
                    f"Agent type '{agent_type}' not found"
                )
            
            agent = self._agents[agent_type]
            
            # Remove from capabilities index
            for capability in agent.capabilities:
                if capability in self._capabilities_index:
                    self._capabilities_index[capability].discard(agent_type)
                    if not self._capabilities_index[capability]:
                        del self._capabilities_index[capability]
            
            # Remove agent
            del self._agents[agent_type]
            del self._health_status[agent_type]
            self._registration_order.remove(agent_type)
            
            logger.info(f"Unregistered agent: {agent_type}")
    
    def get_agent_by_type(self, agent_type: str) -> Optional[BaseAgent]:
        """
        Retrieve agent by type.
        
        Args:
            agent_type: The type of agent to retrieve
            
        Returns:
            The agent instance or None if not found
        """
        return self._agents.get(agent_type)
    
    def get_agents_by_capability(self, capability: str) -> List[BaseAgent]:
        """
        Find all healthy agents with a specific capability.
        
        Args:
            capability: The capability to search for
            
        Returns:
            List of healthy agents that support the capability
        """
        agent_types = self._capabilities_index.get(capability, set())
        agents = []
        
        for agent_type in agent_types:
            agent = self._agents.get(agent_type)
            if agent and self._is_agent_healthy(agent_type):
                agents.append(agent)
        
        return agents
    
    def get_best_agent_for_capability(self, capability: str) -> Optional[BaseAgent]:
        """
        Get the healthiest agent for a capability based on success rate.
        
        Args:
            capability: The capability to find an agent for
            
        Returns:
            The best agent for the capability or None if no healthy agents found
        """
        agents = self.get_agents_by_capability(capability)
        if not agents:
            return None
        
        # Sort by success rate and execution time
        def agent_score(agent):
            health = self._health_status[agent.agent_type]
            total = health['success_count'] + health['error_count']
            if total == 0:
                return 0.5  # New agents get neutral score
            success_rate = health['success_count'] / total
            
            # Factor in execution time (lower is better)
            avg_time = health.get('avg_execution_time', 0)
            time_penalty = min(avg_time / 10000, 0.2)  # Max 20% penalty for slow agents
            
            return success_rate - time_penalty
        
        return max(agents, key=agent_score)
    
    def get_all_capabilities(self) -> Dict[str, List[str]]:
        """
        Get all capabilities mapped to agent types that provide them.
        
        Returns:
            Dictionary mapping capabilities to lists of agent types
        """
        capability_map = {}
        for capability, agent_types in self._capabilities_index.items():
            capability_map[capability] = list(agent_types)
        return capability_map
    
    def get_agent_metadata(self, agent_type: str) -> Optional[Dict[str, Any]]:
        """
        Get comprehensive metadata about an agent for planning purposes.
        
        Args:
            agent_type: The type of agent to get metadata for
            
        Returns:
            Dictionary containing agent metadata or None if not found
        """
        if agent_type not in self._agents:
            return None
            
        agent = self._agents[agent_type]
        health = self._health_status[agent_type]
        
        return {
            'agent_type': agent.agent_type,
            'agent_id': agent.agent_id,
            'capabilities': agent.capabilities,
            'max_context_tokens': agent.max_context_tokens,
            'health_status': health['status'],
            'success_rate': self._calculate_success_rate(agent_type),
            'avg_execution_time': health.get('avg_execution_time', 0),
            'last_execution': health.get('last_execution'),
            'registered_at': health['registered_at'],
            'error_count': health['error_count'],
            'success_count': health['success_count'],
            'consecutive_errors': health['consecutive_errors']
        }
    
    def _calculate_success_rate(self, agent_type: str) -> float:
        """
        Calculate success rate for an agent.
        
        Args:
            agent_type: The type of agent to calculate success rate for
            
        Returns:
            Success rate as a float between 0 and 1
        """
        health = self._health_status.get(agent_type, {})
        total = health.get('success_count', 0) + health.get('error_count', 0)
        if total == 0:
            return 0.5  # New agents get neutral score
        return health.get('success_count', 0) / total
    
    def get_all_agents(self) -> Dict[str, BaseAgent]:
        """
        Get all registered agents.
        
        Returns:
            Dictionary mapping agent types to agent instances
        """
        return self._agents.copy()
    
    def get_capabilities(self) -> List[str]:
        """
        Get all available capabilities.
        
        Returns:
            List of all capabilities provided by registered agents
        """
        return list(self._capabilities_index.keys())
    
    def get_health_report(self) -> Dict[str, Dict[str, Any]]:
        """
        Get health status of all agents.
        
        Returns:
            Dictionary mapping agent types to their health status
        """
        return self._health_status.copy()
    
    def get_registration_order(self) -> List[str]:
        """
        Get the order in which agents were registered.
        
        Returns:
            List of agent types in registration order
        """
        return self._registration_order.copy()
    
    async def update_agent_health(self, agent_type: str, success: bool, 
                                 execution_time_ms: float = 0.0,
                                 error_message: Optional[str] = None) -> None:
        """
        Update agent health metrics after execution.
        
        Args:
            agent_type: The type of agent to update
            success: Whether the execution was successful
            execution_time_ms: Execution time in milliseconds
            error_message: Optional error message if execution failed
        """
        if agent_type not in self._health_status:
            return
        
        health = self._health_status[agent_type]
        health['last_execution'] = datetime.now()
        
        # Update execution time average
        if execution_time_ms > 0:
            current_avg = health.get('avg_execution_time', 0.0)
            total_executions = health['success_count'] + health['error_count']
            if total_executions > 0:
                health['avg_execution_time'] = (
                    (current_avg * total_executions + execution_time_ms) / (total_executions + 1)
                )
            else:
                health['avg_execution_time'] = execution_time_ms
        
        if success:
            health['success_count'] += 1
            health['consecutive_errors'] = 0  # Reset consecutive errors
            health['status'] = 'healthy'
        else:
            health['error_count'] += 1
            health['consecutive_errors'] += 1
            
            # Mark as unhealthy after 3 consecutive errors
            if health['consecutive_errors'] >= 3:
                health['status'] = 'unhealthy'
                logger.warning(f"Agent {agent_type} marked unhealthy after {health['consecutive_errors']} consecutive errors")
            
            if error_message:
                health['last_error'] = error_message
                health['last_error_time'] = datetime.now()
    
    def _is_agent_healthy(self, agent_type: str) -> bool:
        """
        Check if an agent is healthy.
        
        Args:
            agent_type: The type of agent to check
            
        Returns:
            True if the agent is healthy, False otherwise
        """
        health = self._health_status.get(agent_type, {})
        return health.get('status') == 'healthy'
    
    async def _validate_agent(self, agent: BaseAgent) -> None:
        """
        Validate agent implementation.
        
        Args:
            agent: The agent to validate
            
        Raises:
            ValidationError: If agent validation fails
        """
        # Check required properties
        if not agent.agent_type:
            raise ValidationError(
                'registry', 'validation',
                'agent_type',
                "Agent must have a non-empty agent_type"
            )
        
        if not agent.capabilities:
            raise ValidationError(
                'registry', 'validation',
                'capabilities',
                f"Agent {agent.agent_type} must have at least one capability"
            )
        
        if agent.max_context_tokens <= 0:
            raise ValidationError(
                'registry', 'validation',
                'max_context_tokens',
                f"Agent {agent.agent_type} must have positive max_context_tokens"
            )
        
        # Test with a dummy task
        test_task = AgentTask(
            task_id='test_validation',
            capability=agent.capabilities[0],
            payload={'test': True}
        )
        
        if not agent.validate_task(test_task):
            raise ValidationError(
                'registry', 'validation',
                'task_validation',
                f"Agent {agent.agent_type} failed to validate its own capability"
            )
    
    def get_agent_count(self) -> int:
        """
        Get the total number of registered agents.
        
        Returns:
            Number of registered agents
        """
        return len(self._agents)
    
    def get_healthy_agent_count(self) -> int:
        """
        Get the number of healthy agents.
        
        Returns:
            Number of healthy agents
        """
        return sum(1 for agent_type in self._agents.keys() 
                  if self._is_agent_healthy(agent_type))
    
    def get_capability_coverage(self) -> Dict[str, int]:
        """
        Get the number of agents providing each capability.
        
        Returns:
            Dictionary mapping capabilities to agent counts
        """
        coverage = {}
        for capability, agent_types in self._capabilities_index.items():
            healthy_count = sum(1 for agent_type in agent_types 
                              if self._is_agent_healthy(agent_type))
            coverage[capability] = healthy_count
        return coverage
    
    async def mark_agent_unhealthy(self, agent_type: str, reason: str) -> None:
        """
        Manually mark an agent as unhealthy.
        
        Args:
            agent_type: The type of agent to mark unhealthy
            reason: Reason for marking the agent unhealthy
        """
        if agent_type in self._health_status:
            health = self._health_status[agent_type]
            health['status'] = 'unhealthy'
            health['last_error'] = reason
            health['last_error_time'] = datetime.now()
            logger.warning(f"Agent {agent_type} manually marked unhealthy: {reason}")
    
    async def mark_agent_healthy(self, agent_type: str) -> None:
        """
        Manually mark an agent as healthy (reset error counts).
        
        Args:
            agent_type: The type of agent to mark healthy
        """
        if agent_type in self._health_status:
            health = self._health_status[agent_type]
            health['status'] = 'healthy'
            health['consecutive_errors'] = 0
            health['last_error'] = None
            logger.info(f"Agent {agent_type} manually marked healthy")
