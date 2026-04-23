/**
 * Frontend HTTP timeouts. Default for JSON requests; upload variant
 * gives media uploads room to push large files over slow networks.
 */

export const API_DEFAULT_TIMEOUT_MS = 30_000;
export const API_UPLOAD_TIMEOUT_MS = 60_000;
