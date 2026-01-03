const CONSENT_STORAGE_KEY = 'localpulse.consent.v1';
const CONSENT_VERSION = 1;
const ANON_ID_STORAGE_KEY = 'localpulse.anon-id';
const STORAGE_TEST_KEY = `${CONSENT_STORAGE_KEY}.storage-test`;

export interface ConsentPreferences {
  version: number;
  timestamp: string;
  essential: true;
  analytics: boolean;
  location: boolean;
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
  analytics: boolean,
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
  if (!storageAvailable()) return null;
  const raw = localStorage.getItem(CONSENT_STORAGE_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as ConsentPreferences;
    if (parsed.version !== CONSENT_VERSION) return null;
    return parsed;
  } catch {
    // Malformed consent payloads should be ignored so we can re-prompt.
    return null;
  }
}

export function writeConsentPreferences(preferences: ConsentPreferences): void {
  if (!storageAvailable()) return;
  localStorage.setItem(CONSENT_STORAGE_KEY, JSON.stringify(preferences));
  if (!preferences.analytics) {
    localStorage.removeItem(ANON_ID_STORAGE_KEY);
  }
}

export function clearConsentPreferences(): void {
  if (!storageAvailable()) return;
  localStorage.removeItem(CONSENT_STORAGE_KEY);
  localStorage.removeItem(ANON_ID_STORAGE_KEY);
}

export function shouldTrackAnalytics(preferences: ConsentPreferences | null): boolean {
  return Boolean(preferences?.analytics);
}

export function shouldCollectLocation(preferences: ConsentPreferences | null): boolean {
  return Boolean(preferences?.location);
}

export function getOrCreateAnonId(preferences: ConsentPreferences | null): string | null {
  if (!storageAvailable()) return null;
  if (!shouldTrackAnalytics(preferences)) return null;

  const existing = localStorage.getItem(ANON_ID_STORAGE_KEY);
  if (existing) return existing;

  const newId = crypto.randomUUID();
  localStorage.setItem(ANON_ID_STORAGE_KEY, newId);
  return newId;
}
