/**
 * RFC 9110 §12.5.1 Accept-header content negotiation.
 *
 * `pickRepresentation(acceptHeader, offered)` returns the best offered
 * representation for the client's preferences, or `null` when the client's
 * `Accept` header is present but excludes everything we offer.
 *
 * Matching rules:
 * - q-values default to 1.0; `q=0` explicitly excludes.
 * - Specificity: `type/subtype` > `type/{wildcard}` > `{wildcard}/{wildcard}`
 *   (RFC 9110 §12.5.1).
 * - Offered types may carry parameters (e.g. `text/markdown; variant=GFM`);
 *   matching is by type/subtype only — we do not enforce param-level
 *   constraints from the client.
 * - Absent / empty header → return the first offered type (server's default).
 */

export interface ParsedAcceptEntry {
  readonly type: string;
  readonly subtype: string;
  readonly q: number;
  readonly specificity: 0 | 1 | 2;
}

function parseQ(value: string): number {
  const n = Number.parseFloat(value);
  if (!Number.isFinite(n)) return 1;
  if (n < 0) return 0;
  if (n > 1) return 1;
  return n;
}

export function parseAcceptHeader(header: string | null): ParsedAcceptEntry[] {
  if (!header) return [];
  const entries: ParsedAcceptEntry[] = [];
  for (const part of header.split(",")) {
    const segments = part.split(";").map((s) => s.trim()).filter(Boolean);
    if (segments.length === 0) continue;
    const media = segments[0]!;
    const slash = media.indexOf("/");
    let type: string;
    let subtype: string;
    if (media === "*") {
      type = "*";
      subtype = "*";
    } else if (slash < 0) {
      continue;
    } else {
      type = media.slice(0, slash).trim().toLowerCase();
      subtype = media.slice(slash + 1).trim().toLowerCase();
      if (!type || !subtype) continue;
    }
    let q = 1;
    for (let i = 1; i < segments.length; i++) {
      const param = segments[i]!;
      const eq = param.indexOf("=");
      if (eq < 0) continue;
      const key = param.slice(0, eq).trim().toLowerCase();
      const val = param.slice(eq + 1).trim();
      if (key === "q") q = parseQ(val);
    }
    const specificity: 0 | 1 | 2 =
      type === "*" ? 0 : subtype === "*" ? 1 : 2;
    entries.push({ type, subtype, q, specificity });
  }
  return entries;
}

function stripParams(mediaType: string): { type: string; subtype: string } | null {
  const semi = mediaType.indexOf(";");
  const bare = (semi >= 0 ? mediaType.slice(0, semi) : mediaType).trim().toLowerCase();
  const slash = bare.indexOf("/");
  if (slash < 0) return null;
  const type = bare.slice(0, slash);
  const subtype = bare.slice(slash + 1);
  if (!type || !subtype) return null;
  return { type, subtype };
}

function entryMatchesOffered(
  entry: ParsedAcceptEntry,
  offered: { type: string; subtype: string },
): boolean {
  if (entry.type === "*" && entry.subtype === "*") return true;
  if (entry.type === offered.type && entry.subtype === "*") return true;
  return entry.type === offered.type && entry.subtype === offered.subtype;
}

/**
 * Return the best offered representation for the client's Accept header.
 *
 * - Absent / empty header → `offered[0]` (server-chosen default).
 * - Present header: match each offered type against all Accept entries,
 *   take the most specific matching entry's q-value, and return the
 *   offered type with the highest q. Ties break by the order of `offered`.
 *   Any offered whose best matching entry has `q=0` is excluded.
 * - Present header with no matches (or all matches excluded via q=0) → `null`.
 */
export function pickRepresentation(
  header: string | null,
  offered: readonly string[],
): string | null {
  if (offered.length === 0) return null;
  if (!header || !header.trim()) return offered[0]!;
  const entries = parseAcceptHeader(header);
  if (entries.length === 0) return offered[0]!;

  let bestIndex = -1;
  let bestQ = -1;

  for (let i = 0; i < offered.length; i++) {
    const parsed = stripParams(offered[i]!);
    if (parsed === null) continue;
    let matchedQ = -1;
    let matchedSpecificity = -1;
    for (const entry of entries) {
      if (!entryMatchesOffered(entry, parsed)) continue;
      if (
        entry.specificity > matchedSpecificity ||
        (entry.specificity === matchedSpecificity && entry.q > matchedQ)
      ) {
        matchedQ = entry.q;
        matchedSpecificity = entry.specificity;
      }
    }
    if (matchedQ <= 0) continue;
    if (matchedQ > bestQ) {
      bestQ = matchedQ;
      bestIndex = i;
    }
  }

  return bestIndex >= 0 ? offered[bestIndex]! : null;
}
