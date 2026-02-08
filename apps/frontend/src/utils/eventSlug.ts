import type { EventSummary } from '@/types/event';

const DEFAULT_SLUG_MAX_LENGTH = 50;
const COMBINING_MARKS_REGEX = /\p{M}/gu;
const NON_SLUG_CHARS_REGEX = /[^\p{L}\p{N}_-]+/gu;
const SEPARATOR_REGEX = /[\s_\-\u2013\u2014]+/g;
const MULTI_DASH_REGEX = /-+/g;
const TRIM_DASH_REGEX = /^-+|-+$/g;
const SLUG_POSTER_SEPARATOR = '--';
const AUTH_HASH_KEYS = [
  'access_token',
  'refresh_token',
  'expires_at',
  'expires_in',
  'token_type',
  'provider_token',
  'error',
  'error_description',
];
const HISTORY_STATE_EVENT_KEY = 'lpEvent';
const HISTORY_STATE_BASE_KEY = 'lpEventBase';
const EVENT_QUERY_KEYS = ['event', 'e'] as const;

interface HistoryState {
  [HISTORY_STATE_EVENT_KEY]?: boolean;
  [HISTORY_STATE_BASE_KEY]?: boolean;
}

function consumeBootstrapHash(): string | null {
  if (typeof window === 'undefined') {
    return null;
  }
  const globalWindow = window as Window & { __LP_BOOTSTRAP_HASH__?: string };
  const hash = globalWindow.__LP_BOOTSTRAP_HASH__;
  if (!hash) {
    return null;
  }
  delete globalWindow.__LP_BOOTSTRAP_HASH__;
  return hash;
}

function getHistoryState(): HistoryState | null {
  const state = history.state;
  if (!state || typeof state !== 'object') {
    return null;
  }
  return state as HistoryState;
}

function getBaseUrl(): string {
  return window.location.pathname + window.location.search;
}

function buildHashUrl(slug: string): string {
  return `${getBaseUrl()}#${slug}`;
}

export function createSlug(text: string, maxLength: number = DEFAULT_SLUG_MAX_LENGTH): string {
  if (!text) return '';

  let normalized = text.normalize('NFC').toLowerCase();
  const decomposed = normalized.normalize('NFKD');
  // eslint-disable-next-line no-control-regex -- strip non-ASCII characters for slug fallback
  const asciiAttempt = decomposed.replace(/[^\x00-\x7F]/g, '');

  if (asciiAttempt.length >= normalized.length * 0.5) {
    normalized = asciiAttempt;
  } else {
    normalized = decomposed.replace(COMBINING_MARKS_REGEX, '');
  }

  normalized = normalized.replace(SEPARATOR_REGEX, '-');
  normalized = normalized.replace(NON_SLUG_CHARS_REGEX, '');
  normalized = normalized.replace(MULTI_DASH_REGEX, '-').replace(TRIM_DASH_REGEX, '');

  if (normalized.length > maxLength) {
    normalized = normalized.slice(0, maxLength).replace(/-+$/g, '');
  }

  return normalized;
}

export function createEventSlug(event: EventSummary): string {
  const titleSlug = createSlug(event.title);
  if (!titleSlug) return event.poster_id;

  const citySlug = event.venue_city ? createSlug(event.venue_city) : null;
  const prefix = citySlug ? `${citySlug}-${titleSlug}` : titleSlug;
  return `${prefix}${SLUG_POSTER_SEPARATOR}${event.poster_id}`;
}

export function updateUrlHash(slug: string | null): void {
  const currentPath = getBaseUrl();
  const newUrl = slug ? `${currentPath}#${slug}` : currentPath;

  if (window.location.hash !== (slug ? `#${slug}` : '')) {
    history.replaceState(getHistoryState(), '', newUrl);
  }
}

export function getUrlHash(): string {
  const hash = window.location.hash.slice(1);
  if (hash) {
    return isAuthCallbackHash(hash) ? '' : hash;
  }

  const bootstrapHash = consumeBootstrapHash();
  if (!bootstrapHash) {
    return '';
  }

  const normalized = bootstrapHash.startsWith('#') ? bootstrapHash.slice(1) : bootstrapHash;
  if (!normalized) {
    return '';
  }

  return isAuthCallbackHash(normalized) ? '' : normalized;
}

export function getUrlEventSlug(): string {
  const hash = getUrlHash();
  if (hash) return hash;

  const url = new URL(window.location.href);
  for (const key of EVENT_QUERY_KEYS) {
    const value = url.searchParams.get(key);
    if (value && value.trim()) {
      return value.trim();
    }
  }
  return '';
}

export function canonicalizeEventSlugFromQueryParam(): string | null {
  if (window.location.hash) return null;

  const url = new URL(window.location.href);
  let slug: string | null = null;
  for (const key of EVENT_QUERY_KEYS) {
    const value = url.searchParams.get(key);
    if (value && value.trim()) {
      slug = value.trim();
      break;
    }
  }

  if (!slug) return null;

  EVENT_QUERY_KEYS.forEach((key) => url.searchParams.delete(key));
  url.hash = `#${slug}`;
  history.replaceState(getHistoryState(), '', url.toString());
  return slug;
}

export function buildEventShareUrl(slug: string): string {
  const url = new URL(window.location.origin + window.location.pathname);
  url.searchParams.set('event', slug);
  return url.toString();
}

export function isAuthCallbackHash(hash: string): boolean {
  if (!hash) return false;
  const normalized = hash.startsWith('#') ? hash.slice(1) : hash;
  return AUTH_HASH_KEYS.some((key) => normalized.includes(`${key}=`));
}

export function getPosterIdFromSlug(slug: string): string | null {
  if (!slug) return null;
  const separatorIndex = slug.lastIndexOf(SLUG_POSTER_SEPARATOR);
  const posterId =
    separatorIndex === -1 ? slug : slug.slice(separatorIndex + SLUG_POSTER_SEPARATOR.length);
  if (!posterId) return null;
  return posterId;
}

export function findEventBySlug(events: EventSummary[], slug: string): EventSummary | null {
  const posterId = getPosterIdFromSlug(slug);
  if (!posterId) return null;
  return events.find((event) => event.poster_id === posterId) ?? null;
}

export function openEventHash(slug: string): void {
  if (!slug) return;
  const targetHash = `#${slug}`;
  if (window.location.hash === targetHash) {
    const state = getHistoryState();
    if (!state?.[HISTORY_STATE_EVENT_KEY]) {
      const baseUrl = getBaseUrl();
      history.replaceState({ ...(state ?? {}), [HISTORY_STATE_BASE_KEY]: true }, '', baseUrl);
      history.pushState({ [HISTORY_STATE_EVENT_KEY]: true }, '', buildHashUrl(slug));
    }
    return;
  }

  history.pushState({ [HISTORY_STATE_EVENT_KEY]: true }, '', buildHashUrl(slug));
}

export function closeEventHash(): void {
  if (!window.location.hash) return;

  const state = getHistoryState();
  if (state?.[HISTORY_STATE_EVENT_KEY]) {
    history.back();
    return;
  }

  history.pushState({ ...(state ?? {}), [HISTORY_STATE_BASE_KEY]: true }, '', getBaseUrl());
}
