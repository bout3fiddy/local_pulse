export interface FormattedDate {
  month: string;
  day: number;
}

export interface DateBadgeData {
  isTba: boolean;
  isMultiDate: boolean;
  isSameMonthRange: boolean;
  dates: FormattedDate[];
}

function parseIsoDateParts(isoString: string): { year: number; month: number; day: number } | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoString);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (!Number.isFinite(year) || !Number.isFinite(month) || !Number.isFinite(day)) return null;
  if (month < 1 || month > 12) return null;
  if (day < 1 || day > 31) return null;
  return { year, month, day };
}

function toUtcDateForDisplay(isoString: string): Date {
  const parts = parseIsoDateParts(isoString);
  if (parts) {
    return new Date(Date.UTC(parts.year, parts.month - 1, parts.day));
  }

  const parsed = new Date(isoString);
  if (!Number.isNaN(parsed.getTime())) return parsed;

  const fallbackParts = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoString);
  if (fallbackParts) {
    return new Date(
      Date.UTC(Number(fallbackParts[1]), Number(fallbackParts[2]) - 1, Number(fallbackParts[3]))
    );
  }

  return parsed;
}

export function formatSingleDate(isoString: string): FormattedDate {
  const date = toUtcDateForDisplay(isoString);
  const month = date
    .toLocaleDateString('en-US', { month: 'short', timeZone: 'UTC' })
    .toUpperCase();
  const day = date.getUTCDate();
  return { month, day };
}

function sortDateStrings(values: string[]): string[] {
  const parsed = values
    .map((value) => ({ value, parsed: new Date(value) }))
    .filter((item) => !Number.isNaN(item.parsed.getTime()))
    .sort((a, b) => a.parsed.getTime() - b.parsed.getTime());

  return parsed.map((item) => item.value);
}

export function getDateBadgeData(
  datetime: string | null,
  datetimes: string[] | null
): DateBadgeData {
  if (datetimes && datetimes.length > 1) {
    const sorted = sortDateStrings(datetimes);
    if (sorted.length > 1) {
      const first = formatSingleDate(sorted[0]);
      const last = formatSingleDate(sorted[sorted.length - 1]);
      return {
        isTba: false,
        isMultiDate: true,
        isSameMonthRange: first.month === last.month,
        dates: [first, last],
      };
    }
  }

  if (datetime) {
    const date = formatSingleDate(datetime);
    return {
      isTba: false,
      isMultiDate: false,
      isSameMonthRange: false,
      dates: [date],
    };
  }

  return {
    isTba: true,
    isMultiDate: false,
    isSameMonthRange: false,
    dates: [],
  };
}

export function formatFullDate(isoString: string): string {
  const date = toUtcDateForDisplay(isoString);
  return date.toLocaleDateString('en-US', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
    timeZone: 'UTC',
  });
}

export function formatCompactDate(isoString: string): string {
  const date = toUtcDateForDisplay(isoString);
  return date.toLocaleDateString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

export function formatTime(isoString: string): string {
  const date = new Date(isoString);
  return date.toLocaleTimeString('en-US', {
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function formatTime2Digit(isoString: string): string {
  const date = new Date(isoString);
  return date.toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatShortDate(dateStr: string | null): string {
  if (!dateStr) return '';
  const date = toUtcDateForDisplay(dateStr);
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
}

/** Convert an ISO datetime string to the YYYY-MM-DDTHH:mm format expected by <input type="datetime-local">. */
export function toDatetimeLocalValue(iso: string | null | undefined): string {
  if (!iso) return '';
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}T${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
  } catch { return ''; }
}

/** Interpret a datetime-local value as UTC and return an ISO-8601 string. */
export function fromDatetimeLocalValue(value: string | null | undefined): string | null {
  if (!value) return null;
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?$/.exec(value);
  if (!match) return null;

  const [, year, month, day, hour, minute] = match;
  return new Date(
    Date.UTC(
      Number(year),
      Number(month) - 1,
      Number(day),
      Number(hour),
      Number(minute),
    ),
  ).toISOString();
}
