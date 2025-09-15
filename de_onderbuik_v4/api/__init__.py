"""
API Module - RESTful Endpoints with Observability

Purpose:
    Provide HTTP API endpoints for the De Onderbuik v4 system with
    comprehensive observability, resilience patterns, and ChromaDB-only
    architecture for simplicity and unified storage.

Critical Components:
    - main_app.py: Complete application with ChromaDB for application data
    - critical_path.py: Minimal viable system without LLMs (for testing)
    - observability_middleware.py: Request tracking and metrics
    - ingestion_endpoint.py: Event data ingestion with queue

Navigation Guide:
    1. Start with main_app.py for the production implementation
    2. Review observability_middleware.py for cross-cutting concerns
    3. Use critical_path.py for understanding minimal flow

Design Decisions:
    - FastAPI for async support and automatic OpenAPI docs
    - Correlation IDs on every request for tracing
    - ChromaDB for application data (queue, storage, cache) + LangGraph SQLite for conversation state
    - Health endpoints for orchestrator integration
    - Simple architecture without unnecessary abstraction layers

Dependencies:
    - Framework: FastAPI, uvicorn
    - Storage: ChromaDB (unified for all persistence)
    - Core: All core modules

Example Usage:
    # Development - minimal testing path
    from de_onderbuik_v4.api.critical_path import app
    uvicorn.run(app, host="0.0.0.0", port=8000)

    # Production - full features with ChromaDB + LangGraph
    from de_onderbuik_v4.api.main_app import create_app
    app = create_app()
    uvicorn.run(app, host="0.0.0.0", port=8000)

Performance Notes:
    - Target: 100 req/s per instance
    - P50 latency: <100ms (cached), <500ms (uncached)
    - P99 latency: <2s for complex queries
    - Memory: ~50MB per worker
"""
