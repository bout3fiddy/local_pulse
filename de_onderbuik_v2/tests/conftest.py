"""
Pytest configuration and shared fixtures.

Global test configuration and commonly used fixtures.
"""

import pytest
import tempfile
from pathlib import Path
from PIL import Image

# Import system path setup
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../'))

from tests.fixtures.mock_database import MockEventGenerator, LocalTestDatabase


# Global test configuration
pytest_plugins = ["pytest_asyncio"]


@pytest.fixture(scope="session")
def test_config():
    """Global test configuration."""
    return {
        "default_event_count": 50,
        "default_seed": 42,
        "test_image_size": (400, 300),
        "timeout_seconds": 30
    }


@pytest.fixture(scope="session")
def event_generator():
    """Session-scoped event generator."""
    return MockEventGenerator(seed=42)


@pytest.fixture
def test_database(event_generator):
    """Fresh test database for each test."""
    db = LocalTestDatabase()
    db.seed_data(event_count=25, seed=42)  # Smaller for faster tests
    return db


@pytest.fixture
def sample_image():
    """Simple test image."""
    return Image.new('RGB', (100, 100), color='red')


@pytest.fixture
def temp_dir():
    """Temporary directory for test files."""
    with tempfile.TemporaryDirectory() as temp_dir:
        yield Path(temp_dir)


# Pytest configuration
def pytest_configure(config):
    """Configure pytest with custom markers."""
    config.addinivalue_line(
        "markers", "smoke: mark test as smoke test for quick validation"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
    config.addinivalue_line(
        "markers", "performance: mark test as performance test"
    )


def pytest_collection_modifyitems(config, items):
    """Modify test collection to add markers automatically."""
    for item in items:
        # Add markers based on test path
        if "smoke" in str(item.fspath):
            item.add_marker(pytest.mark.smoke)
        elif "integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)
        elif "performance" in str(item.fspath):
            item.add_marker(pytest.mark.performance)
            item.add_marker(pytest.mark.slow)


# Test result reporting
@pytest.fixture(autouse=True)
def test_logger(request):
    """Auto-use fixture to log test execution."""
    test_name = request.node.name
    test_path = str(request.node.fspath)
    
    print(f"\n🧪 Running test: {test_name}")
    
    yield
    
    # Test completed
    if hasattr(request.node, 'rep_call') and request.node.rep_call.passed:
        print(f"✅ Test passed: {test_name}")
    elif hasattr(request.node, 'rep_call') and request.node.rep_call.failed:
        print(f"❌ Test failed: {test_name}")


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Hook to capture test results."""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)
