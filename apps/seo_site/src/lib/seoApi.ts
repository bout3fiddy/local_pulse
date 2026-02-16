export interface SeoMetadata {
  title: string;
  description: string;
  canonical_path: string;
  canonical_url: string;
  image_url: string | null;
  image_alt: string;
  event_datetime_iso: string | null;
  event_datetime_display: string | null;
  venue_name: string | null;
  venue_address: string | null;
  ticket_url: string | null;
  performers: string[];
  json_ld: string | null;
}

export interface SeoEntity {
  entity_id: string;
  name: string;
  entity_type: string;
  social_media: Record<string, string> | null;
  google_places: Record<string, unknown> | null;
  spotify: Record<string, unknown> | null;
  soundcloud: Record<string, unknown> | null;
}

export interface SeoEventDetail {
  poster: {
    poster_id: string;
    compiled_pulse_script: string | null;
    poster_text: string | null;
    ticketing_url: string | null;
  };
  event: {
    title: string;
    description: string | null;
    event_datetime: string | null;
    event_page_url: string | null;
    location: string | null;
    performers: string[] | null;
  };
  venue: SeoEntity | null;
  poster_url: string | null;
}

export interface SeoEventPayload {
  canonical_path: string;
  metadata: SeoMetadata;
  event_detail: SeoEventDetail;
}

function normalizeBaseUrl(value: string): string {
  return value.endsWith("/") ? value : `${value}/`;
}

function ensureLeadingSlash(pathname: string): string {
  if (!pathname) return "/";
  return pathname.startsWith("/") ? pathname : `/${pathname}`;
}

export function normalizePathname(pathname: string): string {
  const trimmed = pathname.trim();
  if (!trimmed) return "/";

  const withoutSearch = trimmed.split(/[?#]/, 1)[0] ?? "";
  const candidate = normalizePathForInvalidation(withoutSearch);
  if (!candidate) return "/";

  const withoutTrailingSlash =
    candidate.length > 1 && candidate.endsWith("/") ? candidate.slice(0, -1) : candidate;
  return ensureLeadingSlash(withoutTrailingSlash || "/");
}

export function resolveCanonicalRedirectPath(
  requestPath: string,
  canonicalPath: string | null | undefined,
): string | null {
  if (!canonicalPath) return null;

  const normalizedRequest = normalizePathname(requestPath);
  const normalizedCanonical = normalizePathname(canonicalPath);
  if (normalizedRequest === normalizedCanonical) {
    return null;
  }

  return ensureLeadingSlash(canonicalPath.trim());
}

function getRuntimeEnv(): Record<string, string | undefined> {
  const globalWithProcess = globalThis as typeof globalThis & {
    process?: { env?: Record<string, string | undefined> };
  };
  return globalWithProcess.process?.env ?? {};
}

function readPositiveIntEnv(name: string, fallback: number): number {
  const env = getRuntimeEnv();
  const raw = env[name];
  if (typeof raw !== "string") return fallback;
  const trimmed = raw.trim();
  if (!trimmed) return fallback;
  const parsed = Number.parseInt(trimmed, 10);
  if (!Number.isFinite(parsed) || parsed < 0) return fallback;
  return parsed;
}

function getEventCacheTtlMs(): number {
  return readPositiveIntEnv("SEO_EVENT_CACHE_TTL_SECONDS", 0) * 1000;
}

function getEventCacheMaxEntries(): number {
  return readPositiveIntEnv("SEO_EVENT_CACHE_MAX_ENTRIES", 1000);
}

function toEventCacheKey(eventSlug: string, citySlug?: string): string {
  const cityKey = (citySlug || "").trim().toLowerCase();
  return `${cityKey}::${eventSlug.trim().toLowerCase()}`;
}

function normalizePathForInvalidation(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) return "";
  if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) {
    try {
      const parsedUrl = new URL(trimmed);
      return parsedUrl.pathname || "";
    } catch {
      return "";
    }
  }
  return trimmed;
}

function parseEventPath(path: string): { citySlug?: string; eventSlug: string } | null {
  const normalizedPath = normalizePathForInvalidation(path).replace(/\/+$/, "");
  if (!normalizedPath) return null;

  const decodeSegment = (value: string): string | null => {
    try {
      return decodeURIComponent(value);
    } catch {
      return null;
    }
  };

  const cityMatch = normalizedPath.match(/^\/events\/([^/]+)\/e\/([^/]+)$/);
  if (cityMatch) {
    const citySlug = decodeSegment(cityMatch[1]);
    const eventSlug = decodeSegment(cityMatch[2]);
    if (!citySlug || !eventSlug) return null;
    return {
      citySlug,
      eventSlug,
    };
  }

  const noCityMatch = normalizedPath.match(/^\/events\/e\/([^/]+)$/);
  if (noCityMatch) {
    const eventSlug = decodeSegment(noCityMatch[1]);
    if (!eventSlug) return null;
    return {
      eventSlug,
    };
  }

  return null;
}

const eventPayloadCache = new Map<string, { expiresAtMs: number; payload: SeoEventPayload | null }>();

function evictExpiredEventPayloads(nowMs: number): void {
  for (const [cacheKey, cached] of eventPayloadCache) {
    if (nowMs > cached.expiresAtMs) {
      eventPayloadCache.delete(cacheKey);
    }
  }
}

function enforceEventPayloadCacheLimit(maxEntries: number): void {
  while (eventPayloadCache.size >= maxEntries && eventPayloadCache.size > 0) {
    const oldestCacheKey = eventPayloadCache.keys().next().value;
    if (!oldestCacheKey) {
      return;
    }
    eventPayloadCache.delete(oldestCacheKey);
  }
}

function getCachedEventPayload(eventSlug: string, citySlug?: string): SeoEventPayload | null | undefined {
  const ttlMs = getEventCacheTtlMs();
  if (ttlMs <= 0) return undefined;

  const cacheKey = toEventCacheKey(eventSlug, citySlug);
  const cached = eventPayloadCache.get(cacheKey);
  if (!cached) return undefined;
  if (Date.now() > cached.expiresAtMs) {
    eventPayloadCache.delete(cacheKey);
    return undefined;
  }
  return cached.payload;
}

function setCachedEventPayload(
  eventSlug: string,
  citySlug: string | undefined,
  payload: SeoEventPayload | null,
): void {
  const ttlMs = getEventCacheTtlMs();
  if (ttlMs <= 0) return;

  const maxEntries = getEventCacheMaxEntries();
  if (maxEntries <= 0) return;

  const nowMs = Date.now();
  evictExpiredEventPayloads(nowMs);

  const cacheKey = toEventCacheKey(eventSlug, citySlug);
  eventPayloadCache.delete(cacheKey)
  enforceEventPayloadCacheLimit(maxEntries);
  eventPayloadCache.set(cacheKey, {
    expiresAtMs: nowMs + ttlMs,
    payload,
  });
}

export function invalidateEventPayloadCacheByPath(path: string): boolean {
  const parsed = parseEventPath(path);
  if (!parsed) return false;

  let invalidated = false;
  const candidateKeys = new Set<string>([
    toEventCacheKey(parsed.eventSlug, parsed.citySlug),
    toEventCacheKey(parsed.eventSlug),
  ]);

  for (const key of candidateKeys) {
    if (eventPayloadCache.delete(key)) {
      invalidated = true;
    }
  }
  return invalidated;
}

export function clearEventPayloadCache(): void {
  eventPayloadCache.clear();
}

export function resolveFrontendApiBaseUrl(): string {
  if (typeof window !== "undefined" && window.location?.origin) {
    return normalizeBaseUrl(window.location.origin);
  }

  const env = getRuntimeEnv();
  const candidates = [
    env.FRONTEND_API_URL,
    env.FRONTEND_INTERNAL_URL,
    env.SITE_URL,
    "http://localhost:8000",
  ];
  for (const candidate of candidates) {
    if (typeof candidate !== "string") continue;
    const trimmed = candidate.trim();
    if (!trimmed) continue;
    return normalizeBaseUrl(trimmed);
  }
  return "http://localhost:8000/";
}

export async function fetchSeoEventPayload(
  eventSlug: string,
  citySlug?: string,
): Promise<SeoEventPayload | null> {
  const normalizedEventSlug = eventSlug.trim();
  const normalizedCitySlug = citySlug?.trim() || undefined;

  if (!normalizedEventSlug) {
    return null;
  }

  const cachedPayload = getCachedEventPayload(normalizedEventSlug, normalizedCitySlug);
  if (cachedPayload !== undefined) {
    return cachedPayload;
  }

  const baseUrl = resolveFrontendApiBaseUrl();
  const eventSlugPath = encodeURIComponent(normalizedEventSlug);
  const url = new URL(`api/seo/events/${eventSlugPath}`, baseUrl);
  if (normalizedCitySlug) {
    url.searchParams.set("city_slug", normalizedCitySlug);
  }

  const response = await fetch(url.toString(), {
    cache: "no-store",
    headers: {
      Accept: "application/json",
    },
  });

  if (response.status === 404) {
    setCachedEventPayload(normalizedEventSlug, normalizedCitySlug, null);
    return null;
  }
  if (!response.ok) {
    throw new Error(`Failed to load SEO event data (${response.status})`);
  }

  const payload = (await response.json()) as SeoEventPayload;
  setCachedEventPayload(normalizedEventSlug, normalizedCitySlug, payload);
  return payload;
}
