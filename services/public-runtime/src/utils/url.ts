export type ParamValue = string | number | boolean | null | undefined;
export type ParamRecord = Record<string, ParamValue>;

const URL_PATTERN = /^https?:\/\/[^\s/$.?#].[^\s]*$/i;

const DANGEROUS_URL_SCHEMES = ["javascript:", "data:", "vbscript:"];

/**
 * Strip dangerous schemes (javascript:, data:, vbscript:) from a URL.
 * Returns the trimmed URL or null if missing/blocked.
 */
export function safeUrl(url: string | undefined | null): string | null {
  if (!url) return null;
  const trimmed = url.trim();
  if (!trimmed) return null;
  const lower = trimmed.toLowerCase().replace(/\s/g, "");
  if (DANGEROUS_URL_SCHEMES.some((s) => lower.startsWith(s))) return null;
  return trimmed;
}

/**
 * Validates a URL string for correct format.
 * Returns null if valid, or an error message string if invalid.
 * Empty/whitespace-only strings are considered valid (returns null).
 */
export function validateUrlFormat(url: string): string | null {
  const trimmed = url.trim();
  if (!trimmed) return null;
  if (!trimmed.startsWith("http://") && !trimmed.startsWith("https://")) {
    return "URL must start with http:// or https://";
  }
  if (!URL_PATTERN.test(trimmed)) {
    return "Please enter a valid URL";
  }
  return null;
}

export function objectToSearchParams<T extends ParamRecord>(
  obj: T,
): URLSearchParams {
  const params = new URLSearchParams();

  for (const [key, value] of Object.entries(obj)) {
    if (value !== null && value !== undefined && value !== "") {
      params.set(key, String(value));
    }
  }

  return params;
}

export function objectToQueryString<T extends ParamRecord>(obj: T): string {
  const params = objectToSearchParams(obj);
  const queryString = params.toString();
  return queryString ? `?${queryString}` : "";
}

export function objectToParams<T extends ParamRecord>(
  obj: T,
): Record<string, string> {
  const result: Record<string, string> = {};

  for (const [key, value] of Object.entries(obj)) {
    if (value !== null && value !== undefined && value !== "") {
      result[key] = String(value);
    }
  }

  return result;
}
