/**
 * HTML escaping helpers tailored for the SEO surface.
 *
 * `escapeHtml(value)` matches Python `html.escape(s, quote=False)` —
 *   replaces `&`, `<`, `>`.
 * `escapeHtmlAttribute(value)` matches Python `html.escape(s, quote=True)` —
 *   also replaces `"` and `'` so the result is safe inside `"..."`
 *   attribute values.
 *
 * Kept tiny and explicit because the SEO HTML goes directly into
 * crawler-indexed documents; framework-introduced escape differences
 * would invalidate the byte-exact snapshot contract.
 */

export function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

export function escapeHtmlAttribute(value: string): string {
  return escapeHtml(value)
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#x27;");
}
