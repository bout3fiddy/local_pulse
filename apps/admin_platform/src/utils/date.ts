const AMS_TIMEZONE = 'Europe/Amsterdam';
const ISO_WEEKDAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

export function formatDayLabel(value: string): string {
  const date = new Date(value);
  return new Intl.DateTimeFormat('nl-NL', {
    timeZone: AMS_TIMEZONE,
    month: 'short',
    day: '2-digit',
  }).format(date);
}

export function formatFullDate(value: string): string {
  const date = new Date(value);
  return new Intl.DateTimeFormat('nl-NL', {
    timeZone: AMS_TIMEZONE,
    year: 'numeric',
    month: 'short',
    day: '2-digit',
  }).format(date);
}

export function formatWeekdayName(value: string, style: 'short' | 'long' = 'short'): string {
  const date = new Date(value);
  return new Intl.DateTimeFormat('nl-NL', {
    timeZone: AMS_TIMEZONE,
    weekday: style,
  }).format(date);
}

export function formatDateTime(value: string): string {
  const date = new Date(value);
  return new Intl.DateTimeFormat('nl-NL', {
    timeZone: AMS_TIMEZONE,
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

export function formatRelativeTime(value: string): string {
  const target = new Date(value).getTime();
  const now = Date.now();
  const diffSeconds = Math.round((target - now) / 1000);
  const absSeconds = Math.abs(diffSeconds);

  const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });
  if (absSeconds < 60) {
    return rtf.format(diffSeconds, 'second');
  }
  const diffMinutes = Math.round(diffSeconds / 60);
  if (Math.abs(diffMinutes) < 60) {
    return rtf.format(diffMinutes, 'minute');
  }
  const diffHours = Math.round(diffMinutes / 60);
  if (Math.abs(diffHours) < 24) {
    return rtf.format(diffHours, 'hour');
  }
  const diffDays = Math.round(diffHours / 24);
  return rtf.format(diffDays, 'day');
}

export function formatWeekdayLabel(weekday: number): string {
  const index = Math.max(1, Math.min(7, Math.round(weekday))) - 1;
  return ISO_WEEKDAY_LABELS[index] ?? '—';
}

export function formatHourLabel(hour: number): string {
  const normalized = Math.max(0, Math.min(23, Math.round(hour)));
  return `${String(normalized).padStart(2, '0')}:00`;
}
