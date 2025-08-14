"""
Pytest configuration and fixtures.
"""

import pytest
import asyncio
from pathlib import Path

@pytest.fixture
def sample_image_path():
    """Return path to a sample test image."""
    return Path(__file__).parent / "fixtures" / "sample_poster.jpg"

@pytest.fixture
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()
