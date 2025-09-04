"""
De Onderbuik v4 - Resilient Event Discovery Architecture

Purpose:
    Root package for the v4 implementation with comprehensive resilience,
    cost optimization, and horizontal scalability. This version implements
    the complete architecture from ARCHITECTURE.md with production-ready patterns.

Critical Components:
    - api/: RESTful API endpoints with observability
    - core/: Core business logic and contracts
    - extraction/: Multi-modal content extraction pipeline
    - search/: Hybrid search implementation

Navigation Guide:
    1. Start with docs/v4/ARCHITECTURE.md for architecture understanding
    2. Review core/contracts/ for system interfaces
    3. Examine api/critical_path.py for minimal viable system
    4. Study api/stateless_api.py for full implementation

Design Decisions:
    - Stateless architecture for horizontal scaling
    - Multi-level caching (L1/L2/L3) for cost optimization
    - Circuit breakers on all external dependencies
    - English as internal lingua franca with translation layer
    - Pattern-first classification to minimize LLM costs

Dependencies:
    - External: Redis, Firestore, Pinecone, OpenRouter
    - Python: FastAPI, asyncio, prometheus-client
    - Deployment: Railway (current), GKE (future)

Example Usage:
    # Development server
    from de_onderbuik_v4.api.critical_path import app
    # uvicorn de_onderbuik_v4.api.critical_path:app --reload
    
    # Production server
    from de_onderbuik_v4.api.stateless_api import create_app
    app = create_app(config)

Performance Notes:
    - Greetings: <10ms (no DB)
    - Cached queries: <50ms (L1 cache)
    - Structured queries: <500ms (Firestore only)
    - Semantic queries: <2s (Firestore + Pinecone)
    - Memory usage: ~200MB base, ~5MB per concurrent request
"""
