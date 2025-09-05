"""
Core Module - Business Logic and System Contracts

Purpose:
    Contains all core business logic, system contracts, and domain
    implementations for De Onderbuik v4. This module is framework-agnostic
    and contains the essential logic that powers the system.

Critical Components:
    - contracts/: System interfaces and data structures
    - cache/: Multi-level caching implementation (L1/L2/L3)
    - classification/: Query classification and routing
    - embeddings/: Vector embedding generation
    - enrichment/: Entity enrichment pipeline
    - response/: Response generation strategies
    - search/: Hybrid search implementation
    - session/: Session and state management
    - translation/: Multi-language support

Navigation Guide:
    1. Start with contracts/ to understand interfaces
    2. Review classification/ for query routing logic
    3. Examine search/ for data retrieval
    4. Study response/ for output generation

Design Decisions:
    - Contract-first development for clear boundaries
    - Async/await throughout for performance
    - Circuit breakers on all external calls
    - Graceful degradation over hard failures
    - Cost tracking at component level

Dependencies:
    - External: Google Cloud, OpenRouter (LLM), ChromaDB (vector storage), Redis (optional)
    - Internal: Contracts define all interactions
    - Python: asyncio, dataclasses, typing

Example Usage:
    from de_onderbuik_v4.core.classification import PatternClassifier
    from de_onderbuik_v4.core.search import HybridSearchEngine
    from de_onderbuik_v4.core.response import ResponseOrchestrator
    
    # Build pipeline
    classifier = PatternClassifier()
    search = ChromaDBSearchEngine(chromadb_client)  # Unified search with ChromaDB
    response_gen = ResponseOrchestrator()
    
    # Process query
    classification = classifier.classify(query)
    results = await search.search(classification)
    response = await response_gen.generate(results)

Performance Notes:
    - Classification: <5ms (pure patterns)
    - Cache lookup: <1ms (L1), <5ms (L2), <50ms (L3)
    - Embedding generation: ~100ms
    - Enrichment: 0ms (cached) to 5s (full Tavily)
"""
