/**
 * Pricing parsing + normalization. Port of
 * `src/local_pulse/pipeline/parsing/pricing_utils.py` + the summary
 * projection in `public_runtime/utils/pricing.py`.
 *
 * `parseRawPricing` accepts the historical zoo of shapes (string / list /
 * dict) and produces a normalized dict; `normalizePricing` strips nulls and
 * enforces the `free` / `amount` / `min+max` canonical key set.
 *
 * `buildPricingSummary` extracts the numeric slice used on
 * `EventSummary.pricing`.
 */
import { getSettings } from "../../config/env";

// Symbol → ISO currency code. The full Python `CURRENCY_DATA` is a ~150
// entry table; we inline the subset that feeds the pricing regex so the
// numeric output matches for common currencies. Anything unknown falls
// back to the runtime default.
const CURRENCY_SYMBOL_MAP: Readonly<Record<string, string>> = {
  "€": "EUR",
  "$": "USD",
  "£": "GBP",
  "¥": "JPY",
  "₩": "KRW",
  "₹": "INR",
  "₺": "TRY",
  "₴": "UAH",
  "₽": "RUB",
  "₦": "NGN",
  "₱": "PHP",
  "฿": "THB",
  "₫": "VND",
  "₪": "ILS",
  "﷼": "SAR",
  "R$": "BRL",
  "C$": "CAD",
  "A$": "AUD",
  "HK$": "HKD",
  "S$": "SGD",
  "NZ$": "NZD",
  "MX$": "MXN",
  "kr": "SEK",
  "CHF": "CHF",
  "Rp": "IDR",
  "RM": "MYR",
  "Kč": "CZK",
  "zł": "PLN",
};

const SYMBOL_BY_CURRENCY: Readonly<Record<string, string>> = (() => {
  const m: Record<string, string> = {};
  for (const [sym, code] of Object.entries(CURRENCY_SYMBOL_MAP)) {
    if (!(code in m)) m[code] = sym;
  }
  return m;
})();

// Matches `([symbol]) NNN[.,]N*` — mirrors the Python PRICE_PATTERN.
const PRICE_PATTERN =
  /([€$£¥₩₹₺₴₽₦₱฿₫₪﷼]|R\$|C\$|A\$|HK\$|S\$|NZ\$|MX\$|kr|CHF|Rp|RM|Kč|zł)?\s*(\d+[.,]?\d*)/i;

interface ParsedPriceToken {
  readonly amount: number;
  readonly symbol: string | null;
}

function parseToken(value: string): ParsedPriceToken | null {
  const match = PRICE_PATTERN.exec(value);
  if (!match) return null;
  const amountRaw = match[2];
  if (!amountRaw) return null;
  const amount = Number.parseFloat(amountRaw.replace(",", "."));
  if (!Number.isFinite(amount)) return null;
  return { amount, symbol: match[1] ?? null };
}

function extractTokens(values: readonly unknown[]): ParsedPriceToken[] {
  const out: ParsedPriceToken[] = [];
  for (const v of values) {
    if (typeof v !== "string") continue;
    const tok = parseToken(v);
    if (tok) out.push(tok);
  }
  return out;
}

function defaultCurrency(): string {
  return getSettings().locale.defaultCurrency;
}

function defaultCurrencySymbol(): string {
  return SYMBOL_BY_CURRENCY[defaultCurrency()] ?? "$";
}

function resolveCurrency(symbol: string | null): string {
  if (symbol && symbol in CURRENCY_SYMBOL_MAP) {
    return CURRENCY_SYMBOL_MAP[symbol]!;
  }
  if (!symbol && defaultCurrencySymbol() in CURRENCY_SYMBOL_MAP) {
    return CURRENCY_SYMBOL_MAP[defaultCurrencySymbol()]!;
  }
  return defaultCurrency();
}

// -----------------------------------------------------------------------
// normalizePricing
// -----------------------------------------------------------------------

export type NormalizedPricing = Record<string, unknown>;

function normalizeDictPricing(
  pricing: Record<string, unknown>,
): NormalizedPricing {
  const out: NormalizedPricing = {};

  if (pricing.free === true) {
    out.free = true;
    if (pricing.currency) out.currency = pricing.currency;
    return out;
  }

  const amount = pricing.amount;
  const min = pricing.min;
  const max = pricing.max;

  if (amount !== undefined && amount !== null) {
    out.amount = amount;
    if (pricing.currency) out.currency = pricing.currency;
  }
  if (min !== undefined && min !== null && max !== undefined && max !== null) {
    out.min = min;
    out.max = max;
    if (pricing.currency) out.currency = pricing.currency;
  }

  const details = pricing.details;
  if (typeof details === "string" && details.trim().length > 0) {
    out.details = details.trim();
  }

  return out;
}

export function normalizePricing(pricing: unknown): NormalizedPricing {
  if (pricing === null || pricing === undefined) return {};

  if (typeof pricing === "string") {
    const trimmed = pricing.trim();
    return trimmed ? { details: trimmed } : {};
  }

  if (Array.isArray(pricing)) {
    if (pricing.length === 0) return {};
    const details = pricing
      .filter((item) => item !== null && item !== undefined)
      .map((item) => String(item))
      .join(", ");
    return details ? { details } : {};
  }

  if (typeof pricing === "object") {
    return normalizeDictPricing(pricing as Record<string, unknown>);
  }

  return {};
}

// -----------------------------------------------------------------------
// parseRawPricing
// -----------------------------------------------------------------------

function buildFromTokens(
  tokens: ParsedPriceToken[],
  details: string,
): NormalizedPricing {
  if (tokens.length === 0) {
    return details ? { details } : {};
  }
  const symbol = tokens.find((t) => t.symbol !== null)?.symbol ?? null;
  const currency = resolveCurrency(symbol);
  const amounts = tokens.map((t) => t.amount);

  let out: NormalizedPricing;
  if (amounts.length === 1) {
    out = { amount: amounts[0], currency, details };
  } else {
    out = {
      min: Math.min(...amounts),
      max: Math.max(...amounts),
      currency,
      details,
    };
  }
  return normalizePricing(out);
}

function parseStringPricing(raw: string): NormalizedPricing {
  if (!raw || !raw.trim()) return {};
  const tok = parseToken(raw);
  if (tok) {
    return normalizePricing({
      amount: tok.amount,
      currency: resolveCurrency(tok.symbol),
      details: raw.trim(),
    });
  }
  if (raw.trim().toLowerCase().includes("free")) {
    return normalizePricing({ free: true, details: raw.trim() });
  }
  return { details: raw.trim() };
}

function parseListPricing(list: readonly unknown[]): NormalizedPricing {
  if (list.length === 0) return {};
  const tokens = extractTokens(list);
  const details = list
    .filter((item) => item !== null && item !== undefined && item !== "")
    .map((item) => String(item))
    .join(" | ");
  return buildFromTokens(tokens, details);
}

export function parseRawPricing(pricing: unknown): NormalizedPricing {
  if (typeof pricing === "string") {
    const stripped = pricing.trim();
    if (stripped.startsWith("{") || stripped.startsWith("[")) {
      try {
        const parsed = JSON.parse(stripped) as unknown;
        if (
          parsed !== null &&
          (typeof parsed === "object" || Array.isArray(parsed))
        ) {
          return parseRawPricing(parsed);
        }
      } catch {
        // Fall through to string parsing below.
      }
    }
    return parseStringPricing(pricing);
  }
  if (Array.isArray(pricing)) return parseListPricing(pricing);
  if (pricing !== null && typeof pricing === "object") {
    return normalizePricing(pricing);
  }
  return {};
}

// -----------------------------------------------------------------------
// buildPricingSummary — port of `public_runtime/utils/pricing.py`.
// -----------------------------------------------------------------------

function extractNumericSummary(pricing: Record<string, unknown>): NormalizedPricing {
  const summary: NormalizedPricing = {};
  const isFree = pricing.free === true;
  let hasNumeric = false;
  if (isFree) summary.free = true;

  if ("amount" in pricing) {
    const amount = pricing.amount;
    if (isFree || amount !== 0) {
      summary.amount = amount;
      hasNumeric = true;
    }
  }
  if ("min" in pricing && "max" in pricing) {
    const min = pricing.min;
    const max = pricing.max;
    if (isFree || !(min === 0 && max === 0)) {
      summary.min = min;
      summary.max = max;
      hasNumeric = true;
    }
  }
  if ("currency" in pricing && (hasNumeric || isFree)) {
    summary.currency = pricing.currency;
  }
  return summary;
}

export function buildPricingSummary(
  pricing: unknown,
): NormalizedPricing | null {
  if (pricing === null || pricing === undefined) return null;

  if (typeof pricing === "string") {
    const normalized = parseRawPricing(pricing);
    const summary = extractNumericSummary(
      normalized as Record<string, unknown>,
    );
    if (Object.keys(summary).length > 0) {
      if (pricing.toLowerCase().includes("free")) summary.free = true;
      return summary;
    }
    if (pricing.toLowerCase().includes("free")) return { free: true };
    return null;
  }

  const normalized = parseRawPricing(pricing);
  const summary = extractNumericSummary(normalized as Record<string, unknown>);
  return Object.keys(summary).length > 0 ? summary : null;
}
