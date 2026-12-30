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
  INR: '₹',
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

/** Whole amounts stay bare ("12"); anything with cents gets both digits ("18.50"). */
function formatAmount(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(2);
}

/**
 * Display-ready pricing label used by every read-only event-page surface
 * (live `EventPage`, draft preview). Wraps `formatPricingPayload` and applies
 * the shared conventions:
 *   - `"Free"` when the payload is flagged free
 *   - `"From €15"` / `"From CHF 15"` when a single price leads with a symbol
 *     or ISO code (heuristic keeps prose like "U-pas tickets: €5" as-is)
 *   - ranges (`"€10 - €20"`) pass through unchanged
 *   - prose details pass through unchanged
 *
 * Returns `null` when there is nothing display-worthy so callers can render a
 * `<Show when={pricingLabel()}>` guard.
 */
export function formatPricingLabel(
  raw: PricingPayload | null | undefined,
): string | null {
  if (!raw || typeof raw !== 'object') return null;
  const formatted = formatPricingPayload(raw);
  if (!formatted) return null;
  if (formatted === 'FREE') return 'Free';
  if (formatted.includes(' - ')) return formatted;
  // Prepend "From" only for price-like strings (leading symbol or ISO code).
  // Prose like "U-pas tickets: €5" keeps its own copy.
  if (/^[\d€$£¥]|^[A-Z]{3}\s*\d/.test(formatted)) return `From ${formatted}`;
  return formatted;
}

export function formatPricingPayload(payload: PricingPayload): string | null {
  const currencyPrefix = getCurrencyPrefix(payload.currency ?? null);

  const amount = coerceNumber(payload.amount);
  const min = coerceNumber(payload.min);
  const max = coerceNumber(payload.max);
  const details = typeof payload.details === 'string' ? payload.details.trim() : '';

  if (payload.free === true) return 'FREE';
  if (amount !== null && amount > 0) return `${currencyPrefix}${formatAmount(amount)}`;
  if (min !== null && max !== null && (min > 0 || max > 0)) {
    return `${currencyPrefix}${formatAmount(min)} - ${currencyPrefix}${formatAmount(max)}`;
  }
  if (min !== null && (max === null || max === min) && min > 0) {
    return `${currencyPrefix}${formatAmount(min)}`;
  }
  if (details) return details;
  if (amount !== null) return `${currencyPrefix}${formatAmount(amount)}`;
  if (min !== null && max !== null) return `${currencyPrefix}${formatAmount(min)} - ${currencyPrefix}${formatAmount(max)}`;
  if (min !== null) return `${currencyPrefix}${formatAmount(min)}`;
  return null;
}
