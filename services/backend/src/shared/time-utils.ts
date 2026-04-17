/**
 * Time parsing helpers.
 *
 * Python event rows carry Europe/Amsterdam-zoned ISO strings. Postgres
 * may return them as `Date` objects (when the column is TIMESTAMPTZ) or
 * strings. Callers need a uniform `Date | null` result without throwing
 * on the occasional malformed legacy row.
 */

export function parseIsoToDate(
  value: string | Date | null | undefined,
): Date | null {
  if (value === null || value === undefined) return null;
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }
  const raw = String(value).trim();
  if (raw.length === 0) return null;
  const hasTz = /[zZ]$|[+-]\d\d:?\d\d$/.test(raw);
  const parsed = new Date(hasTz ? raw : `${raw}Z`);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}
