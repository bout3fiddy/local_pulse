# Recipe 012: Contract-Based Testing Strategy

## Immutable Tests Through Interface Testing

**Date**: September 5, 2025
**Author**: De Onderbuik v4 Architecture Team  
**Status**: 🔴 CRITICAL - Current Tests Violate Core Principles

---

## 🚨 The Problem: We're Testing ChromaDB, Not Our Contracts

Looking at our current test suite, we have a fundamental architecture violation:

```python
# ❌ CURRENT: Testing ChromaDB internals
def test_chromadb_store_initialization(temp_chromadb_dir):
    store = ChromaDBVectorStore(persist_directory=temp_chromadb_dir)
    assert isinstance(store.client, chromadb.PersistentClient)  # Testing internals!
    assert store.events is not None  # Testing ChromaDB collections!

# ❌ CURRENT: ChromaDB-specific fixtures
@pytest.fixture
def chromadb_store(temp_chromadb_dir):
    return ChromaDBVectorStore(persist_directory=temp_chromadb_dir)
```

**This violates our core principle**: _"Test the Contract, Not the Internals"_

### Why This Matters

1. **Tests break when we switch databases** (ChromaDB → Postgres/Pinecone)
2. **Can't do test-driven development** (tests depend on implementation)
3. **Tests don't prove our contracts work** (they prove ChromaDB works)
4. **Violates the "Hidden Pillar" principle** (tests are balanced on ChromaDB)

---

## ✅ The Solution: Contract-Based Testing

### Step 1: Identify Our Contracts

We already have contracts defined in `de_onderbuik_v4/core/contracts/`:

```python
# Our existing contracts that we should be testing:
- DatabaseManager (Protocol)     # Database operations contract
- Collection (Protocol)          # Collection operations contract
- VectorStore (ABC)             # Vector storage contract
- SearchEngine (ABC)            # Search operations contract
- CacheStrategy (ABC)           # Cache operations contract
- SessionManager (ABC)          # Session management contract
```

### Step 2: Test Against Contracts, Not Implementations

```python
# ✅ CORRECT: Testing the contract
def test_database_manager_contract(database_manager: DatabaseManager):
    """Test any database that implements DatabaseManager protocol."""
    # Arrange
    collection_name = "test_events"

    # Act
    collection = await database_manager.get_collection(collection_name)

    # Assert - Test the CONTRACT behaviors
    assert collection is not None
    assert hasattr(collection, 'add')
    assert hasattr(collection, 'query')
    assert hasattr(collection, 'get')

    # Test behavior, not implementation
    await collection.add(
        ids=["test_1"],
        documents=[{"content": "Test event"}],
        metadatas=[{"venue": "Test Venue"}]
    )

    result = await collection.get(ids=["test_1"])
    assert len(result.ids) == 1
    assert result.ids[0] == "test_1"
```

### Step 3: Implementation-Agnostic Fixtures

```python
# ✅ CORRECT: Contract-based fixtures
@pytest.fixture
def database_manager() -> DatabaseManager:
    """Provide any DatabaseManager implementation."""
    # This could be ChromaDB, Postgres, or even a test double
    from de_onderbuik_v4.core.factory import get_database_manager
    return get_database_manager()

@pytest.fixture
def vector_store() -> VectorStore:
    """Provide any VectorStore implementation."""
    from de_onderbuik_v4.core.factory import get_vector_store
    return get_vector_store()

@pytest.fixture
def search_engine() -> SearchEngine:
    """Provide any SearchEngine implementation."""
    from de_onderbuik_v4.core.factory import get_search_engine
    return get_search_engine()
```

---

## 📋 Test Refactoring Plan

### Phase 1: Create Contract Test Suites

**Location**: `tests/contracts/`

```
tests/contracts/
├── test_database_contract.py      # Tests DatabaseManager protocol
├── test_vector_contract.py        # Tests VectorStore ABC
├── test_search_contract.py        # Tests SearchEngine ABC
├── test_cache_contract.py         # Tests CacheStrategy ABC
├── test_session_contract.py       # Tests SessionManager ABC
└── test_extraction_contract.py    # Tests ContentExtractor ABC
```

### Phase 2: Refactor Existing Tests

#### Before (Implementation-Specific)

```python
# ❌ File: tests/unit/storage/test_vector_operations.py
def test_chromadb_store_initialization(temp_chromadb_dir):
    store = ChromaDBVectorStore(persist_directory=temp_chromadb_dir)
    assert isinstance(store.client, chromadb.PersistentClient)
```

#### After (Contract-Based)

```python
# ✅ File: tests/contracts/test_vector_contract.py
class TestVectorStoreContract:
    """Test suite for ANY VectorStore implementation."""

    @pytest.fixture
    def vector_store(self, vector_store_factory) -> VectorStore:
        """Get vector store from factory (implementation-agnostic)."""
        return vector_store_factory.create()

    async def test_upsert_contract(self, vector_store: VectorStore):
        """Test that upsert follows the contract."""
        # Arrange
        doc = VectorDocument(
            id="test_1",
            content="Test content",
            vector=[0.1] * 384,  # Standard embedding size
            metadata={"type": "test"}
        )

        # Act
        success = await vector_store.upsert([doc])

        # Assert CONTRACT behavior
        assert success is True

        # Verify retrieval works (contract requirement)
        results = await vector_store.search(
            vector=[0.1] * 384,
            top_k=1
        )
        assert len(results) > 0
        assert results[0].id == "test_1"
```

### Phase 3: Implementation Test Adapters

For testing specific implementations, use adapters:

```python
# File: tests/implementations/chromadb/adapter.py
class ChromaDBTestAdapter:
    """Adapter to make ChromaDB testable via contracts."""

    def __init__(self):
        self.impl = ChromaDBVectorStore()

    def as_vector_store(self) -> VectorStore:
        """Return as VectorStore contract."""
        return self.impl

    def cleanup(self):
        """Implementation-specific cleanup."""
        # ChromaDB specific cleanup
        pass

# File: tests/implementations/pinecone/adapter.py
class PineconeTestAdapter:
    """Adapter to make Pinecone testable via contracts."""

    def __init__(self):
        self.impl = PineconeVectorStore()

    def as_vector_store(self) -> VectorStore:
        """Return as VectorStore contract."""
        return self.impl
```

---

## 🎯 Contract Test Patterns

### Pattern 1: Behavior Verification

```python
async def test_search_behavior(search_engine: SearchEngine):
    """Test search behavior, not implementation."""
    # Test the CONTRACT: "must return results for valid queries"
    query = SearchQuery(
        text="jazz concert tonight",
        limit=10,
        filters={"venue": "Paradiso"}
    )

    response = await search_engine.search(query)

    # Assert CONTRACT guarantees
    assert isinstance(response, SearchResponse)
    assert response.status in [s.value for s in SearchStatus]
    assert len(response.results) <= query.limit

    # NOT testing: How it searches, what database it uses, etc.
```

### Pattern 2: Error Contract Testing

```python
async def test_error_handling_contract(database_manager: DatabaseManager):
    """Test that errors follow the contract."""
    # Contract: "must handle invalid operations gracefully"

    with pytest.raises(CollectionNotFoundError):
        await database_manager.get_collection("nonexistent")

    # Contract: "must not corrupt state on errors"
    collections_before = await database_manager.list_collections()

    try:
        await database_manager.get_collection("invalid/name")
    except Exception:
        pass

    collections_after = await database_manager.list_collections()
    assert collections_before == collections_after
```

### Pattern 3: Performance Contract Testing

```python
@pytest.mark.performance
async def test_search_performance_contract(search_engine: SearchEngine):
    """Test performance guarantees in the contract."""
    # Contract: "search must return within 2 seconds"

    import time
    query = SearchQuery(text="test query", limit=100)

    start = time.time()
    response = await search_engine.search(query)
    duration = time.time() - start

    assert duration < 2.0, f"Search took {duration}s, contract requires < 2s"
```

### Pattern 4: State Management Contract

```python
async def test_session_state_contract(session_manager: SessionManager):
    """Test session state management contract."""
    # Contract: "sessions must persist across operations"

    # Create session
    session = await session_manager.create_session("user_123")
    session_id = session.id

    # Update state
    await session_manager.update_context(
        session_id,
        {"last_query": "test"}
    )

    # Retrieve and verify
    retrieved = await session_manager.get_session(session_id)
    assert retrieved.context["last_query"] == "test"

    # Contract: "expired sessions must be cleaned up"
    expired = await session_manager.get_session("expired_id")
    assert expired is None
```

---

## 🔄 Migration Strategy

### Week 1: Create Contract Tests

- [ ] Write contract test suites for all interfaces
- [ ] Ensure 100% contract coverage
- [ ] Add contract compliance markers

### Week 2: Refactor Unit Tests

- [ ] Replace ChromaDB-specific tests with contract tests
- [ ] Update fixtures to be implementation-agnostic
- [ ] Remove implementation imports from tests

### Week 3: Add Implementation Adapters

- [ ] Create test adapters for each implementation
- [ ] Add implementation-specific test suites (if needed)
- [ ] Validate all implementations pass contract tests

### Week 4: Enable Test-Driven Development

- [ ] Document contract test patterns
- [ ] Create contract test templates
- [ ] Train team on contract-first testing

---

## 📊 Success Metrics

### Before (Current State)

```python
# Test coupling analysis
ChromaDB mentions in tests: 347 occurrences
Implementation imports: 89 files
Contract test coverage: 0%
Test portability: 0% (all tests break if we switch DB)
```

### After (Target State)

```python
# Target metrics
ChromaDB mentions in tests: 0 (only in adapter files)
Implementation imports: 0 (only in factories)
Contract test coverage: 100%
Test portability: 100% (tests work with any implementation)
```

---

## 🎓 Test Writing Guidelines

### DO ✅

```python
# Test behaviors and contracts
def test_cache_eviction_contract(cache: CacheStrategy):
    """Test cache eviction behavior."""
    # Test the CONTRACT behavior
    pass

# Use factory patterns
def test_with_factory(component_factory):
    component = component_factory.create()
    # Test against interface

# Test error contracts
def test_error_recovery_contract(store: VectorStore):
    """Test error recovery guarantees."""
    pass
```

### DON'T ❌

```python
# Don't import implementations
from de_onderbuik_v4.chromadb import ChromaDBStore  # NO!

# Don't test implementation details
assert store._internal_cache_size == 100  # NO!

# Don't use implementation-specific fixtures
def test_something(chromadb_client):  # NO!
    pass
```

---

## 🚀 Benefits of Contract Testing

1. **True Test-Driven Development**: Write tests before implementation
2. **Database Independence**: Switch from ChromaDB to Postgres without changing tests
3. **Parallel Development**: Frontend and backend can develop against contracts
4. **Regression Safety**: Contract tests catch breaking changes
5. **Documentation**: Tests document expected behavior
6. **Mocking Made Easy**: Mock against contracts, not implementations

---

## 📚 Example: Complete Contract Test File

```python
"""
Tests for VectorStore Contract

Purpose:
    Validate that ANY VectorStore implementation honors the contract.
    These tests should pass for ChromaDB, Pinecone, Weaviate, etc.

Critical Components:
    - VectorStore contract validation
    - Behavior verification
    - Error handling tests
    - Performance boundary tests

Navigation Guide:
    1. Basic operations (lines 50-150)
    2. Error handling (lines 151-250)
    3. Performance tests (lines 251-350)
    4. Concurrent operations (lines 351-450)

Design Decisions:
    - Test behaviors, not implementations
    - Use factories for implementation selection
    - Focus on contract guarantees
    - Trade-off: Generic tests over specific optimizations

Dependencies:
    - Used by: All vector store implementations
    - Depends on: VectorStore contract
    - External: None (pure contract testing)

Example Usage:
    pytest tests/contracts/test_vector_contract.py
    # Runs against default implementation

    VECTOR_IMPL=pinecone pytest tests/contracts/test_vector_contract.py
    # Runs same tests against Pinecone

Performance Notes:
    - Tests should complete in < 5 seconds
    - Mock heavy operations for speed
    - Focus on contract, not stress testing
"""

import pytest
from typing import List
from de_onderbuik_v4.core.contracts.vector_store import (
    VectorStore,
    VectorDocument,
    VectorSearchResult,
    VectorStoreStatus
)

class TestVectorStoreContract:
    """
    Contract tests for VectorStore interface.

    These tests MUST pass for ANY implementation.
    """

    @pytest.fixture
    def store(self, vector_store_factory) -> VectorStore:
        """Get vector store from factory."""
        return vector_store_factory.create()

    async def test_upsert_single_document(self, store: VectorStore):
        """Contract: Must store single documents."""
        doc = VectorDocument(
            id="test_1",
            content="Jazz concert at Paradiso",
            vector=[0.1] * 384,
            metadata={"venue": "Paradiso"}
        )

        success = await store.upsert([doc])
        assert success is True

    async def test_search_returns_results(self, store: VectorStore):
        """Contract: Search must return relevant results."""
        # Insert test data
        docs = [
            VectorDocument("1", "Jazz night", [0.1] * 384, {}),
            VectorDocument("2", "Rock concert", [0.2] * 384, {}),
            VectorDocument("3", "Jazz festival", [0.15] * 384, {})
        ]
        await store.upsert(docs)

        # Search
        results = await store.search(
            vector=[0.1] * 384,  # Similar to jazz
            top_k=2
        )

        # Contract assertions
        assert len(results) <= 2
        assert all(isinstance(r, VectorSearchResult) for r in results)
        assert results[0].score >= results[1].score  # Ordered by score

    async def test_delete_removes_documents(self, store: VectorStore):
        """Contract: Delete must remove documents."""
        # Insert
        doc = VectorDocument("delete_me", "Test", [0.1] * 384, {})
        await store.upsert([doc])

        # Delete
        success = await store.delete(["delete_me"])
        assert success is True

        # Verify gone
        results = await store.search([0.1] * 384, top_k=10)
        assert not any(r.id == "delete_me" for r in results)

    async def test_health_check_contract(self, store: VectorStore):
        """Contract: Health check must return status."""
        health = await store.health_check()

        assert "status" in health
        assert health["status"] in [s.value for s in VectorStoreStatus]

    @pytest.mark.performance
    async def test_search_performance_boundary(self, store: VectorStore):
        """Contract: Search must complete within 2 seconds."""
        import time

        # Prepare data
        docs = [
            VectorDocument(f"perf_{i}", f"Content {i}", [0.1] * 384, {})
            for i in range(100)
        ]
        await store.upsert(docs)

        # Time search
        start = time.time()
        results = await store.search([0.1] * 384, top_k=50)
        duration = time.time() - start

        assert duration < 2.0, f"Search took {duration}s, contract requires < 2s"

    async def test_error_recovery_contract(self, store: VectorStore):
        """Contract: Must handle errors gracefully."""
        # Invalid vector dimension
        doc = VectorDocument("bad", "Test", [0.1] * 10, {})  # Wrong size

        # Should not crash, should return False
        success = await store.upsert([doc])
        assert success is False

        # Store should still be functional
        good_doc = VectorDocument("good", "Test", [0.1] * 384, {})
        success = await store.upsert([good_doc])
        assert success is True
```

---

## 🎯 Action Items

1. **Immediate**: Stop writing implementation-specific tests
2. **This Week**: Create contract test structure
3. **Next Sprint**: Migrate all tests to contract-based
4. **Ongoing**: Enforce contract testing in PR reviews

## 📖 References

- [System Prompt - Test the Contract](../../../docs/SYSTEM_PROMPT.md#test-the-contract-not-the-internals)
- [Existing Contracts](../../core/contracts/)
- [Martin Fowler - Contract Testing](https://martinfowler.com/bliki/ContractTest.html)
- [Test Pyramid](https://martinfowler.com/articles/practical-test-pyramid.html)

---

**Remember**: We test to prove our contracts work, not to prove ChromaDB works. ChromaDB has its own tests for that!
