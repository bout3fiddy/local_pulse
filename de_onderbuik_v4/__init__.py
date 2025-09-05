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
    4. Study api/main_app.py for full production implementation

Design Decisions:
    - ChromaDB for everything (queue, storage, cache) - NO Redis/Firestore
    - Simplified architecture without unnecessary layers
    - Circuit breakers on all external dependencies
    - English as internal lingua franca with translation layer
    - Pattern-first classification to minimize LLM costs

Dependencies:
    - External: ChromaDB (unified storage), OpenRouter (for LLM only)
    - Python: FastAPI, asyncio, prometheus-client
    - Deployment: Railway (current), GKE (future)

Example Usage:
    # Development/testing server
    from de_onderbuik_v4.api.critical_path import app
    # uvicorn de_onderbuik_v4.api.critical_path:app --reload
    
    # Production server with ChromaDB for everything
    from de_onderbuik_v4.api.main_app import create_app
    app = create_app()

Performance Notes:
    - Greetings: <10ms (no DB)
    - Cached queries: <50ms (L1 cache)
    - Structured queries: <500ms (ChromaDB metadata search)
    - Semantic queries: <2s (ChromaDB vector search)
    - Memory usage: ~200MB base, ~5MB per concurrent request
"""
