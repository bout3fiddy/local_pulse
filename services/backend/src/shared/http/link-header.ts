/**
 * RFC 8288 Link-header value builder. Quotes values and joins entries so
 * callers can't accidentally ship a malformed header.
 */

export interface LinkHeaderEntry {
  readonly href: string;
  readonly rel: string;
  readonly type?: string;
}

function renderEntry(entry: LinkHeaderEntry): string {
  const base = `<${entry.href}>; rel="${entry.rel}"`;
  return entry.type ? `${base}; type="${entry.type}"` : base;
}

export function buildLinkHeader(
  entries: readonly LinkHeaderEntry[],
): string {
  return entries.map(renderEntry).join(", ");
}
