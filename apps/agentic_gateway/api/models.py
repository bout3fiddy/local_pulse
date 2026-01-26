"""Pydantic models for agentic gateway API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

RunStatus = Literal["queued", "processing", "compiling", "compiled", "failed"]
RunMode = Literal["agentic", "manual"]


class RunStatusResponse(BaseModel):
    run_id: str
    status: RunStatus
    mode: RunMode
    created_at: str
    updated_at: str
    draft_id: str | None = None
    poster_id: str | None = None
    error_message: str | None = None
    session_id: str | None = None
    ingestion_response: dict[str, Any] | None = None


class IngestResponse(BaseModel):
    run_id: str
    status: RunStatus
    draft_id: str | None = None
    mode: RunMode


class ErrorResponse(BaseModel):
    detail: str = Field(..., description="Error message")
