"""HTTP-triggered queue consumer with Railway app sleeping support.

Instead of continuously polling, this consumer exposes a ``POST /wake``
endpoint.  The ingestion pipeline calls it after spawning an Absurd task,
waking the Railway service if it was sleeping.  The worker drains all
pending tasks, then idles — after 10 minutes with no outbound traffic
Railway puts the service back to sleep.

Start command (Railway)::

    uvicorn local_pulse.enrichment_worker.http_consumer:app \
        --host 0.0.0.0 --port 8080
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import time

from fastapi import FastAPI

from local_pulse.pipeline.enrichment.config import load_config
from local_pulse.pipeline.enrichment.local_runner import LocalEnrichmentRunner
from local_pulse.pipeline.enrichment.workflow.runtime import WorkflowRuntime
from local_pulse.shared.fastapi_app import configure_logging
from local_pulse.shared.observability import get_observability_provider

from .worker import EnrichmentWorker

configure_logging()
logger = logging.getLogger(__name__)

# How long the queue must be empty before the drain loop exits (seconds).
# After this, the worker makes no outbound DB queries.  Railway detects
# 10 minutes of silence and puts the service to sleep.
DRAIN_IDLE_TIMEOUT = float(os.getenv("DRAIN_IDLE_TIMEOUT", "120"))

# How often to poll for new tasks during a drain cycle.
DRAIN_POLL_INTERVAL = float(os.getenv("DRAIN_POLL_INTERVAL", "2.0"))


@contextlib.asynccontextmanager
async def _lifespan(_app: FastAPI):  # type: ignore[no-untyped-def]
    # Auto-start a drain cycle on startup.  The only reason Railway wakes
    # this sleeping service is an inbound request (typically the /wake POST
    # from the ingestion trigger).  Railway private networking may drop that
    # initial request before uvicorn is ready, so we start draining
    # immediately rather than waiting for the POST to arrive.
    global _drain_task
    logger.info("Container started — auto-starting drain cycle")
    _drain_task = asyncio.create_task(_drain_queue())
    yield
    await _shutdown()


app = FastAPI(title="Enrichment Queue Worker", docs_url=None, redoc_url=None, lifespan=_lifespan)

# ── Module-level state (single uvicorn worker) ─────────────────────────

_worker: EnrichmentWorker | None = None
_runtime: WorkflowRuntime | None = None
_drain_task: asyncio.Task[None] | None = None
_wake_event: asyncio.Event | None = None
_initialized = False
_migrations_done = False


def _get_wake_event() -> asyncio.Event:
    global _wake_event
    if _wake_event is None:
        _wake_event = asyncio.Event()
    return _wake_event


async def _ensure_ready() -> None:
    """Lazy-init: DB pool, migrations, Absurd task handler registration."""
    global _worker, _runtime, _initialized, _migrations_done

    if _initialized:
        return

    # Tear down stale state from a previous failed cycle.
    await _teardown()

    config = load_config()
    obs = get_observability_provider()
    if not obs.is_initialized():
        obs.init(service_name="queue-worker")

    worker = EnrichmentWorker(config)
    try:
        await worker.initialize()
        if not _migrations_done:
            await worker.run_startup_migrations()
            _migrations_done = True

        runner = LocalEnrichmentRunner(worker.db_pool, worker.config)
        runtime = runner.runtime
        await runtime.initialize()
    except Exception:
        # Clean up the local worker to avoid leaking the DB pool.
        try:
            if worker._db_pool_manager:
                await worker._db_pool_manager.close()
        except Exception:
            logger.debug("Worker cleanup on init failure", exc_info=True)
        raise

    _worker = worker
    _runtime = runtime
    _initialized = True
    logger.info("Queue worker ready")


async def _teardown() -> None:
    """Close runtime and worker connections (idempotent)."""
    global _worker, _runtime, _initialized

    if _runtime:
        try:
            _runtime.stop_worker()
            await _runtime.close()
        except Exception:
            logger.debug("Runtime teardown error", exc_info=True)
        _runtime = None

    if _worker:
        try:
            # Bypass worker.shutdown() which tries to stop the runtime again.
            if _worker._db_pool_manager:
                await _worker._db_pool_manager.close()
                _worker._db_pool_manager = None
        except Exception:
            logger.debug("Worker teardown error", exc_info=True)
        _worker = None

    _initialized = False


# ── Drain loop ──────────────────────────────────────────────────────────


async def _drain_queue() -> None:
    """Process pending tasks, then idle so Railway can sleep the service."""
    wake_event = _get_wake_event()

    try:
        await _ensure_ready()
        assert _runtime is not None

        idle_since: float | None = None
        logger.info("Drain cycle started")

        while True:
            # A new /wake resets the idle timer.
            if wake_event.is_set():
                wake_event.clear()
                idle_since = None

            try:
                count = await _runtime.process_batch()
            except Exception:
                logger.warning("Batch error — reinitializing", exc_info=True)
                await _teardown()
                await _ensure_ready()
                await asyncio.sleep(DRAIN_POLL_INTERVAL)
                continue

            if count > 0:
                idle_since = None
                logger.info("Processed %d task(s)", count)
            else:
                now = time.monotonic()
                if idle_since is None:
                    idle_since = now
                elif now - idle_since > DRAIN_IDLE_TIMEOUT:
                    # Re-check wake signal to avoid race with /wake
                    # that arrived after the top-of-loop check.
                    if wake_event.is_set():
                        wake_event.clear()
                        idle_since = None
                        continue
                    break
                await asyncio.sleep(DRAIN_POLL_INTERVAL)

        logger.info(
            "Queue empty for %.0fs — idling for Railway sleep",
            DRAIN_IDLE_TIMEOUT,
        )
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.error("Drain cycle crashed — retrying after backoff", exc_info=True)
        await _teardown()
        await asyncio.sleep(DRAIN_POLL_INTERVAL * 5)
        # Self-reschedule so queued work isn't stuck until next /wake.
        global _drain_task
        _drain_task = asyncio.create_task(_drain_queue())


# ── Endpoints ───────────────────────────────────────────────────────────


@app.post("/wake")
async def wake() -> dict[str, str]:
    """Wake the worker and start (or extend) a drain cycle."""
    global _drain_task

    _get_wake_event().set()

    if _drain_task is not None and not _drain_task.done():
        return {"status": "already_draining", "action": "idle_timer_reset"}

    _drain_task = asyncio.create_task(_drain_queue())
    return {"status": "draining"}


@app.get("/health")
async def health() -> dict[str, object]:
    return {
        "status": "ok",
        "draining": _drain_task is not None and not _drain_task.done(),
        "initialized": _initialized,
    }


# ── Lifecycle ───────────────────────────────────────────────────────────


async def _shutdown() -> None:
    global _drain_task

    if _drain_task and not _drain_task.done():
        _drain_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _drain_task
        _drain_task = None

    await _teardown()
