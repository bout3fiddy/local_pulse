"""
Application State Management

Purpose:
    Lifecycle management for database pool and processors.

@summary: App state initialization and shutdown
"""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from typing import TypeVar

from asyncpg import Pool
from fastapi import HTTPException

from local_pulse.ingestion.api.config import CombinedConfig
from local_pulse.ingestion.core.combined_processor import CombinedProcessor
from local_pulse.ingestion.core.database import close_database_pool, get_database_pool
from local_pulse.ingestion.core.upload_service import UploadService
from local_pulse.shared.fastapi_app import run_lifecycle_registry

logger = logging.getLogger(__name__)


class StateErrorMessages:
    """Centralized error messages for state management."""

    DB_NOT_CONNECTED = "Database not connected"
    COMBINED_PROCESSOR_NOT_INITIALIZED = "Combined processor not initialized"
    UPLOAD_SERVICE_NOT_INITIALIZED = "Upload service not initialized"


DB_POOL_OWNER_NONE = "none"
DB_POOL_OWNER_INTERNAL = "internal"
DB_POOL_OWNER_EXTERNAL = "external"


@dataclass(frozen=True)
class AppStateResources:
    """Runtime resources tracked for ingestion lifecycle orchestration."""

    db_pool: Pool | None
    combined_processor: CombinedProcessor | None
    upload_service: UploadService | None = None
    db_pool_owner: str = DB_POOL_OWNER_NONE

    @property
    def owns_db_pool(self) -> bool:
        return self.db_pool_owner == DB_POOL_OWNER_INTERNAL


StateResource = TypeVar("StateResource")
StateAccessError = TypeVar("StateAccessError")
LifecycleStep = Callable[[AppStateResources], Awaitable[AppStateResources]]


# Global database pool (initialized on startup)
_db_pool: Pool | None = None
_combined_processor: CombinedProcessor | None = None
_upload_service: UploadService | None = None
_owns_db_pool: bool = False


def _owner_from_external_pool(db_pool: Pool | None) -> str:
    if db_pool is None:
        return DB_POOL_OWNER_NONE
    return DB_POOL_OWNER_EXTERNAL


def _current_resources() -> AppStateResources:
    if _db_pool is None:
        owner = DB_POOL_OWNER_NONE
    elif _owns_db_pool:
        owner = DB_POOL_OWNER_INTERNAL
    else:
        owner = DB_POOL_OWNER_EXTERNAL
    return AppStateResources(
        db_pool=_db_pool,
        combined_processor=_combined_processor,
        upload_service=_upload_service,
        db_pool_owner=owner,
    )


def _apply_resources(resources: AppStateResources) -> None:
    global _db_pool, _combined_processor, _upload_service, _owns_db_pool
    _db_pool = resources.db_pool
    _combined_processor = resources.combined_processor
    _upload_service = resources.upload_service
    _owns_db_pool = resources.owns_db_pool


async def _initialize_db_pool_step(resources: AppStateResources) -> AppStateResources:
    if resources.db_pool is not None:
        logger.info("✅ Reusing externally managed database pool")
        return resources

    db_pool = await get_database_pool()
    logger.info("✅ Database pool initialized")
    return replace(resources, db_pool=db_pool, db_pool_owner=DB_POOL_OWNER_INTERNAL)


async def _initialize_processor_step(resources: AppStateResources) -> AppStateResources:
    if resources.db_pool is None:
        raise RuntimeError("Database pool must be initialized before processor setup")

    config = CombinedConfig()
    combined_processor = CombinedProcessor(db_pool=resources.db_pool, config=config)
    upload_service = UploadService(processor=combined_processor, db_pool=resources.db_pool)
    logger.info("✅ Stage 1 processor initialized (structured dedupe)")
    return replace(
        resources,
        combined_processor=combined_processor,
        upload_service=upload_service,
    )


async def _shutdown_db_pool_step(resources: AppStateResources) -> AppStateResources:
    if resources.db_pool and resources.owns_db_pool:
        await close_database_pool()
        logger.info("✅ Database pool closed")
    return resources


async def _reset_resources_step(_: AppStateResources) -> AppStateResources:
    return AppStateResources(
        db_pool=None,
        combined_processor=None,
        upload_service=None,
        db_pool_owner=DB_POOL_OWNER_NONE,
    )


INIT_LIFECYCLE_REGISTRY: tuple[LifecycleStep, ...] = (
    _initialize_db_pool_step,
    _initialize_processor_step,
)

SHUTDOWN_LIFECYCLE_REGISTRY: tuple[LifecycleStep, ...] = (
    _shutdown_db_pool_step,
    _reset_resources_step,
)


async def init_app_state(db_pool: Pool | None = None) -> None:
    """
    Initialize application state (database, services).

    Call this on FastAPI startup event.
    """
    logger.info("Initializing application state...")
    resources = AppStateResources(
        db_pool=db_pool,
        combined_processor=None,
        db_pool_owner=_owner_from_external_pool(db_pool),
    )
    initialized_resources = await run_lifecycle_registry(resources, steps=INIT_LIFECYCLE_REGISTRY)
    _apply_resources(initialized_resources)


async def shutdown_app_state() -> None:
    """
    Shutdown application state.

    Call this on FastAPI shutdown event.
    """
    resources = _current_resources()
    shutdown_resources = await run_lifecycle_registry(resources, steps=SHUTDOWN_LIFECYCLE_REGISTRY)
    _apply_resources(shutdown_resources)


def _require_initialized_resource(
    resource: StateResource | None,
    *,
    detail: str,
) -> StateResource:
    if resource is None:
        raise HTTPException(status_code=503, detail=detail)
    return resource


async def get_db_pool() -> Pool:
    """Dependency injection for database pool."""
    return _require_initialized_resource(
        _db_pool,
        detail=StateErrorMessages.DB_NOT_CONNECTED,
    )


async def get_combined_processor() -> CombinedProcessor:
    """Dependency injection for combined processor."""
    return _require_initialized_resource(
        _combined_processor,
        detail=StateErrorMessages.COMBINED_PROCESSOR_NOT_INITIALIZED,
    )


async def get_upload_service() -> UploadService:
    """Dependency injection for upload service."""
    return _require_initialized_resource(
        _upload_service,
        detail=StateErrorMessages.UPLOAD_SERVICE_NOT_INITIALIZED,
    )
