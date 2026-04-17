/**
 * Route-prefix helpers. Port of `shared/route_prefix.py`.
 */

export function normalizeRoutePrefix(prefix: string): string | null {
  const cleaned = prefix.trim();
  if (!cleaned || cleaned === "/") {
    return null;
  }
  const withLeading = cleaned.startsWith("/") ? cleaned : `/${cleaned}`;
  return withLeading.replace(/\/+$/, "");
}
