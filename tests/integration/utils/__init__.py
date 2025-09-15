"""
Integration Test Utilities

Purpose:
    Provides utilities for integration testing including database management,
    deduplication bypass strategies, and common test patterns.

Critical Components:
    - TestDatabaseManager: Isolated ChromaDB lifecycle management
    - DeduplicationBypass: Strategies for repeatable testing
    - CommonPatterns: Reusable testing utilities

Navigation Guide:
    1. See database_manager.py for database isolation
    2. Check deduplication_bypass.py for test repeatability
    3. Review common_patterns.py for reusable utilities

Design Decisions:
    - Isolated test databases prevent interference
    - Deduplication bypass enables repeatable tests
    - Common patterns reduce test code duplication

Dependencies:
    - Used by: All integration tests
    - Depends on: ChromaDB, FastAPI TestClient
    - External: None
"""

from .database_manager import TestDatabaseManager
from .deduplication_bypass import DeduplicationBypass

__all__ = ["TestDatabaseManager", "DeduplicationBypass"]
