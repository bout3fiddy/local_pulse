/**
 * IndexNow key-path helpers.
 *
 * Exposes only the key and key-path resolvers so the verification file
 * endpoint can respond; the submission/retry code was deleted in WP-01.
 */

const INDEXNOW_DEFAULT_KEY_PATH = "/indexnow-key.txt";

/** Return the configured IndexNow key (trimmed), or null when unset. */
export function getIndexNowKey(): string | null {
  const raw = (process.env.INDEXNOW_KEY ?? "").trim();
  return raw.length > 0 ? raw : null;
}

/** Return the key-file path (ensuring a leading slash). */
export function getIndexNowKeyPath(): string {
  const configured = (process.env.INDEXNOW_KEY_PATH ?? "").trim();
  if (!configured) return INDEXNOW_DEFAULT_KEY_PATH;
  return configured.startsWith("/") ? configured : `/${configured}`;
}
