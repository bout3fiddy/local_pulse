/**
 * Seed blocklist of poster `sha256` digests known to be placeholder /
 * throwaway content.
 *
 * The 2026-04-24 ingest incident used two ImageMagick stub posters as
 * "any image will do" decoys to satisfy the publish-time poster
 * requirement on ~49 events:
 *
 *   - 200×200 grayscale JPEG (`magick -size 200x200 canvas:gray ...`)
 *   - 400×600 grayscale JPEG (`magick -size 400x600 canvas:gray ...`)
 *
 * We check the exact incident-replay fixtures into
 * `packages/lp-cli/test-fixtures/posters/` and seed their digests below
 * so the audit rejects the same bytes the next time an agent reaches for
 * the same shortcut. Re-encoding (different quality, dimensions) defeats
 * sha256-equality alone — that's vector 7's job (perceptual hashing) if
 * we ever ship it; for now we close the byte-equality hole.
 *
 * Keep this list small and high-confidence. False positives here cost
 * the user a brick-wall failure on a real poster.
 */
export const KNOWN_PLACEHOLDER_SHA256: ReadonlySet<string> = new Set<string>([
  // 200×200 grayscale stub from packages/lp-cli/test-fixtures/posters/tiny-grayscale.jpg
  "6fd3b6ef23db5963c8f9a193ef288c9e9765775b1be306a6f6b1459548e11f31",
  // 400×600 grayscale stub from packages/lp-cli/test-fixtures/posters/small-grayscale.jpg
  "6370b7435bd876e5440bd7b87bccbf0e5b5311e2ff2885c5e31c3e9fbb7ae294",
]);

/** True when `sha256Hex` matches a seeded placeholder digest. */
export function isKnownPlaceholderHash(sha256Hex: string): boolean {
  return KNOWN_PLACEHOLDER_SHA256.has(sha256Hex.toLowerCase());
}
