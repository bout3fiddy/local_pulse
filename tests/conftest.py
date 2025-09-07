"""
Test Configuration - Centralized Test Setup

Purpose:
    Provides centralized test configuration and fixtures for all test suites,
    including standardized paths to test data and common setup/teardown.

Critical Components:
    - Test data paths configuration
    - Common fixtures for database testing
    - Environment setup for tests
    - Cleanup utilities

Navigation Guide:
    1. Test data path constants (lines 20-40)
    2. Common fixtures (lines 41-80)
    3. Database fixtures (lines 81-120)
    4. Cleanup utilities (lines 121-150)

Design Decisions:
    - Centralized test data in tests/data/ directory
    - Isolated test databases per test suite
    - Automatic cleanup after tests
    - Trade-off: Centralized vs distributed test data

Dependencies:
    - Used by: All test files
    - Depends on: pytest, test fixtures
    - External: ChromaDB, test databases

Example Usage:
    def test_something(chromadb_test_path):
        # Use centralized test database
        assert chromadb_test_path.exists()

Performance Notes:
    - Test isolation prevents interference
    - Cleanup runs after each test suite
    - Database fixtures are session-scoped for efficiency
"""

import os
import pytest
import tempfile
import shutil
from pathlib import Path
from typing import Generator

# Load environment variables from .env file for all tests
from dotenv import load_dotenv
load_dotenv()

# ============================================================================
# TEST DATA PATHS
# ============================================================================

# Base paths
TEST_ROOT = Path(__file__).parent
TEST_DATA_DIR = TEST_ROOT / "data"
TEST_CHROMADB_DIR = TEST_DATA_DIR / "chromadb"
TEST_FIXTURES_DIR = TEST_DATA_DIR / "fixtures"
TEST_SAMPLES_DIR = TEST_DATA_DIR / "samples"

# Ensure test data directories exist
TEST_DATA_DIR.mkdir(exist_ok=True)
TEST_CHROMADB_DIR.mkdir(exist_ok=True)
TEST_FIXTURES_DIR.mkdir(exist_ok=True)
TEST_SAMPLES_DIR.mkdir(exist_ok=True)

# ============================================================================
# COMMON FIXTURES
# ============================================================================

@pytest.fixture(scope="session")
def test_data_dir() -> Path:
    """Path to test data directory."""
    return TEST_DATA_DIR

@pytest.fixture(scope="session")
def test_chromadb_dir() -> Path:
    """Path to ChromaDB test databases directory."""
    return TEST_CHROMADB_DIR

@pytest.fixture(scope="session")
def test_fixtures_dir() -> Path:
    """Path to test fixtures directory."""
    return TEST_FIXTURES_DIR

@pytest.fixture(scope="session")
def test_samples_dir() -> Path:
    """Path to test samples directory."""
    return TEST_SAMPLES_DIR

@pytest.fixture
def temp_chromadb_dir() -> Generator[Path, None, None]:
    """Create a temporary ChromaDB directory for isolated tests."""
    with tempfile.TemporaryDirectory(prefix="chromadb_test_") as temp_dir:
        yield Path(temp_dir)

@pytest.fixture(scope="function")
def isolated_chromadb_dir() -> Generator[Path, None, None]:
    """Create an isolated ChromaDB directory for each test function."""
    with tempfile.TemporaryDirectory(prefix="isolated_chromadb_") as temp_dir:
        temp_path = Path(temp_dir)
        yield temp_path

# ============================================================================
# DATABASE FIXTURES
# ============================================================================

@pytest.fixture(scope="session")
def basic_chromadb_path() -> Path:
    """Path to basic test ChromaDB database."""
    return TEST_CHROMADB_DIR / "basic.sqlite3"

@pytest.fixture(scope="session") 
def comprehensive_chromadb_path() -> Path:
    """Path to comprehensive test ChromaDB database."""
    return TEST_CHROMADB_DIR / "comprehensive.sqlite3"

@pytest.fixture(scope="session")
def main_chromadb_path() -> Path:
    """Path to main test ChromaDB database."""
    return TEST_CHROMADB_DIR / "main.sqlite3"

@pytest.fixture
def clean_chromadb_copy(comprehensive_chromadb_path: Path) -> Generator[Path, None, None]:
    """Create a clean copy of comprehensive test database for modification."""
    with tempfile.TemporaryDirectory(prefix="clean_chromadb_") as temp_dir:
        temp_path = Path(temp_dir) / "test.sqlite3"
        if comprehensive_chromadb_path.exists():
            shutil.copy2(comprehensive_chromadb_path, temp_path)
        yield temp_path

# ============================================================================
# ENVIRONMENT FIXTURES
# ============================================================================

@pytest.fixture(scope="session", autouse=True)
def test_environment():
    """Set up test environment variables."""
    # Set test-specific environment variables
    test_env = {
        "CHROMADB_URL": "http://localhost:8000",
        "TEST_MODE": "true",
        "LOG_LEVEL": "DEBUG"
    }
    
    # Store original values
    original_env = {}
    for key, value in test_env.items():
        original_env[key] = os.environ.get(key)
        os.environ[key] = value
    
    yield
    
    # Restore original environment
    for key, original_value in original_env.items():
        if original_value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = original_value

# ============================================================================
# CLEANUP UTILITIES
# ============================================================================

@pytest.fixture(autouse=True)
def cleanup_test_artifacts():
    """Automatically cleanup test artifacts after each test."""
    yield
    
    # Cleanup temporary files that might be created during tests
    temp_patterns = [
        "temp_*",
        "test_*",
        "*.tmp",
        "debug_*.py"
    ]
    
    current_dir = Path.cwd()
    for pattern in temp_patterns:
        for file_path in current_dir.glob(pattern):
            try:
                if file_path.is_file():
                    file_path.unlink()
                elif file_path.is_dir():
                    shutil.rmtree(file_path)
            except (OSError, PermissionError):
                # Ignore cleanup errors
                pass

def pytest_configure(config):
    """Configure pytest with custom markers."""
    config.addinivalue_line(
        "markers", "integration: mark test as integration test"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow running"
    )
    config.addinivalue_line(
        "markers", "chromadb: mark test as requiring ChromaDB"
    )

def pytest_collection_modifyitems(config, items):
    """Modify test collection to add markers based on test location."""
    for item in items:
        # Add integration marker to tests in integration directory
        if "integration" in str(item.fspath):
            item.add_marker(pytest.mark.integration)
        
        # Add chromadb marker to tests that use chromadb
        if "chromadb" in item.name.lower() or "chromadb" in str(item.fspath).lower():
            item.add_marker(pytest.mark.chromadb)
