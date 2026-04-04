export type PricingPayload = {
  free?: boolean;
  amount?: number | string;
  min?: number | string;
  max?: number | string;
  currency?: string;
  details?: string;
};

export const CURRENCY_SYMBOLS: Record<string, string> = {
  EUR: '€',
  USD: '$',
  GBP: '£',
};
const DEFAULT_CURRENCY_SYMBOL = '$';

function getCurrencyPrefix(currency?: string | null): string {
  const currencyCode = currency?.toUpperCase().trim();
  return currencyCode
    ? CURRENCY_SYMBOLS[currencyCode] || `${currencyCode} `
    : DEFAULT_CURRENCY_SYMBOL;
}

function coerceNumber(value: unknown): number | null {
  if (typeof value === 'number' && !Number.isNaN(value)) return value;
  if (typeof value === 'string') {
    const parsed = Number(value);
    return Number.isNaN(parsed) ? null : parsed;
  }
  return null;
}

export function formatPricingPayload(payload: PricingPayload): string | null {
  const currencyPrefix = getCurrencyPrefix(payload.currency ?? null);

  const amount = coerceNumber(payload.amount);
  const min = coerceNumber(payload.min);
  const max = coerceNumber(payload.max);
  const details = typeof payload.details === 'string' ? payload.details.trim() : '';

  if (payload.free === true) return 'FREE';
  if (amount !== null && amount > 0) return `${currencyPrefix}${amount}`;
  if (min !== null && max !== null && (min > 0 || max > 0)) {
    return `${currencyPrefix}${min} - ${currencyPrefix}${max}`;
  }
  if (min !== null && (max === null || max === min) && min > 0) {
    return `${currencyPrefix}${min}`;
  }
  if (details) return details;
  if (amount !== null) return `${currencyPrefix}${amount}`;
  if (min !== null && max !== null) return `${currencyPrefix}${min} - ${currencyPrefix}${max}`;
  if (min !== null) return `${currencyPrefix}${min}`;
  return null;
}
