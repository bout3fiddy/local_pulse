"""
Unit tests for the AgentRegistry class.

Tests agent registration, discovery, health monitoring, and concurrent operations
to ensure the registry works correctly in all scenarios.
"""

import asyncio
import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, AsyncMock, patch

from de_onderbuik.agent.core.registry import AgentRegistry
from de_onderbuik.agent.core.base_agent import BaseAgent
from de_onderbuik.agent.core.protocols import AgentTask
from de_onderbuik.agent.core.exceptions import ValidationError


@pytest.fixture
def registry():
    """Create a fresh AgentRegistry for each test."""
    return AgentRegistry()


@pytest.fixture
def mock_agent():
    """Create a mock agent for testing."""
    agent = Mock(spec=BaseAgent)
    agent.agent_type = 'test_agent'
    agent.agent_id = 'test_agent_12345678'
    agent.capabilities = ['test_capability']
    agent.max_context_tokens = 500
    agent.validate_task = Mock(return_value=True)
    return agent


@pytest.fixture
def mock_agent_2():
    """Create a second mock agent for testing."""
    agent = Mock(spec=BaseAgent)
    agent.agent_type = 'test_agent_2'
    agent.agent_id = 'test_agent_2_87654321'
    agent.capabilities = ['test_capability_2', 'shared_capability']
    agent.max_context_tokens = 1000
    agent.validate_task = Mock(return_value=True)
    return agent


class TestAgentRegistration:
    """Test agent registration functionality."""
    
    @pytest.mark.asyncio
    async def test_register_agent_success(self, registry, mock_agent):
        """Test successful agent registration."""
        await registry.register_agent(mock_agent)
        
        # Verify agent is registered
        assert registry.get_agent_by_type('test_agent') == mock_agent
        assert registry.get_agent_count() == 1
        assert 'test_agent' in registry.get_registration_order()
        
        # Verify capabilities are indexed
        agents = registry.get_agents_by_capability('test_capability')
        assert mock_agent in agents
        assert 'test_capability' in registry.get_capabilities()
        
        # Verify health status is initialized
        health = registry.get_health_report()
        assert 'test_agent' in health
        assert health['test_agent']['status'] == 'healthy'
        assert health['test_agent']['success_count'] == 0
        assert health['test_agent']['error_count'] == 0
    
    @pytest.mark.asyncio
    async def test_register_agent_without_validation(self, registry):
        """Test registering agent without validation."""
        # Create an invalid agent
        invalid_agent = Mock(spec=BaseAgent)
        invalid_agent.agent_type = 'invalid_agent'
        invalid_agent.capabilities = []  # Invalid: no capabilities
        invalid_agent.max_context_tokens = 500
        
        # Should succeed without validation
        await registry.register_agent(invalid_agent, validate=False)
        assert registry.get_agent_by_type('invalid_agent') == invalid_agent
    
    @pytest.mark.asyncio
    async def test_duplicate_registration_fails(self, registry, mock_agent):
        """Test that duplicate agent registration fails."""
        await registry.register_agent(mock_agent)
        
        # Try to register the same agent type again
        duplicate_agent = Mock(spec=BaseAgent)
        duplicate_agent.agent_type = 'test_agent'  # Same type
        duplicate_agent.capabilities = ['other_capability']
        duplicate_agent.max_context_tokens = 500
        duplicate_agent.validate_task = Mock(return_value=True)
        
        with pytest.raises(ValidationError, match="already registered"):
            await registry.register_agent(duplicate_agent)
    
    @pytest.mark.asyncio
    async def test_register_multiple_agents(self, registry, mock_agent, mock_agent_2):
        """Test registering multiple agents."""
        await registry.register_agent(mock_agent)
        await registry.register_agent(mock_agent_2)
        
        assert registry.get_agent_count() == 2
        assert registry.get_agent_by_type('test_agent') == mock_agent
        assert registry.get_agent_by_type('test_agent_2') == mock_agent_2
        
        # Check registration order
        order = registry.get_registration_order()
        assert order == ['test_agent', 'test_agent_2']


class TestAgentUnregistration:
    """Test agent unregistration functionality."""
    
    @pytest.mark.asyncio
    async def test_unregister_agent_success(self, registry, mock_agent):
        """Test successful agent unregistration."""
        await registry.register_agent(mock_agent)
        assert registry.get_agent_count() == 1
        
        await registry.unregister_agent('test_agent')
        
        # Verify agent is removed
        assert registry.get_agent_by_type('test_agent') is None
        assert registry.get_agent_count() == 0
        assert 'test_agent' not in registry.get_registration_order()
        
        # Verify capabilities are cleaned up
        agents = registry.get_agents_by_capability('test_capability')
        assert len(agents) == 0
        assert 'test_capability' not in registry.get_capabilities()
        
        # Verify health status is removed
        health = registry.get_health_report()
        assert 'test_agent' not in health
    
    @pytest.mark.asyncio
    async def test_unregister_nonexistent_agent_fails(self, registry):
        """Test that unregistering non-existent agent fails."""
        with pytest.raises(ValidationError, match="not found"):
            await registry.unregister_agent('nonexistent_agent')
    
    @pytest.mark.asyncio
    async def test_unregister_with_shared_capabilities(self, registry, mock_agent, mock_agent_2):
        """Test unregistering agent when capabilities are shared."""
        # Both agents have 'shared_capability'
        mock_agent.capabilities = ['test_capability', 'shared_capability']
        
        await registry.register_agent(mock_agent)
        await registry.register_agent(mock_agent_2)
        
        # Verify both agents provide shared capability
        agents = registry.get_agents_by_capability('shared_capability')
        assert len(agents) == 2
        
        # Unregister one agent
        await registry.unregister_agent('test_agent')
        
        # Shared capability should still be available from other agent
        agents = registry.get_agents_by_capability('shared_capability')
        assert len(agents) == 1
        assert mock_agent_2 in agents
        assert 'shared_capability' in registry.get_capabilities()


class TestAgentDiscovery:
    """Test agent discovery functionality."""
    
    @pytest.mark.asyncio
    async def test_get_agent_by_type(self, registry, mock_agent):
        """Test retrieving agent by type."""
        await registry.register_agent(mock_agent)
        
        agent = registry.get_agent_by_type('test_agent')
        assert agent == mock_agent
        
        # Test non-existent agent
        agent = registry.get_agent_by_type('nonexistent')
        assert agent is None
    
    @pytest.mark.asyncio
    async def test_get_agents_by_capability(self, registry, mock_agent, mock_agent_2):
        """Test finding agents by capability."""
        await registry.register_agent(mock_agent)
        await registry.register_agent(mock_agent_2)
        
        # Test single capability
        agents = registry.get_agents_by_capability('test_capability')
        assert len(agents) == 1
        assert mock_agent in agents
        
        # Test shared capability
        agents = registry.get_agents_by_capability('shared_capability')
        assert len(agents) == 1
        assert mock_agent_2 in agents
        
        # Test non-existent capability
        agents = registry.get_agents_by_capability('nonexistent')
        assert len(agents) == 0
    
    @pytest.mark.asyncio
    async def test_get_agents_by_capability_only_healthy(self, registry, mock_agent, mock_agent_2):
        """Test that only healthy agents are returned."""
        await registry.register_agent(mock_agent)
        await registry.register_agent(mock_agent_2)
        
        # Both agents have shared capability
        mock_agent.capabilities = ['shared_capability']
        mock_agent_2.capabilities = ['shared_capability']
        
        # Re-register with updated capabilities
        await registry.unregister_agent('test_agent')
        await registry.unregister_agent('test_agent_2')
        await registry.register_agent(mock_agent)
        await registry.register_agent(mock_agent_2)
        
        # Mark one agent as unhealthy
        await registry.mark_agent_unhealthy('test_agent', 'Test failure')
        
        # Only healthy agent should be returned
        agents = registry.get_agents_by_capability('shared_capability')
        assert len(agents) == 1
        assert mock_agent_2 in agents
        assert mock_agent not in agents
    
    @pytest.mark.asyncio
    async def test_get_all_capabilities(self, registry, mock_agent, mock_agent_2):
        """Test getting all capabilities mapping."""
        await registry.register_agent(mock_agent)
        await registry.register_agent(mock_agent_2)
        
        capabilities = registry.get_all_capabilities()
        
        assert 'test_capability' in capabilities
        assert 'test_capability_2' in capabilities
        assert 'shared_capability' in capabilities
        
        assert 'test_agent' in capabilities['test_capability']
        assert 'test_agent_2' in capabilities['test_capability_2']
        assert 'test_agent_2' in capabilities['shared_capability']
    
    @pytest.mark.asyncio
    async def test_get_all_agents(self, registry, mock_agent, mock_agent_2):
        """Test getting all registered agents."""
        await registry.register_agent(mock_agent)
        await registry.register_agent(mock_agent_2)
        
        all_agents = registry.get_all_agents()
        
        assert len(all_agents) == 2
        assert all_agents['test_agent'] == mock_agent
        assert all_agents['test_agent_2'] == mock_agent_2


class TestBestAgentSelection:
    """Test best agent selection algorithm."""
    
    @pytest.mark.asyncio
    async def test_get_best_agent_no_agents(self, registry):
        """Test best agent selection when no agents available."""
        best = registry.get_best_agent_for_capability('nonexistent')
        assert best is None
    
    @pytest.mark.asyncio
    async def test_get_best_agent_single_agent(self, registry, mock_agent):
        """Test best agent selection with single agent."""
        await registry.register_agent(mock_agent)
        
        best = registry.get_best_agent_for_capability('test_capability')
        assert best == mock_agent
    
    @pytest.mark.asyncio
    async def test_get_best_agent_by_success_rate(self, registry):
        """Test best agent selection based on success rate."""
        # Create two agents with same capability
        good_agent = Mock(spec=BaseAgent)
        good_agent.agent_type = 'good_agent'
        good_agent.capabilities = ['shared_capability']
        good_agent.max_context_tokens = 500
        good_agent.validate_task = Mock(return_value=True)
        
        bad_agent = Mock(spec=BaseAgent)
        bad_agent.agent_type = 'bad_agent'
        bad_agent.capabilities = ['shared_capability']
        bad_agent.max_context_tokens = 500
        bad_agent.validate_task = Mock(return_value=True)
        
        await registry.register_agent(good_agent)
        await registry.register_agent(bad_agent)
        
        # Simulate execution history
        for _ in range(10):
            await registry.update_agent_health('good_agent', success=True)
        for _ in range(5):
            await registry.update_agent_health('bad_agent', success=False)
        for _ in range(2):
            await registry.update_agent_health('bad_agent', success=True)
        
        best = registry.get_best_agent_for_capability('shared_capability')
        assert best == good_agent
    
    @pytest.mark.asyncio
    async def test_get_best_agent_considers_execution_time(self, registry):
        """Test that best agent selection considers execution time."""
        fast_agent = Mock(spec=BaseAgent)
        fast_agent.agent_type = 'fast_agent'
        fast_agent.capabilities = ['shared_capability']
        fast_agent.max_context_tokens = 500
        fast_agent.validate_task = Mock(return_value=True)
        
        slow_agent = Mock(spec=BaseAgent)
        slow_agent.agent_type = 'slow_agent'
        slow_agent.capabilities = ['shared_capability']
        slow_agent.max_context_tokens = 500
        slow_agent.validate_task = Mock(return_value=True)
        
        await registry.register_agent(fast_agent)
        await registry.register_agent(slow_agent)
        
        # Both have same success rate but different execution times
        for _ in range(5):
            await registry.update_agent_health('fast_agent', success=True, execution_time_ms=100)
            await registry.update_agent_health('slow_agent', success=True, execution_time_ms=5000)
        
        best = registry.get_best_agent_for_capability('shared_capability')
        assert best == fast_agent


class TestHealthMonitoring:
    """Test health monitoring functionality."""
    
    @pytest.mark.asyncio
    async def test_update_agent_health_success(self, registry, mock_agent):
        """Test updating agent health on success."""
        await registry.register_agent(mock_agent)
        
        await registry.update_agent_health('test_agent', success=True, execution_time_ms=150.0)
        
        health = registry.get_health_report()['test_agent']
        assert health['success_count'] == 1
        assert health['error_count'] == 0
        assert health['consecutive_errors'] == 0
        assert health['status'] == 'healthy'
        assert health['avg_execution_time'] == 150.0
        assert health['last_execution'] is not None
    
    @pytest.mark.asyncio
    async def test_update_agent_health_failure(self, registry, mock_agent):
        """Test updating agent health on failure."""
        await registry.register_agent(mock_agent)
        
        await registry.update_agent_health('test_agent', success=False, error_message="Test error")
        
        health = registry.get_health_report()['test_agent']
        assert health['success_count'] == 0
        assert health['error_count'] == 1
        assert health['consecutive_errors'] == 1
        assert health['status'] == 'healthy'  # Still healthy after 1 error
        assert health['last_error'] == "Test error"
    
    @pytest.mark.asyncio
    async def test_agent_becomes_unhealthy_after_consecutive_errors(self, registry, mock_agent):
        """Test that agent becomes unhealthy after 3 consecutive errors."""
        await registry.register_agent(mock_agent)
        
        # First two errors - should remain healthy
        await registry.update_agent_health('test_agent', success=False)
        await registry.update_agent_health('test_agent', success=False)
        
        health = registry.get_health_report()['test_agent']
        assert health['status'] == 'healthy'
        assert health['consecutive_errors'] == 2
        
        # Third consecutive error - should become unhealthy
        await registry.update_agent_health('test_agent', success=False)
        
        health = registry.get_health_report()['test_agent']
        assert health['status'] == 'unhealthy'
        assert health['consecutive_errors'] == 3
    
    @pytest.mark.asyncio
    async def test_consecutive_errors_reset_on_success(self, registry, mock_agent):
        """Test that consecutive errors are reset on success."""
        await registry.register_agent(mock_agent)
        
        # Two errors followed by success
        await registry.update_agent_health('test_agent', success=False)
        await registry.update_agent_health('test_agent', success=False)
        await registry.update_agent_health('test_agent', success=True)
        
        health = registry.get_health_report()['test_agent']
        assert health['status'] == 'healthy'
        assert health['consecutive_errors'] == 0
        assert health['success_count'] == 1
        assert health['error_count'] == 2
    
    @pytest.mark.asyncio
    async def test_execution_time_averaging(self, registry, mock_agent):
        """Test execution time averaging."""
        await registry.register_agent(mock_agent)
        
        # Multiple executions with different times
        await registry.update_agent_health('test_agent', success=True, execution_time_ms=100.0)
        await registry.update_agent_health('test_agent', success=True, execution_time_ms=200.0)
        await registry.update_agent_health('test_agent', success=True, execution_time_ms=300.0)
        
        health = registry.get_health_report()['test_agent']
        expected_avg = (100.0 + 200.0 + 300.0) / 3
        assert abs(health['avg_execution_time'] - expected_avg) < 0.01
    
    @pytest.mark.asyncio
    async def test_manual_health_management(self, registry, mock_agent):
        """Test manual health status management."""
        await registry.register_agent(mock_agent)
        
        # Mark as unhealthy
        await registry.mark_agent_unhealthy('test_agent', 'Manual intervention')
        
        health = registry.get_health_report()['test_agent']
        assert health['status'] == 'unhealthy'
        assert health['last_error'] == 'Manual intervention'
        
        # Mark as healthy
        await registry.mark_agent_healthy('test_agent')
        
        health = registry.get_health_report()['test_agent']
        assert health['status'] == 'healthy'
        assert health['consecutive_errors'] == 0
        assert health['last_error'] is None


class TestAgentValidation:
    """Test agent validation functionality."""
    
    @pytest.mark.asyncio
    async def test_validate_agent_empty_type(self, registry):
        """Test validation fails for empty agent type."""
        invalid_agent = Mock(spec=BaseAgent)
        invalid_agent.agent_type = ''
        invalid_agent.capabilities = ['test']
        invalid_agent.max_context_tokens = 500
        
        with pytest.raises(ValidationError, match="non-empty agent_type"):
            await registry.register_agent(invalid_agent)
    
    @pytest.mark.asyncio
    async def test_validate_agent_no_capabilities(self, registry):
        """Test validation fails for agent with no capabilities."""
        invalid_agent = Mock(spec=BaseAgent)
        invalid_agent.agent_type = 'test'
        invalid_agent.capabilities = []
        invalid_agent.max_context_tokens = 500
        
        with pytest.raises(ValidationError, match="at least one capability"):
            await registry.register_agent(invalid_agent)
    
    @pytest.mark.asyncio
    async def test_validate_agent_invalid_token_limit(self, registry):
        """Test validation fails for invalid token limit."""
        invalid_agent = Mock(spec=BaseAgent)
        invalid_agent.agent_type = 'test'
        invalid_agent.capabilities = ['test']
        invalid_agent.max_context_tokens = 0
        
        with pytest.raises(ValidationError, match="positive max_context_tokens"):
            await registry.register_agent(invalid_agent)
    
    @pytest.mark.asyncio
    async def test_validate_agent_task_validation_fails(self, registry):
        """Test validation fails when agent can't validate its own task."""
        invalid_agent = Mock(spec=BaseAgent)
        invalid_agent.agent_type = 'test'
        invalid_agent.capabilities = ['test']
        invalid_agent.max_context_tokens = 500
        invalid_agent.validate_task = Mock(return_value=False)  # Fails validation
        
        with pytest.raises(ValidationError, match="failed to validate its own capability"):
            await registry.register_agent(invalid_agent)


class TestAgentMetadata:
    """Test agent metadata functionality."""
    
    @pytest.mark.asyncio
    async def test_get_agent_metadata(self, registry, mock_agent):
        """Test getting comprehensive agent metadata."""
        await registry.register_agent(mock_agent)
        
        # Add some health history
        await registry.update_agent_health('test_agent', success=True, execution_time_ms=150.0)
        await registry.update_agent_health('test_agent', success=False)
        
        metadata = registry.get_agent_metadata('test_agent')
        
        assert metadata is not None
        assert metadata['agent_type'] == 'test_agent'
        assert metadata['agent_id'] == 'test_agent_12345678'
        assert metadata['capabilities'] == ['test_capability']
        assert metadata['max_context_tokens'] == 500
        assert metadata['health_status'] == 'healthy'
        assert 0 < metadata['success_rate'] < 1  # Should be 0.5 (1 success, 1 failure)
        assert metadata['avg_execution_time'] == 150.0
        assert metadata['success_count'] == 1
        assert metadata['error_count'] == 1
        assert metadata['consecutive_errors'] == 1
        assert metadata['last_execution'] is not None
        assert metadata['registered_at'] is not None
    
    @pytest.mark.asyncio
    async def test_get_agent_metadata_nonexistent(self, registry):
        """Test getting metadata for non-existent agent."""
        metadata = registry.get_agent_metadata('nonexistent')
        assert metadata is None


class TestRegistryStatistics:
    """Test registry statistics and reporting."""
    
    @pytest.mark.asyncio
    async def test_get_agent_counts(self, registry, mock_agent, mock_agent_2):
        """Test getting agent counts."""
        assert registry.get_agent_count() == 0
        assert registry.get_healthy_agent_count() == 0
        
        await registry.register_agent(mock_agent)
        await registry.register_agent(mock_agent_2)
        
        assert registry.get_agent_count() == 2
        assert registry.get_healthy_agent_count() == 2
        
        # Mark one as unhealthy
        await registry.mark_agent_unhealthy('test_agent', 'Test')
        
        assert registry.get_agent_count() == 2
        assert registry.get_healthy_agent_count() == 1
    
    @pytest.mark.asyncio
    async def test_get_capability_coverage(self, registry, mock_agent, mock_agent_2):
        """Test getting capability coverage statistics."""
        await registry.register_agent(mock_agent)
        await registry.register_agent(mock_agent_2)
        
        coverage = registry.get_capability_coverage()
        
        assert coverage['test_capability'] == 1
        assert coverage['test_capability_2'] == 1
        assert coverage['shared_capability'] == 1
        
        # Mark one agent as unhealthy
        await registry.mark_agent_unhealthy('test_agent_2', 'Test')
        
        coverage = registry.get_capability_coverage()
        assert coverage['test_capability_2'] == 0  # No healthy agents
        assert coverage['shared_capability'] == 0  # No healthy agents


class TestConcurrentOperations:
    """Test concurrent registry operations."""
    
    @pytest.mark.asyncio
    async def test_concurrent_registration(self, registry):
        """Test concurrent agent registration."""
        async def register_agent(agent_id):
            agent = Mock(spec=BaseAgent)
            agent.agent_type = f'agent_{agent_id}'
            agent.capabilities = [f'capability_{agent_id}']
            agent.max_context_tokens = 500
            agent.validate_task = Mock(return_value=True)
            await registry.register_agent(agent)
        
        # Register 10 agents concurrently
        tasks = [register_agent(i) for i in range(10)]
        await asyncio.gather(*tasks)
        
        assert registry.get_agent_count() == 10
        assert len(registry.get_capabilities()) == 10
    
    @pytest.mark.asyncio
    async def test_concurrent_health_updates(self, registry, mock_agent):
        """Test concurrent health updates."""
        await registry.register_agent(mock_agent)
        
        async def update_health(success):
            await registry.update_agent_health('test_agent', success=success)
        
        # Perform 20 concurrent health updates
        tasks = [update_health(i % 2 == 0) for i in range(20)]
        await asyncio.gather(*tasks)
        
        health = registry.get_health_report()['test_agent']
        assert health['success_count'] + health['error_count'] == 20
    
    @pytest.mark.asyncio
    async def test_concurrent_registration_and_discovery(self, registry):
        """Test concurrent registration and discovery operations."""
        async def register_and_discover():
            # Register an agent
            agent = Mock(spec=BaseAgent)
            agent.agent_type = f'agent_{asyncio.current_task().get_name()}'
            agent.capabilities = ['shared_capability']
            agent.max_context_tokens = 500
            agent.validate_task = Mock(return_value=True)
            await registry.register_agent(agent)
            
            # Discover agents
            agents = registry.get_agents_by_capability('shared_capability')
            return len(agents)
        
        # Run multiple registration and discovery operations concurrently
        tasks = [register_and_discover() for _ in range(5)]
        results = await asyncio.gather(*tasks)
        
        # All operations should complete successfully
        assert len(results) == 5
        assert registry.get_agent_count() == 5


class TestEdgeCases:
    """Test edge cases and error conditions."""
    
    @pytest.mark.asyncio
    async def test_update_health_nonexistent_agent(self, registry):
        """Test updating health for non-existent agent."""
        # Should not raise an error
        await registry.update_agent_health('nonexistent', success=True)
    
    @pytest.mark.asyncio
    async def test_mark_health_nonexistent_agent(self, registry):
        """Test marking health for non-existent agent."""
        # Should not raise an error
        await registry.mark_agent_unhealthy('nonexistent', 'test')
        await registry.mark_agent_healthy('nonexistent')
    
    @pytest.mark.asyncio
    async def test_empty_registry_operations(self, registry):
        """Test operations on empty registry."""
        assert registry.get_agent_count() == 0
        assert registry.get_healthy_agent_count() == 0
        assert len(registry.get_capabilities()) == 0
        assert len(registry.get_all_capabilities()) == 0
        assert len(registry.get_all_agents()) == 0
        assert len(registry.get_health_report()) == 0
        assert len(registry.get_registration_order()) == 0
        
        coverage = registry.get_capability_coverage()
        assert len(coverage) == 0
        
        best = registry.get_best_agent_for_capability('any')
        assert best is None
        
        agents = registry.get_agents_by_capability('any')
        assert len(agents) == 0
