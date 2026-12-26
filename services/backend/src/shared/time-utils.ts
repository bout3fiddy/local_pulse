/**
 * Time parsing helpers.
 *
 * Event rows carry Europe/Amsterdam-zoned ISO strings. Postgres may
 * return them as `Date` objects (when the column is TIMESTAMPTZ) or as
 * strings. Callers need a uniform `Date | null` result without throwing
 * on the occasional malformed legacy row.
 */

/** True for a bare `YYYY-MM-DD`, how events without a known start time read. */
export function isDateOnly(value: string | null | undefined): boolean {
  return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value);
}

export function parseIsoToDate(
  value: string | Date | null | undefined,
): Date | null {
  if (value === null || value === undefined) return null;
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }
  const raw = String(value).trim();
  if (raw.length === 0) return null;
  if (isDateOnly(raw)) return new Date(`${raw}T00:00:00Z`);
  const hasTz = /[zZ]$|[+-]\d\d:?\d\d$/.test(raw);
  const parsed = new Date(hasTz ? raw : `${raw}Z`);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}
