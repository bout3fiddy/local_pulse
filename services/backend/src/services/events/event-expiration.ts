/**
 * Shared event-expiration helpers. Port of
 * `src/local_pulse/public_runtime/utils/event_expiration.py`.
 */

export const EXPIRED_EVENT_GRACE_DAYS = 7;

function toDate(value: Date | string | null | undefined): Date | null {
  if (value === null || value === undefined) return null;
  if (value instanceof Date) return new Date(value.getTime());
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function latestEventOccurrence(
  eventDatetime: Date | string | null | undefined,
  eventDatetimes: readonly (Date | string | null | undefined)[] | null,
): Date | null {
  const candidates: Date[] = [];
  const primary = toDate(eventDatetime);
  if (primary) candidates.push(primary);
  for (const dt of eventDatetimes ?? []) {
    const parsed = toDate(dt);
    if (parsed) candidates.push(parsed);
  }
  if (candidates.length === 0) return null;
  return candidates.reduce((acc, cur) => (cur > acc ? cur : acc));
}

export function expirationCutoff(now?: Date): Date {
  const ref = now ?? new Date();
  return new Date(ref.getTime() - EXPIRED_EVENT_GRACE_DAYS * 24 * 60 * 60 * 1000);
}

export function isEventExpired(
  eventDatetime: Date | string | null | undefined,
  eventDatetimes: readonly (Date | string | null | undefined)[] | null = null,
  now?: Date,
): boolean {
  const latest = latestEventOccurrence(eventDatetime, eventDatetimes);
  if (latest === null) return false;
  return latest < expirationCutoff(now);
}
