"""Tool handlers for Local Pulse MCP.

This module is now a backward-compatible re-export surface.
Implementations live in:
  - local_pulse.mcp.repositories.ingest_run_repository (run persistence)
  - local_pulse.mcp.repositories.draft_repository (draft persistence)
  - local_pulse.mcp.services.ingest_policy (pure validation/directives)
  - local_pulse.mcp.services.ingest_apply_service (media preparation, upload)
"""

import logging

import asyncpg  # noqa: F401 -- tests monkeypatch this attribute

from local_pulse.mcp.repositories.draft_repository import (
    PUBLISHABLE_POSTER_STATUSES as PUBLISHABLE_POSTER_STATUSES,  # noqa: F401
)
from local_pulse.mcp.repositories.draft_repository import (
    _safe_poster_id_from_metadata as _safe_poster_id_from_metadata,  # noqa: F401
)
from local_pulse.mcp.repositories.draft_repository import (
    compute_draft_publishability as _compute_draft_publishability,  # noqa: F401
)
from local_pulse.mcp.repositories.draft_repository import (
    event_url_for_poster as _event_url_for_poster,  # noqa: F401
)
from local_pulse.mcp.repositories.draft_repository import (
    fetch_draft_media_rows as _fetch_draft_media_rows,  # noqa: F401
)
from local_pulse.mcp.repositories.draft_repository import (
    fetch_poster_runtime_state as _fetch_poster_runtime_state,  # noqa: F401
)
from local_pulse.mcp.repositories.draft_repository import (
    persist_ingest_run_and_draft_state as _persist_ingest_run_and_draft_state,  # noqa: F401
)
from local_pulse.mcp.repositories.draft_repository import (
    save_draft_processing_state as _save_draft_processing_state,  # noqa: F401
)
from local_pulse.mcp.repositories.draft_repository import (
    sync_processing_run_from_poster_state as _sync_processing_run_from_poster_state,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    INGEST_RUN_RETURN_COLUMNS as INGEST_RUN_RETURN_COLUMNS,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    MCP_INGEST_RUNS_MIGRATION_ID as MCP_INGEST_RUNS_MIGRATION_ID,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    RUN_STATUS_COMPILED as RUN_STATUS_COMPILED,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    RUN_STATUS_DUPLICATE as RUN_STATUS_DUPLICATE,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    RUN_STATUS_FAILED as RUN_STATUS_FAILED,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    RUN_STATUS_PROCESSING as RUN_STATUS_PROCESSING,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    RUN_STATUS_QUEUED as RUN_STATUS_QUEUED,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    RUN_STATUS_REJECTED as RUN_STATUS_REJECTED,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    TERMINAL_RUN_STATUSES as TERMINAL_RUN_STATUSES,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    IngestRunStore as IngestRunStore,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    IngestRunUpdateFields as IngestRunUpdateFields,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    _ingest_schema_drift_error as _ingest_schema_drift_error,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    _ingest_schema_missing_error as _ingest_schema_missing_error,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    _map_ingest_schema_error as _map_ingest_schema_error,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    _raise_mapped_ingest_schema_error as _raise_mapped_ingest_schema_error,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    create_ingest_run as _create_ingest_run,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    fetch_ingest_run_by_idempotency as _fetch_ingest_run_by_idempotency,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    fetch_ingest_run_for_owner as _fetch_ingest_run_for_owner,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    serialize_ingest_run_row as _serialize_ingest_run_row,  # noqa: F401
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    update_ingest_run as _update_ingest_run,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    DraftMediaSpec as DraftMediaSpec,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    IngestionUploadInputs as IngestionUploadInputs,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    ResolvedMediaUpload as ResolvedMediaUpload,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    _build_upload_file as _build_upload_file,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    _create_draft_media_read_url as _create_draft_media_read_url,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    _download_draft_media_bytes as _download_draft_media_bytes,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    _filename_for_storage_path as _filename_for_storage_path,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    _normalize_draft_media_storage_path as _normalize_draft_media_storage_path,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    _parse_storage_uri as _parse_storage_uri,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    _upload_filename_for_media as _upload_filename_for_media,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    build_ingestion_upload_inputs as _build_ingestion_upload_inputs,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    build_prepare_media_specs as _build_prepare_media_specs,  # noqa: F401
)
from local_pulse.mcp.services.ingest_apply_service import (
    invoke_ingestion_upload as _invoke_ingestion_upload,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    HTTP_STATUS_BAD_REQUEST as HTTP_STATUS_BAD_REQUEST,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    INGEST_DIRECTIVES_FIRST_CALL as INGEST_DIRECTIVES_FIRST_CALL,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    INGEST_DIRECTIVES_UPDATED_AT as INGEST_DIRECTIVES_UPDATED_AT,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    INGEST_DIRECTIVES_VERSION as INGEST_DIRECTIVES_VERSION,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    _expected_prompt_hashes as _expected_prompt_hashes,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    _infer_system_error_code as _infer_system_error_code,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    _normalize_iso_datetime_hint as _normalize_iso_datetime_hint,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import _prompt_hash as _prompt_hash  # noqa: F401
from local_pulse.mcp.services.ingest_policy import (
    _prompt_receipts_expected_from_bundle as _prompt_receipts_expected_from_bundle,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    build_apply_fix_suggestions as _build_apply_fix_suggestions,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    build_dedupe_venue_city_hint as _build_dedupe_venue_city_hint,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    build_directives_blockers as _build_directives_blockers,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    build_directives_warnings as _build_directives_warnings,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    build_ingest_response as _build_ingest_response,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    build_research_blockers as _build_research_blockers,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    build_research_context as _build_research_context,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    build_stage0_contract_validation as _build_stage0_contract_validation,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    cached_ingest_directives_payload as _cached_ingest_directives_payload,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    caller_blockers_for_ingestion_http_error as _caller_blockers_for_ingestion_http_error,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    coalesce_non_empty as _coalesce_non_empty,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import dedupe_strings as _dedupe_strings  # noqa: F401
from local_pulse.mcp.services.ingest_policy import (
    extract_research_urls as _extract_research_urls,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    extract_stage0_dedupe_hints as _extract_stage0_dedupe_hints,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    ingest_done_criteria as _ingest_done_criteria,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    normalize_vision_provenance as _normalize_vision_provenance,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    primary_blocking_reason as _primary_blocking_reason,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    recommended_ingest_sequence as _recommended_ingest_sequence,  # noqa: F401
)
from local_pulse.mcp.services.ingest_policy import (
    validate_vision_result_contract as _validate_vision_result_contract,  # noqa: F401
)
from local_pulse.shared.entity_limits import (
    MAX_VENUE_NAME_LENGTH as MAX_VENUE_NAME_LENGTH,  # noqa: F401
)
from local_pulse.shared.settings import settings as settings  # noqa: F401
from local_pulse.shared.status_constants import (
    DRAFT_STATUS_READY as DRAFT_STATUS_READY,  # noqa: F401
)

logger = logging.getLogger(__name__)
