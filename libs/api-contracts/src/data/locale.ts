/**
 * Shared locale-data loader for TS consumers.
 *
 * The JSON asset lives at `src/data/locale_data.v1.json`. Only the
 * functions needed by the TS surface are exposed here.
 */
import localeJson from "./locale_data.v1.json" with { type: "json" };

export interface CountryEntry {
  name: string;
  names: string[];
  currency: string;
  default_timezone: string;
  languages: string[];
}

export interface CurrencyEntry {
  symbol: string;
  name: string;
  decimal_places: number;
  symbol_before: boolean;
}

export interface LocaleData {
  schema_version: number;
  country_data: Record<string, CountryEntry>;
  currency_data: Record<string, CurrencyEntry>;
  street_indicators: Record<string, string[]>;
  articles: Record<string, string[]>;
  weekday_names: Record<string, Record<string, number>>;
  month_names: Record<string, string[]>;
  recurrence_keywords: Record<string, Record<string, string>>;
}

export const LOCALE_DATA: LocaleData = localeJson as unknown as LocaleData;
export const LOCALE_DATA_SCHEMA_VERSION = 1;
export const DEFAULT_UNKNOWN_COUNTRY_CURRENCY = "USD";
export const DEFAULT_UNKNOWN_COUNTRY_TIMEZONE = "UTC";

const COUNTRY_NAME_TO_CODE: Map<string, string> = new Map();
for (const [code, data] of Object.entries(LOCALE_DATA.country_data)) {
  for (const name of data.names) {
    COUNTRY_NAME_TO_CODE.set(name.toLowerCase(), code.toUpperCase());
  }
}

export function getCountryCode(nameOrCode: string): string | null {
  const upper = nameOrCode.trim().toUpperCase();
  if (LOCALE_DATA.country_data[upper]) return upper;
  return COUNTRY_NAME_TO_CODE.get(nameOrCode.trim().toLowerCase()) ?? null;
}

const COUNTRY_NAMES = new Intl.DisplayNames(["en"], { type: "region", fallback: "none" });

/** English name of an ISO 3166-1 alpha-2 country code, or null when it is not one. */
export function countryNameFromCode(code: string): string | null {
  if (!/^[A-Z]{2}$/.test(code) || code === "ZZ") return null;
  return COUNTRY_NAMES.of(code) ?? null;
}

export function getCurrencyForCountry(countryCode: string): string | null {
  const entry = LOCALE_DATA.country_data[countryCode.toUpperCase()];
  return entry ? entry.currency : null;
}

/**
 * Resolve a (possibly unknown) city/country string into its locale entry.
 * Best-effort only: returns null when nothing matches so callers can fall
 * back to the defaults above.
 */
export function resolveLocale(
  city?: string | null,
): { country_code: string; country: CountryEntry; currency: CurrencyEntry } | null {
  if (!city) return null;
  const code = getCountryCode(city);
  if (!code) return null;
  const country = LOCALE_DATA.country_data[code];
  if (!country) return null;
  const currency = LOCALE_DATA.currency_data[country.currency];
  if (!currency) return null;
  return { country_code: code, country, currency };
}
