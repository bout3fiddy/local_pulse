const CONSENT_STORAGE_KEY = 'localpulse.consent.v1';
const CONSENT_VERSION = 2;
const ANON_ID_STORAGE_KEY = 'localpulse.anon-id';
const STORAGE_TEST_KEY = `${CONSENT_STORAGE_KEY}.storage-test`;
const ANALYTICS_LEVEL_MINIMAL = 'minimal';
const ANALYTICS_LEVEL_FULL = 'full';
const ANALYTICS_LEVEL_NONE = 'none';
const MS_PER_SECOND = 1000;
const SECONDS_PER_MINUTE = 60;
const MINUTES_PER_HOUR = 60;
const HOURS_PER_DAY = 24;
const DAYS_PER_MONTH = 30;
const ANON_ID_ROTATION_MONTHS = 6;
const ANON_ID_ROTATION_MS =
  MS_PER_SECOND * SECONDS_PER_MINUTE * MINUTES_PER_HOUR * HOURS_PER_DAY * DAYS_PER_MONTH * ANON_ID_ROTATION_MONTHS;
const LEGACY_ANON_ID_CREATED_AT = '1970-01-01T00:00:00.000Z';

export type AnalyticsLevel = 'minimal' | 'full' | 'none';

export interface ConsentPreferences {
  version: number;
  timestamp: string;
  essential: true;
  analytics: AnalyticsLevel;
  location: boolean;
}

interface LegacyConsentPreferencesV1 {
  version?: number;
  timestamp?: string;
  essential?: boolean;
  analytics?: boolean;
  location?: boolean;
}

interface AnonIdRecord {
  id: string;
  created_at: string;
}

function storageAvailable(): boolean {
  if (typeof localStorage === 'undefined') {
    return false;
  }

  try {
    localStorage.setItem(STORAGE_TEST_KEY, STORAGE_TEST_KEY);
    localStorage.removeItem(STORAGE_TEST_KEY);
    return true;
  } catch {
    // Storage access can fail in privacy modes; treat as unavailable to avoid hard errors.
    return false;
  }
}

export function buildConsentPreferences(
  analytics: AnalyticsLevel,
  location: boolean
): ConsentPreferences {
  return {
    version: CONSENT_VERSION,
    timestamp: new Date().toISOString(),
    essential: true,
    analytics,
    location,
  };
}

function coerceAnalyticsLevel(value: unknown): AnalyticsLevel | null {
  if (value === ANALYTICS_LEVEL_MINIMAL) return ANALYTICS_LEVEL_MINIMAL;
  if (value === ANALYTICS_LEVEL_FULL) return ANALYTICS_LEVEL_FULL;
  if (value === ANALYTICS_LEVEL_NONE) return ANALYTICS_LEVEL_NONE;
  return null;
}

function migrateLegacyPreferences(raw: LegacyConsentPreferencesV1): ConsentPreferences {
  const analytics = raw.analytics ? ANALYTICS_LEVEL_FULL : ANALYTICS_LEVEL_NONE;
  return buildConsentPreferences(analytics, Boolean(raw.location));
}

export function readConsentPreferences(): ConsentPreferences | null {
  if (!storageAvailable()) return null;
  const raw = localStorage.getItem(CONSENT_STORAGE_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as ConsentPreferences | LegacyConsentPreferencesV1;
    if (parsed.version === CONSENT_VERSION) {
      const analyticsLevel = coerceAnalyticsLevel(
        (parsed as ConsentPreferences).analytics
      );
      if (!analyticsLevel) return null;
      return {
        ...parsed,
        analytics: analyticsLevel,
      } as ConsentPreferences;
    }
    if (parsed.version === 1) {
      const migrated = migrateLegacyPreferences(parsed as LegacyConsentPreferencesV1);
      writeConsentPreferences(migrated);
      return migrated;
    }
    return null;
  } catch {
    // Malformed consent payloads should be ignored so we can re-prompt.
    return null;
  }
}

export function writeConsentPreferences(preferences: ConsentPreferences): string | null {
  if (!storageAvailable()) return null;

  // Capture anon_id BEFORE clearing it, so callers can use it to delete server-side data
  let clearedAnonId: string | null = null;
  if (preferences.analytics !== ANALYTICS_LEVEL_FULL) {
    clearedAnonId = getStoredAnonId();
    localStorage.removeItem(ANON_ID_STORAGE_KEY);
  }

  localStorage.setItem(CONSENT_STORAGE_KEY, JSON.stringify(preferences));
  return clearedAnonId;
}

export function clearConsentPreferences(): void {
  if (!storageAvailable()) return;
  localStorage.removeItem(CONSENT_STORAGE_KEY);
  localStorage.removeItem(ANON_ID_STORAGE_KEY);
}

export function resolveAnalyticsLevel(preferences: ConsentPreferences | null): AnalyticsLevel {
  if (!preferences) return ANALYTICS_LEVEL_MINIMAL;
  return preferences.analytics;
}

export function shouldTrackBaselineAnalytics(preferences: ConsentPreferences | null): boolean {
  return resolveAnalyticsLevel(preferences) !== ANALYTICS_LEVEL_NONE;
}

export function shouldTrackFullAnalytics(preferences: ConsentPreferences | null): boolean {
  return resolveAnalyticsLevel(preferences) === ANALYTICS_LEVEL_FULL;
}

export function shouldCollectLocation(preferences: ConsentPreferences | null): boolean {
  return Boolean(preferences?.location);
}

function parseAnonIdRecord(raw: string): AnonIdRecord | null {
  try {
    const parsed = JSON.parse(raw) as AnonIdRecord;
    if (!parsed?.id || !parsed?.created_at) return null;
    return parsed;
  } catch {
    if (!raw) return null;
    return {
      id: raw,
      created_at: LEGACY_ANON_ID_CREATED_AT,
    };
  }
}

function anonIdExpired(record: AnonIdRecord): boolean {
  const createdAt = Date.parse(record.created_at);
  if (Number.isNaN(createdAt)) {
    return true;
  }
  return Date.now() - createdAt >= ANON_ID_ROTATION_MS;
}

export function getStoredAnonId(): string | null {
  if (!storageAvailable()) return null;
  const existingRaw = localStorage.getItem(ANON_ID_STORAGE_KEY);
  if (!existingRaw) return null;
  const existing = parseAnonIdRecord(existingRaw);
  if (!existing) return null;
  return existing.id;
}

export function getOrCreateAnonId(preferences: ConsentPreferences | null): string | null {
  if (!storageAvailable()) return null;
  if (!shouldTrackFullAnalytics(preferences)) return null;

  const existingRaw = localStorage.getItem(ANON_ID_STORAGE_KEY);
  const existing = existingRaw ? parseAnonIdRecord(existingRaw) : null;
  if (existing && !anonIdExpired(existing)) {
    return existing.id;
  }

  const newId = crypto.randomUUID();
  const record: AnonIdRecord = {
    id: newId,
    created_at: new Date().toISOString(),
  };
  localStorage.setItem(ANON_ID_STORAGE_KEY, JSON.stringify(record));
  return newId;
}

export function clearAnonId(): void {
  if (!storageAvailable()) return;
  localStorage.removeItem(ANON_ID_STORAGE_KEY);
}
