import { formatTime2Digit } from '@/utils/date';

const SOURCE_MIDNIGHT_PATTERN = /T00:00(?::00(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?$/i;

export function hasSourceMidnightTime(datetime: string): boolean {
  return SOURCE_MIDNIGHT_PATTERN.test(datetime);
}

export function formatEventTimeRange(datetime: string | null): string | null {
  if (!datetime) return null;
  const date = new Date(datetime);
  if (Number.isNaN(date.getTime())) return null;
  if (hasSourceMidnightTime(datetime)) return null;
  return formatTime2Digit(datetime);
}
