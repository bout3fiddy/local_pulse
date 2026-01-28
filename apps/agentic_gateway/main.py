"""Agentic Gateway API Service."""

from __future__ import annotations

import sys

from dotenv import load_dotenv

# Load environment variables (skip during tests) before importing modules
# that read settings at import time.
if "pytest" not in sys.modules:
    load_dotenv()

from apps.agentic_gateway.api.routes import router
from apps.shared.fastapi_app import configure_logging, create_app

configure_logging()

app = create_app(
    title="Local Pulse Agentic Gateway",
    description="Agentic input layer for search-backed ingestion.",
    version="0.1.0",
    service_name="agentic-gateway",
    enable_cors=True,
)

app.include_router(router)


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "agentic-gateway", "status": "ok"}
