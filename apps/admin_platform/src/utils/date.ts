const AMS_TIMEZONE = 'Europe/Amsterdam';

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
