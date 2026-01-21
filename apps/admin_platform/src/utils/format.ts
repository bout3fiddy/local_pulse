const NUMBER_FORMATTER = new Intl.NumberFormat('en-IN');
const COMPACT_FORMATTER = new Intl.NumberFormat('en-IN', {
  notation: 'compact',
  maximumFractionDigits: 1,
});
const CURRENCY_FORMATTER = new Intl.NumberFormat('en-US', {
  style: 'currency',
  currency: 'USD',
  maximumFractionDigits: 2,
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
  const formatter = new Intl.NumberFormat('en-IN', {
    style: 'percent',
    maximumFractionDigits: digits,
  });
  return formatter.format(value);
}

export function formatPercentValue(value?: number | null, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '--';
  }
  // For clean integer percentages, omit decimal
  const rounded = Math.round(value * 10) / 10;
  if (Number.isInteger(rounded)) {
    return `${Math.round(value)}%`;
  }
  return `${value.toFixed(digits)}%`;
}

export function formatCurrency(value?: number | null): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '--';
  }
  return CURRENCY_FORMATTER.format(value);
}
