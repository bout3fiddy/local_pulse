/**
 * Strict ISO-8601 date / datetime parser shared by REST (`GET /api/events`)
 * and MCP (`localpulse.events.list`).
 */

const ISO_DATE_RE =
  /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$/;

/**
 * Parse a `YYYY-MM-DD` or full ISO-8601 datetime string into a `Date`.
 * When `inclusiveDateEnd` is true and the input is date-only (`YYYY-MM-DD`),
 * returns the exclusive upper bound (start of the next UTC day) so
 * `date_to=2026-05-01` includes all events on `2026-05-01`.
 *
 * Returns `null` on invalid format or impossible calendar dates (e.g. `2026-02-30`).
 */
export function parseIsoDateParam(
  raw: string | null | undefined,
  opts: { inclusiveDateEnd?: boolean } = {},
): Date | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  const match = ISO_DATE_RE.exec(trimmed);
  if (!match) return null;

  const [, yStr, moStr, dStr, hStr, miStr, sStr, tz] = match;
  const y = Number.parseInt(yStr!, 10);
  const mo = Number.parseInt(moStr!, 10);
  const d = Number.parseInt(dStr!, 10);
  const isDateOnly = hStr === undefined;
  const h = isDateOnly ? 0 : Number.parseInt(hStr!, 10);
  const mi = miStr === undefined ? 0 : Number.parseInt(miStr, 10);
  const s = sStr === undefined ? 0 : Number.parseInt(sStr, 10);

  if (mo < 1 || mo > 12 || d < 1 || d > 31 || h > 23 || mi > 59 || s > 59) {
    return null;
  }

  const calendarCheck = new Date(Date.UTC(y, mo - 1, d));
  if (
    calendarCheck.getUTCFullYear() !== y ||
    calendarCheck.getUTCMonth() + 1 !== mo ||
    calendarCheck.getUTCDate() !== d
  ) {
    return null;
  }

  if (isDateOnly) {
    const dayOffset = opts.inclusiveDateEnd ? 1 : 0;
    return new Date(Date.UTC(y, mo - 1, d + dayOffset, 0, 0, 0));
  }

  if (tz === undefined) {
    return new Date(Date.UTC(y, mo - 1, d, h, mi, s));
  }
  const parsed = new Date(trimmed);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}
