/**
 * IndexNow key-path helpers.
 *
 * Narrow port of `src/local_pulse/public_runtime/services/indexnow_service.py`:
 * we keep the key and key-path resolvers so the verification file endpoint
 * can still respond, but drop the submission/retry code (deleted in WP-01).
 */

const INDEXNOW_DEFAULT_KEY_PATH = "/indexnow-key.txt";

/** Return the configured IndexNow key (trimmed), or null when unset. */
export function getIndexNowKey(): string | null {
  const raw = (process.env.INDEXNOW_KEY ?? "").trim();
  return raw.length > 0 ? raw : null;
}

/** Return the key-file path (ensuring a leading slash), matching Python. */
export function getIndexNowKeyPath(): string {
  const configured = (process.env.INDEXNOW_KEY_PATH ?? "").trim();
  if (!configured) return INDEXNOW_DEFAULT_KEY_PATH;
  return configured.startsWith("/") ? configured : `/${configured}`;
}
