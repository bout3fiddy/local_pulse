/**
 * Cross-domain lifecycle status constants.
 *
 * Trimmed port of `shared/status_constants.py`. The enrichment-era poster
 * statuses (`enriched`, `pending`, `rejected`) and the removed draft
 * `processing` state were dead in Python too — only `compiled` is written
 * by the synchronous publish path (`publish_service.py:361`). Per
 * `AGENTS.md` the draft state machine is `uploading → ready | failed`.
 */

export const POSTER_STATUS_COMPILED = "compiled";

export const DRAFT_SIGNED_URL_TTL_SECONDS = 900;
export const AVATAR_SIGNED_URL_TTL_SECONDS = 3600;

export const DRAFTS_PAGE_LIMIT = 50;
