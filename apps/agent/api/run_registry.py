"""In-memory run registry with artifact logging."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

from apps.agent.api.models import RunMode, RunStatus
from apps.agent.settings import get_agentic_settings
from apps.agent.util.run_artifacts import (
    append_event,
    ensure_run_dir_async,
    summarize_search_metrics,
    write_json,
)

logger = logging.getLogger(__name__)


@dataclass
class RunRecord:
    run_id: str
    mode: RunMode
    status: RunStatus
    created_at: str
    updated_at: str
    owner_email: str
    draft_id: str | None = None
    poster_id: str | None = None
    error_message: str | None = None
    run_dir: str | None = None
    ingestion_response: dict[str, Any] | None = None
    session_id: str | None = None
    idempotency_key: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "owner_email": self.owner_email,
            "draft_id": self.draft_id,
            "poster_id": self.poster_id,
            "error_message": self.error_message,
            "run_dir": self.run_dir,
            "ingestion_response": self.ingestion_response,
            "session_id": self.session_id,
            "idempotency_key": self.idempotency_key,
        }


class RunRegistry:
    """Thread-safe in-memory registry for agentic runs."""

    def __init__(self) -> None:
        settings = get_agentic_settings()
        self._runs: dict[str, RunRecord] = {}
        self._idempotency: dict[tuple[str, str], str] = {}
        self._pending_inits: dict[str, asyncio.Event] = {}
        self._lock = asyncio.Lock()
        self._retention_seconds = settings.run_registry_retention_seconds

    def _purge_completed_runs_locked(self, now: datetime) -> None:
        if self._retention_seconds <= 0:
            return
        cutoff = now - timedelta(seconds=self._retention_seconds)
        terminal_statuses: set[RunStatus] = {"compiled", "failed", "duplicate", "rejected"}
        to_remove: list[str] = []
        for run_id, record in self._runs.items():
            if record.status not in terminal_statuses:
                continue
            try:
                updated_at = datetime.fromisoformat(record.updated_at)
            except ValueError:
                continue
            if updated_at < cutoff:
                to_remove.append(run_id)

        if not to_remove:
            return

        for run_id in to_remove:
            self._runs.pop(run_id, None)
            self._pending_inits.pop(run_id, None)

        for key, run_id in list(self._idempotency.items()):
            if run_id in to_remove:
                self._idempotency.pop(key, None)

    async def _initialize_run_record(self, record: RunRecord) -> None:
        run_dir = await ensure_run_dir_async(record.run_id)
        record.run_dir = str(run_dir)
        await write_json(run_dir / "run.json", record.to_dict())
        await append_event(run_dir, {"type": "run_created", "payload": record.to_dict()})

    async def create_run(
        self,
        *,
        mode: RunMode,
        draft_id: str | None,
        owner_email: str,
        idempotency_key: str | None = None,
    ) -> RunRecord:
        run_id = str(uuid4())
        now_dt = datetime.utcnow()
        now = now_dt.isoformat()
        record = RunRecord(
            run_id=run_id,
            mode=mode,
            status="queued",
            created_at=now,
            updated_at=now,
            owner_email=owner_email,
            draft_id=draft_id,
            idempotency_key=idempotency_key,
        )

        await self._initialize_run_record(record)

        async with self._lock:
            self._purge_completed_runs_locked(now_dt)
            self._runs[run_id] = record
            if idempotency_key:
                self._idempotency[(owner_email, idempotency_key)] = run_id

        return record

    async def create_or_get_run(
        self,
        *,
        mode: RunMode,
        draft_id: str | None,
        owner_email: str,
        idempotency_key: str | None,
    ) -> tuple[RunRecord, bool]:
        if not idempotency_key:
            return (
                await self.create_run(
                    mode=mode,
                    draft_id=draft_id,
                    owner_email=owner_email,
                ),
                True,
            )

        key = (owner_email, idempotency_key)
        run_id: str | None = None
        record: RunRecord | None = None
        init_event: asyncio.Event | None = None

        while True:
            pending_event: asyncio.Event | None = None
            pending_run_id: str | None = None
            async with self._lock:
                self._purge_completed_runs_locked(datetime.utcnow())
                existing_id = self._idempotency.get(key)
                if existing_id:
                    existing_record = self._runs.get(existing_id)
                    if existing_record and existing_record.status != "failed":
                        return existing_record, False
                    if existing_record and existing_record.status == "failed":
                        self._idempotency.pop(key, None)
                    elif existing_id in self._pending_inits:
                        pending_event = self._pending_inits[existing_id]
                        pending_run_id = existing_id
                    else:
                        self._idempotency.pop(key, None)

                if pending_event is None:
                    run_id = str(uuid4())
                    now = datetime.utcnow().isoformat()
                    record = RunRecord(
                        run_id=run_id,
                        mode=mode,
                        status="queued",
                        created_at=now,
                        updated_at=now,
                        owner_email=owner_email,
                        draft_id=draft_id,
                        idempotency_key=idempotency_key,
                    )
                    init_event = asyncio.Event()
                    self._pending_inits[run_id] = init_event
                    self._idempotency[key] = run_id
                    break

            if pending_event is not None and pending_run_id is not None:
                await pending_event.wait()
                async with self._lock:
                    pending_record = self._runs.get(pending_run_id)
                    if pending_record and pending_record.status != "failed":
                        return pending_record, False
                    if self._idempotency.get(key) == pending_run_id:
                        self._idempotency.pop(key, None)
                continue

        if record is None or run_id is None or init_event is None:
            raise RuntimeError("Failed to initialize run record")

        try:
            await self._initialize_run_record(record)
        except Exception:
            async with self._lock:
                if self._idempotency.get(key) == run_id:
                    self._idempotency.pop(key, None)
                self._pending_inits.pop(run_id, None)
            init_event.set()
            raise

        async with self._lock:
            self._runs[run_id] = record
            self._pending_inits.pop(run_id, None)
        init_event.set()

        return record, True

    async def get(self, run_id: str) -> RunRecord | None:
        async with self._lock:
            return self._runs.get(run_id)

    async def update(
        self,
        run_id: str,
        *,
        status: RunStatus | None = None,
        draft_id: str | None = None,
        poster_id: str | None = None,
        error_message: str | None = None,
        ingestion_response: dict[str, Any] | None = None,
        session_id: str | None = None,
    ) -> RunRecord | None:
        async with self._lock:
            record = self._runs.get(run_id)
            if not record:
                return None
            previous_status = record.status
            now_dt = datetime.utcnow()
            now = now_dt.isoformat()
            record.updated_at = now
            if status:
                record.status = status
            if draft_id is not None:
                record.draft_id = draft_id
            if poster_id is not None:
                record.poster_id = poster_id
            if error_message is not None:
                record.error_message = error_message
            if ingestion_response is not None:
                record.ingestion_response = ingestion_response
            if session_id is not None:
                record.session_id = session_id
            snapshot = replace(record)
            self._purge_completed_runs_locked(now_dt)

        if snapshot.run_dir:
            run_dir = await ensure_run_dir_async(snapshot.run_id)
            try:
                await write_json(run_dir / "run.json", snapshot.to_dict())
                await append_event(
                    run_dir,
                    {
                        "type": "run_updated",
                        "payload": {
                            "status": snapshot.status,
                            "poster_id": snapshot.poster_id,
                            "error_message": snapshot.error_message,
                        },
                    },
                )

                if (
                    snapshot.status in {"compiled", "failed", "duplicate", "rejected"}
                    and previous_status != snapshot.status
                ):
                    metrics = await summarize_search_metrics(run_dir)
                    run_metrics = _build_run_metrics(snapshot, metrics)
                    await write_json(run_dir / "run_metrics.json", run_metrics)
                    await append_event(
                        run_dir,
                        {
                            "type": "run_completed",
                            "payload": {
                                "status": snapshot.status,
                                "duration_seconds": _duration_seconds(snapshot),
                                "error_message": snapshot.error_message,
                                "metrics": metrics,
                            },
                        },
                    )
            except Exception as exc:
                logger.exception("Failed to persist run update", exc_info=exc)
                raise

        return record


__all__ = ["RunRecord", "RunRegistry", "RunMode", "RunStatus"]


def _duration_seconds(record: RunRecord) -> float:
    start = datetime.fromisoformat(record.created_at)
    end = datetime.fromisoformat(record.updated_at)
    return max(0.0, (end - start).total_seconds())


def _build_run_metrics(record: RunRecord, metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": record.run_id,
        "status": record.status,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "duration_seconds": _duration_seconds(record),
        "error_message": record.error_message,
        "metrics": metrics,
    }
