"""
API routes module.

This module contains all the REST API routes:
- Chat API routes
- Ingestion API routes
- Job management routes
- SSE streaming routes
- Log streaming routes

@package: de_onderbuik_v3.interfaces.api.routes
"""

from . import chat, ingestion, jobs, sse, logs

__all__ = ["chat", "ingestion", "jobs", "sse", "logs"]
