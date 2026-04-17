/**
 * Text normalization utilities. Port of `shared/text_utils.py`.
 */

const QUOTE_CHARS = new Set(["'", '"']);
const QUOTED_VALUE_MIN_LENGTH = 2;

/**
 * Remove balanced wrapping single/double quotes and surrounding whitespace.
 * Returns the stripped inner content, or an empty string when nothing
 * meaningful remains after stripping.
 */
export function stripWrappingQuotes(value: string): string {
  let normalized = value.trim();
  if (
    normalized.length >= QUOTED_VALUE_MIN_LENGTH &&
    normalized[0] === normalized[normalized.length - 1] &&
    QUOTE_CHARS.has(normalized[0])
  ) {
    normalized = normalized.slice(1, -1).trim();
  }
  return normalized;
}

/**
 * Lowercase and strip an email address. Returns null when the result is empty.
 */
export function normalizeEmail(email: string): string | null {
  const normalized = email.toLowerCase().trim();
  return normalized.length > 0 ? normalized : null;
}
