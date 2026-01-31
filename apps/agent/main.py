"""Agent API Service."""

from __future__ import annotations

import sys
from contextlib import asynccontextmanager

from dotenv import load_dotenv

# Load environment variables (skip during tests) before importing modules
# that read settings at import time.
if "pytest" not in sys.modules:
    load_dotenv()

from apps.agent.api.routes import router
from apps.agent.api.state import close_db_pool
from apps.shared.fastapi_app import configure_logging, create_app

configure_logging()


@asynccontextmanager
async def lifespan(_app: object) -> object:
    yield
    await close_db_pool()


app = create_app(
    title="Local Pulse Agent Service",
    description="Agentic input layer for search-backed ingestion.",
    version="0.1.0",
    service_name="agent",
    enable_cors=True,
    lifespan=lifespan,
)

app.include_router(router)


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "agent", "status": "ok"}
