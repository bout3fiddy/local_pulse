import asyncio
import logging
import signal

from local_pulse.pipeline.enrichment.config import load_config
from local_pulse.pipeline.enrichment.local_runner import LocalEnrichmentRunner
from local_pulse.shared.fastapi_app import configure_logging

from .worker import EnrichmentWorker

configure_logging()
logger = logging.getLogger(__name__)


def _install_signal_handlers(stop_event: asyncio.Event) -> None:
    loop = asyncio.get_running_loop()
    for handled_signal in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(handled_signal, stop_event.set)
        except NotImplementedError:  # pragma: no cover - non-posix fallback
            signal.signal(handled_signal, lambda *_args: stop_event.set())


async def run_queue_consumer(*, stop_event: asyncio.Event | None = None) -> None:
    owned_stop_event = stop_event is None
    stop_event = stop_event or asyncio.Event()
    if owned_stop_event:
        _install_signal_handlers(stop_event)

    worker: EnrichmentWorker | None = None
    try:
        config = load_config()
        worker = EnrichmentWorker(config)
        await worker.initialize()
        await worker.run_startup_migrations()

        runner = LocalEnrichmentRunner(worker.db_pool, worker.config)
        await worker.start_workflow_runtime(runner.runtime)
        logger.info("Workflow consumer ready")
        await stop_event.wait()
    finally:
        if worker is not None:
            await worker.shutdown()
            logger.info("Workflow consumer stopped")


def main() -> None:
    asyncio.run(run_queue_consumer())


if __name__ == "__main__":
    main()
