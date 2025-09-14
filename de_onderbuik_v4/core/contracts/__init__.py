"""
Core contracts module - System-wide interfaces and protocols.

Purpose:
    Define contracts (interfaces) that all components must follow to ensure
    consistent behavior and easy testing/mocking. These contracts enable
    the system's modularity and testability.

Critical Components:
    - Classification contracts: Query classification interfaces
    - Search contracts: Search query and result structures  
    - Response contracts: Response generation interfaces
    - Cache contracts: Caching layer interfaces
    - Translation contracts: Multi-language support interfaces
    - Resilience contracts: Circuit breaker and fallback patterns
    - Observability contracts: Logging, metrics, and health check interfaces
    - Tool contracts: LangGraph orchestration tool interfaces

Design Decisions:
    - All contracts use Python Protocol for duck typing
    - Contracts define behavior, not implementation
    - Each module has its own contract file for clarity

Navigation Guide:
    Browse individual contract files based on the component you're working with:
    - classification.py for query routing
    - search.py for event retrieval
    - response.py for answer generation
    - cache.py for caching layers
    - tools.py for orchestration tools
    - logging.py for structured logging
    - metrics.py for metrics collection
    - health.py for health checks
    - etc.
"""