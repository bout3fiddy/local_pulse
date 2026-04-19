/**
 * SSRF-safe fetch helper.
 *
 * - Uses `undici.fetch` with `redirect: 'manual'` so every hop is re-validated.
 * - Default max redirects: 3.
 * - Default timeout: 10s. Callers can raise via options.
 * - Default User-Agent: `LocalPulse/1.0`.
 */

import {
  fetch as undiciFetch,
  Headers as UndiciHeaders,
  type HeadersInit as UndiciHeadersInit,
  type RequestInit as UndiciInit,
} from "undici";

import { URLValidationError, validateUrlSafe } from "./ssrf";

export const DEFAULT_TIMEOUT_MS = 10_000;
export const DEFAULT_MAX_REDIRECTS = 3;
export const DEFAULT_USER_AGENT =
  "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36";

export interface SafeFetchOptions extends UndiciInit {
  readonly timeoutMs?: number;
  readonly maxRedirects?: number;
  readonly allowLocalUrls?: boolean;
}

/**
 * Resolve a `Location` header against the current hop. RFC 7231 allows
 * absolute URLs, `/`-prefixed paths, and relative references like
 * `../next` or `foo`. `new URL(location, base)` covers all three
 * correctly. The previous implementation only handled the `/`-prefixed
 * form and returned other relative values unchanged, so they'd fail
 * validation on the next loop even when they were valid RFC redirects.
 *
 * Exported for unit testing.
 */
export function resolveRedirectUrl(
  currentUrl: string,
  locationHeader: string,
): string {
  return new URL(locationHeader, currentUrl).toString();
}

function isRedirectStatus(status: number): boolean {
  return status === 301 || status === 302 || status === 303 || status === 307 || status === 308;
}

/**
 * Fetch *url* with SSRF validation on every redirect hop.
 * Throws URLValidationError on blocked hosts or redirect loops.
 */
export async function safeFetch(
  url: string,
  options: SafeFetchOptions = {},
): Promise<Response> {
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const maxRedirects = options.maxRedirects ?? DEFAULT_MAX_REDIRECTS;
  const allowLocalUrls = options.allowLocalUrls;

  let currentUrl = url;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    for (let redirectCount = 0; redirectCount <= maxRedirects; redirectCount += 1) {
      await validateUrlSafe(currentUrl, { allowLocalUrls });
      const headers = new UndiciHeaders(
        options.headers as UndiciHeadersInit | undefined,
      );
      if (!headers.has("User-Agent")) {
        headers.set("User-Agent", DEFAULT_USER_AGENT);
      }
      const response = await undiciFetch(currentUrl, {
        ...options,
        headers,
        redirect: "manual",
        signal: controller.signal,
      });
      if (!isRedirectStatus(response.status)) {
        return response as unknown as Response;
      }
      const location = response.headers.get("location");
      if (!location) {
        throw new URLValidationError(
          "Redirect response missing Location header",
        );
      }
      currentUrl = resolveRedirectUrl(currentUrl, location);
    }
    throw new URLValidationError(
      `Too many redirects (max ${maxRedirects}). Possible redirect loop.`,
    );
  } finally {
    clearTimeout(timer);
  }
}
