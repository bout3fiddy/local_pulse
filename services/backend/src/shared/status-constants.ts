/**
 * Cross-domain lifecycle status constants.
 *
 * Only `compiled` is written by the synchronous publish path; the
 * enrichment-era poster statuses (`enriched`, `pending`, `rejected`) and
 * the `processing` draft state are gone. The draft state machine is
 * `uploading → ready | failed` (see AGENTS.md).
 */

export const POSTER_STATUS_COMPILED = "compiled";

export const DRAFT_SIGNED_URL_TTL_SECONDS = 900;
export const AVATAR_SIGNED_URL_TTL_SECONDS = 3600;

export const DRAFTS_PAGE_LIMIT = 1000;
