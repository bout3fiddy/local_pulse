const AUTH_INTENT_STORAGE_KEY = 'localpulse.auth-intent';
const LIKE_INTENT_STORAGE_KEY = 'localpulse.like-intent';
const AUTH_INTENT_UPLOAD = 'upload';
const AUTH_INTENT_SEARCH = 'search';
const STORAGE_TEST_KEY = `${AUTH_INTENT_STORAGE_KEY}.storage-test`;

export type AuthIntent = typeof AUTH_INTENT_UPLOAD | typeof AUTH_INTENT_SEARCH;

function storageAvailable(): boolean {
  if (typeof localStorage === 'undefined') {
    return false;
  }

  try {
    localStorage.setItem(STORAGE_TEST_KEY, STORAGE_TEST_KEY);
    localStorage.removeItem(STORAGE_TEST_KEY);
    return true;
  } catch {
    return false;
  }
}

export function setAuthIntent(intent: AuthIntent): void {
  if (!storageAvailable()) return;
  localStorage.setItem(AUTH_INTENT_STORAGE_KEY, intent);
}

export function consumeAuthIntent(): AuthIntent | null {
  if (!storageAvailable()) return null;
  const intent = localStorage.getItem(AUTH_INTENT_STORAGE_KEY) as AuthIntent | null;
  if (!intent) return null;
  localStorage.removeItem(AUTH_INTENT_STORAGE_KEY);
  return intent;
}

export function clearAuthIntent(): void {
  if (!storageAvailable()) return;
  localStorage.removeItem(AUTH_INTENT_STORAGE_KEY);
}

export function setLikeIntent(eventId: string): void {
  if (!storageAvailable()) return;
  localStorage.setItem(LIKE_INTENT_STORAGE_KEY, eventId);
}

export function consumeLikeIntent(): string | null {
  if (!storageAvailable()) return null;
  const eventId = localStorage.getItem(LIKE_INTENT_STORAGE_KEY);
  if (!eventId) return null;
  localStorage.removeItem(LIKE_INTENT_STORAGE_KEY);
  return eventId;
}

export function clearLikeIntent(): void {
  if (!storageAvailable()) return;
  localStorage.removeItem(LIKE_INTENT_STORAGE_KEY);
}
