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
const DEFAULT_BASE_PATH = '/';
const EVENT_PATH_WITH_CITY_REGEX = /^\/events\/([^/]+)\/e\/([^/]+)\/?$/;
const EVENT_PATH_NO_CITY_REGEX = /^\/events\/e\/([^/]+)\/?$/;
const POSTAL_PREFIX_ALPHA_TOKEN_MAX_LENGTH = 3;
const UPPER_ALPHA_TOKEN_REGEX = /^\p{Lu}+$/u;
const DIGIT_TOKEN_REGEX = /\d/;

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

function normalizePath(path: string): string {
  if (path.length > 1 && path.endsWith('/')) {
    return path.slice(0, -1);
  }
  return path;
}

function safeDecodeURIComponent(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return '';
  }
}

function getPathSlug(pathname: string): string {
  const cityMatch = EVENT_PATH_WITH_CITY_REGEX.exec(pathname);
  if (cityMatch?.[2]) {
    return safeDecodeURIComponent(cityMatch[2]);
  }
  const noCityMatch = EVENT_PATH_NO_CITY_REGEX.exec(pathname);
  if (noCityMatch?.[1]) {
    return safeDecodeURIComponent(noCityMatch[1]);
  }
  return '';
}

function getPathCitySlug(pathname: string): string | null {
  const cityMatch = EVENT_PATH_WITH_CITY_REGEX.exec(pathname);
  if (!cityMatch?.[1]) return null;
  return safeDecodeURIComponent(cityMatch[1]) || null;
}

function isEventPath(pathname: string): boolean {
  return EVENT_PATH_WITH_CITY_REGEX.test(pathname) || EVENT_PATH_NO_CITY_REGEX.test(pathname);
}

function buildEventPathFromSlug(slug: string, citySlug?: string | null): string {
  if (citySlug && citySlug.trim()) {
    return `/events/${citySlug.trim()}/e/${slug}/`;
  }
  return `/events/e/${slug}/`;
}

function normalizeLocationCityCandidate(candidate: string): string {
  const tokens = candidate.trim().split(/\s+/).filter(Boolean);
  while (tokens.length > 0 && DIGIT_TOKEN_REGEX.test(tokens[0])) {
    tokens.shift();
  }

  while (
    tokens.length > 1 &&
    UPPER_ALPHA_TOKEN_REGEX.test(tokens[0]) &&
    tokens[0].length <= POSTAL_PREFIX_ALPHA_TOKEN_MAX_LENGTH
  ) {
    tokens.shift();
  }

  if (tokens.length === 0) {
    return candidate;
  }

  return tokens.join(' ');
}

function createCitySlug(city: string | null | undefined): string | null {
  if (!city) return null;
  const citySlug = createSlug(normalizeLocationCityCandidate(city));
  return citySlug || null;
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
  return `${titleSlug}${SLUG_POSTER_SEPARATOR}${event.poster_id}`;
}

export function createEventPath(event: EventSummary): string {
  const eventSlug = createEventSlug(event);
  const citySlug = createCitySlug(event.venue_city);
  return buildEventPathFromSlug(eventSlug, citySlug);
}

export function updateUrlHash(slug: string | null): void {
  const newPath = slug ? buildEventPathFromSlug(slug, getPathCitySlug(window.location.pathname)) : DEFAULT_BASE_PATH;
  if (normalizePath(window.location.pathname) !== normalizePath(newPath)) {
    history.replaceState(getHistoryState(), '', newPath);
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
  const pathSlug = getPathSlug(window.location.pathname);
  if (pathSlug) return pathSlug;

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

export function getUrlEventCitySlug(): string | null {
  return getPathCitySlug(window.location.pathname);
}

export function canonicalizeEventSlugFromQueryParam(): string | null {
  if (window.location.hash) return null;
  if (getPathSlug(window.location.pathname)) return null;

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
  const path = buildEventPathFromSlug(slug);
  const query = url.searchParams.toString();
  const target = query ? `${path}?${query}` : path;
  history.replaceState(getHistoryState(), '', target);
  return slug;
}

export function buildEventShareUrl(event: EventSummary): string {
  return new URL(createEventPath(event), window.location.origin).toString();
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

export function openEventHash(slug: string, event?: EventSummary): void {
  if (!slug) return;
  const eventCitySlug = createCitySlug(event?.venue_city);
  const targetPath = buildEventPathFromSlug(slug, eventCitySlug);

  if (normalizePath(window.location.pathname) === normalizePath(targetPath)) {
    const state = getHistoryState();
    if (!state?.[HISTORY_STATE_EVENT_KEY]) {
      history.replaceState({ ...(state ?? {}), [HISTORY_STATE_EVENT_KEY]: true }, '', targetPath);
    }
    return;
  }

  history.pushState({ [HISTORY_STATE_EVENT_KEY]: true }, '', targetPath);
}

export function closeEventHash(): void {
  const state = getHistoryState();
  if (state?.[HISTORY_STATE_EVENT_KEY]) {
    history.back();
    return;
  }

  if (isEventPath(window.location.pathname)) {
    history.pushState({ ...(state ?? {}), [HISTORY_STATE_BASE_KEY]: true }, '', DEFAULT_BASE_PATH);
    return;
  }

  if (window.location.hash) {
    history.pushState({ ...(state ?? {}), [HISTORY_STATE_BASE_KEY]: true }, '', getBaseUrl());
  }
}
