"""
Tests for External Services Module

This package contains comprehensive tests for the external services system,
covering configuration, providers, cost management, and service coordination.

Test Structure:
    - test_service_registry.py: Central service management tests
    - test_tavily_provider.py: Tavily API provider tests
    - test_google_kg_provider.py: Google Knowledge Graph tests
    - test_google_places_provider.py: Google Places API tests
    - test_cost_manager.py: Cost tracking and budget tests
    - test_service_config.py: Configuration management tests

Integration Tests:
    - test_external_services_integration.py: End-to-end service scenarios

Usage:
    # Run all service tests
    pytest tests/unit/services/
    
    # Run specific provider tests
    pytest tests/unit/services/test_tavily_provider.py
    
    # Run integration tests
    pytest tests/integration/test_external_services_integration.py
"""
