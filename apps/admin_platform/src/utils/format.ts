const NUMBER_FORMATTER = new Intl.NumberFormat('nl-NL');
const COMPACT_FORMATTER = new Intl.NumberFormat('nl-NL', {
  notation: 'compact',
  maximumFractionDigits: 1,
});

export function formatNumber(value?: number | null): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '--';
  }
  return NUMBER_FORMATTER.format(value);
}

export function formatCompactNumber(value?: number | null): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '--';
  }
  return COMPACT_FORMATTER.format(value);
}

export function formatPercentRatio(value?: number | null, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '--';
  }
  const formatter = new Intl.NumberFormat('nl-NL', {
    style: 'percent',
    maximumFractionDigits: digits,
  });
  return formatter.format(value);
}

export function formatPercentValue(value?: number | null, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '--';
  }
  return `${value.toFixed(digits)}%`;
}
