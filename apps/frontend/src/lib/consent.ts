import { fetchConsentStatus, updateConsentPreferences } from '@/lib/api/consent';
import type { AnalyticsLevel, ConsentPreferences, ConsentStatusResponse } from '@/lib/consentTypes';

const CONSENT_VERSION = 2;
const ANON_ID_STORAGE_KEY = 'localpulse.anon-id';
const STORAGE_TEST_KEY = `${ANON_ID_STORAGE_KEY}.storage-test`;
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

let cachedConsent: ConsentPreferences | null = null;

export type { AnalyticsLevel, ConsentPreferences } from '@/lib/consentTypes';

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

export function readConsentPreferences(): ConsentPreferences | null {
  return cachedConsent;
}

export async function loadConsentPreferences(): Promise<ConsentPreferences | null> {
  const response = await fetchConsentStatus();
  cachedConsent = response.preferences;
  return cachedConsent;
}

export async function writeConsentPreferences(
  preferences: ConsentPreferences
): Promise<string | null> {
  const clearedAnonId =
    preferences.analytics !== ANALYTICS_LEVEL_FULL ? getStoredAnonId() : null;

  const response: ConsentStatusResponse = await updateConsentPreferences({
    analytics: preferences.analytics,
    location: preferences.location,
  });

  cachedConsent = response.preferences;

  if (clearedAnonId) {
    clearAnonId();
  }

  return clearedAnonId;
}

export function clearConsentPreferences(): void {
  cachedConsent = null;
}

export function resolveAnalyticsLevel(preferences: ConsentPreferences | null): AnalyticsLevel {
  if (!preferences) return ANALYTICS_LEVEL_NONE;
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
