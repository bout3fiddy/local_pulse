"""In-memory run registry with artifact logging."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from uuid import uuid4

from apps.agent.util.run_artifacts import (
    append_event,
    ensure_run_dir_async,
    summarize_search_metrics,
    write_json,
)

RunStatus = Literal[
    "queued", "processing", "compiling", "compiled", "failed", "duplicate", "rejected"
]
RunMode = Literal["agentic", "manual"]


@dataclass
class RunRecord:
    run_id: str
    mode: RunMode
    status: RunStatus
    created_at: str
    updated_at: str
    draft_id: str | None = None
    poster_id: str | None = None
    error_message: str | None = None
    run_dir: str | None = None
    ingestion_response: dict[str, Any] | None = None
    session_id: str | None = None
    idempotency_key: str | None = None
    events: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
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
        self._runs: dict[str, RunRecord] = {}
        self._idempotency: dict[str, str] = {}
        self._lock = asyncio.Lock()

    async def create_run(
        self,
        *,
        mode: RunMode,
        draft_id: str | None,
        idempotency_key: str | None = None,
    ) -> RunRecord:
        run_id = str(uuid4())
        now = datetime.utcnow().isoformat()
        record = RunRecord(
            run_id=run_id,
            mode=mode,
            status="queued",
            created_at=now,
            updated_at=now,
            draft_id=draft_id,
            idempotency_key=idempotency_key,
        )

        run_dir = await ensure_run_dir_async(run_id)
        record.run_dir = str(run_dir)
        await write_json(run_dir / "run.json", record.to_dict())
        await append_event(run_dir, {"type": "run_created", "payload": record.to_dict()})

        async with self._lock:
            self._runs[run_id] = record
            if idempotency_key:
                self._idempotency[idempotency_key] = run_id

        return record

    async def create_or_get_run(
        self,
        *,
        mode: RunMode,
        draft_id: str | None,
        idempotency_key: str | None,
    ) -> tuple[RunRecord, bool]:
        if not idempotency_key:
            return await self.create_run(mode=mode, draft_id=draft_id), True

        async with self._lock:
            existing_id = self._idempotency.get(idempotency_key)
            if existing_id:
                record = self._runs.get(existing_id)
                if record and record.status != "failed":
                    return record, False
                if record and record.status == "failed":
                    self._idempotency.pop(idempotency_key, None)
                if not record:
                    self._idempotency.pop(idempotency_key, None)

        record = await self.create_run(
            mode=mode,
            draft_id=draft_id,
            idempotency_key=idempotency_key,
        )
        return record, True

    async def get(self, run_id: str) -> RunRecord | None:
        async with self._lock:
            return self._runs.get(run_id)

    async def update(
        self,
        run_id: str,
        *,
        status: RunStatus | None = None,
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
            now = datetime.utcnow().isoformat()
            record.updated_at = now
            if status:
                record.status = status
            if poster_id is not None:
                record.poster_id = poster_id
            if error_message is not None:
                record.error_message = error_message
            if ingestion_response is not None:
                record.ingestion_response = ingestion_response
            if session_id is not None:
                record.session_id = session_id

        if record.run_dir:
            run_dir = await ensure_run_dir_async(record.run_id)
            await write_json(run_dir / "run.json", record.to_dict())
            await append_event(
                run_dir,
                {
                    "type": "run_updated",
                    "payload": {
                        "status": record.status,
                        "poster_id": record.poster_id,
                        "error_message": record.error_message,
                    },
                },
            )

            if (
                record.status in {"compiled", "failed", "duplicate", "rejected"}
                and previous_status != record.status
            ):
                metrics = await summarize_search_metrics(run_dir)
                run_metrics = _build_run_metrics(record, metrics)
                await write_json(run_dir / "run_metrics.json", run_metrics)
                await append_event(
                    run_dir,
                    {
                        "type": "run_completed",
                        "payload": {
                            "status": record.status,
                            "duration_seconds": _duration_seconds(record),
                            "error_message": record.error_message,
                            "metrics": metrics,
                        },
                    },
                )

        return record

    async def append_event(self, run_id: str, event: dict[str, Any]) -> None:
        record = await self.get(run_id)
        if not record or not record.run_dir:
            return
        run_dir = await ensure_run_dir_async(record.run_id)
        await append_event(run_dir, event)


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
