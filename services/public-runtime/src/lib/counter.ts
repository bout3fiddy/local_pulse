/**
 * Anonymous daily totals: tells the server that something happened, in which
 * city and through which source. No cookie or visitor id. The source lives in
 * memory and is gone when the page closes.
 *
 * `?count=off` stops counting in this browser (for the team's own visits),
 * `?count=on` starts it again. Only that choice is stored.
 */
import {
  COUNT_SOURCE_DIRECT,
  createCitySlug,
  isBot,
  normalizeCountLabel,
  type BrowserCountAction,
} from '@localpulse/api-contracts';

import { safeGetItem, safeRemoveItem, safeSetItem } from './safeStorage';

const OFF_KEY = 'localpulse.count-off';
const CITY_IN_PATH = /^\/(?:cities\/([^/]+)|events\/([^/]+)\/e\/)/;

let source: string = COUNT_SOURCE_DIRECT;

function hostOf(url: string): string | null {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return null;
  }
}

/** A `?via=` or `utm_source` tag, else the referring host, else "direct". */
export function resolveSource(search: string, referrer: string, ownHost: string): string {
  const params = new URLSearchParams(search);
  const tag =
    normalizeCountLabel(params.get('via')) ?? normalizeCountLabel(params.get('utm_source'));
  if (tag) return tag;
  const host = hostOf(referrer);
  if (!host || host === ownHost.replace(/^www\./, '')) return COUNT_SOURCE_DIRECT;
  return normalizeCountLabel(host) ?? COUNT_SOURCE_DIRECT;
}

export function count(action: BrowserCountAction, city: string | null | undefined): void {
  if (typeof navigator.sendBeacon !== 'function' || safeGetItem(OFF_KEY)) return;
  // The server drops these anyway, and a POST can never be cached.
  if (isBot(navigator.userAgent)) return;
  const body = JSON.stringify({ action, city: normalizeCountLabel(city), source });
  navigator.sendBeacon('/api/count', new Blob([body], { type: 'application/json' }));
}

/** Call once per page load. A reload or a link within the site is no new visit. */
export function countVisit(): void {
  const { search, pathname, hostname } = window.location;
  const choice = new URLSearchParams(search).get('count');
  if (choice === 'off') safeSetItem(OFF_KEY, '1');
  if (choice === 'on') safeRemoveItem(OFF_KEY);

  source = resolveSource(search, document.referrer, hostname);

  const [navigation] = performance.getEntriesByType?.('navigation') ?? [];
  const type = (navigation as PerformanceNavigationTiming | undefined)?.type;
  const fromOwnSite = hostOf(document.referrer) === hostname.replace(/^www\./, '');
  if (type === 'reload' || type === 'back_forward' || fromOwnSite) return;

  const match = CITY_IN_PATH.exec(pathname);
  let city: string | null = null;
  try {
    city = createCitySlug(decodeURIComponent(match?.[1] ?? match?.[2] ?? '')) || null;
  } catch {
    // A malformed address has no city.
  }
  count('visit', city);
}
