"""
Shared FastAPI Application Factory

TODO(wp-14): Retire when the TS port replaces this Python FastAPI factory.

Provides standardized configuration for all FastAPI services:
- Logging setup with consistent format
- Sentry initialization
- Optional CORS middleware

Usage:
    from local_pulse.shared.fastapi_app import configure_logging, create_app

    configure_logging()
    app = create_app(
        title="My Service",
        description="Service description",
        version="1.0.0",
        service_name="my-service",
        enable_cors=True,
    )
"""

import logging
import sys
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, TypeVar

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from local_pulse.shared.observability import get_observability_provider
from local_pulse.shared.settings import settings

# Standard log format used across all services
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

LifecycleState = TypeVar("LifecycleState")
LifecycleStep = Callable[[LifecycleState], Awaitable[LifecycleState]]


def configure_logging(
    level: int = logging.INFO,
    log_format: str = LOG_FORMAT,
    stream: Any = sys.stdout,
) -> None:
    """
    Configure logging with standardized format.

    @param level: Logging level (default: INFO)
    @param log_format: Log format string (default: standard format)
    @param stream: Output stream (default: stdout)
    """
    logging.basicConfig(
        level=level,
        format=log_format,
        handlers=[logging.StreamHandler(stream)],
    )


def create_app(
    title: str,
    description: str,
    version: str,
    service_name: str,
    *,
    enable_cors: bool = False,
    cors_origins: list[str] | None = None,
    lifespan: Callable | None = None,
    **fastapi_kwargs: Any,
) -> FastAPI:
    """
    Create a FastAPI application with standardized configuration.

    @param title: Application title for OpenAPI docs
    @param description: Application description for OpenAPI docs
    @param version: Application version
    @param service_name: Service name for Sentry (e.g., "ingestion-api")
    @param enable_cors: Whether to add CORS middleware
    @param cors_origins: CORS allowed origins (required when enable_cors=True)
    @param lifespan: Optional lifespan context manager
    @param fastapi_kwargs: Additional FastAPI constructor arguments

    @return: Configured FastAPI application instance
    """
    # Initialize observability (error tracking, APM)
    get_observability_provider().init(service_name=service_name)

    # Create FastAPI app — disable OpenAPI/Swagger docs in production
    docs_urls: dict[str, str | None] = {}
    if not settings.local_mode:
        docs_urls = {"docs_url": None, "redoc_url": None, "openapi_url": None}
    app = FastAPI(
        title=title,
        description=description,
        version=version,
        lifespan=lifespan,
        **docs_urls,
        **fastapi_kwargs,
    )

    # Add CORS middleware if enabled
    if enable_cors:
        if not cors_origins:
            raise ValueError("cors_origins must be explicitly provided when enable_cors=True")
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    return app


async def run_lifecycle_registry(
    state: LifecycleState,
    *,
    steps: Sequence[LifecycleStep[LifecycleState]],
) -> LifecycleState:
    """Run lifecycle steps in order, passing state between each step."""
    current = state
    for step in steps:
        current = await step(current)
    return current
