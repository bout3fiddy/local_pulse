export interface FormattedDate {
  month: string;
  day: number;
}

export interface DateBadgeData {
  isTba: boolean;
  date: FormattedDate | null;
}

export function formatSingleDate(isoString: string): FormattedDate {
  const date = new Date(isoString);
  const month = date.toLocaleDateString('en-US', { month: 'short' }).toUpperCase();
  const day = date.getDate();
  return { month, day };
}

export function getDateBadgeData(datetime: string | null): DateBadgeData {
  if (datetime) {
    const date = formatSingleDate(datetime);
    return {
      isTba: false,
      date,
    };
  }

  return {
    isTba: true,
    date: null,
  };
}

export function formatFullDate(isoString: string): string {
  const date = new Date(isoString);
  return date.toLocaleDateString('en-US', {
    weekday: 'long',
    year: 'numeric',
    month: 'long',
    day: 'numeric',
  });
}

export function formatCompactDate(isoString: string): string {
  const date = new Date(isoString);
  return date.toLocaleDateString('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    year: 'numeric',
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
  const date = new Date(dateStr);
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}
