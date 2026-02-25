import { safeGetItem, safeRemoveItem, safeSetItem } from '@/lib/safeStorage';

const AUTH_INTENT_STORAGE_KEY = 'localpulse.auth-intent';
const LIKE_INTENT_STORAGE_KEY = 'localpulse.like-intent';
const AUTH_INTENT_UPLOAD = 'upload';
const AUTH_INTENT_SEARCH = 'search';
const STORAGE_TEST_KEY = `${AUTH_INTENT_STORAGE_KEY}.storage-test`;

export type AuthIntent = typeof AUTH_INTENT_UPLOAD | typeof AUTH_INTENT_SEARCH;

export function setAuthIntent(intent: AuthIntent): void {
  safeSetItem(AUTH_INTENT_STORAGE_KEY, intent, STORAGE_TEST_KEY);
}

export function consumeAuthIntent(): AuthIntent | null {
  const intent = safeGetItem(AUTH_INTENT_STORAGE_KEY, STORAGE_TEST_KEY) as AuthIntent | null;
  if (!intent) return null;
  safeRemoveItem(AUTH_INTENT_STORAGE_KEY, STORAGE_TEST_KEY);
  return intent;
}

export function clearAuthIntent(): void {
  safeRemoveItem(AUTH_INTENT_STORAGE_KEY, STORAGE_TEST_KEY);
}

export function setLikeIntent(eventId: string): void {
  safeSetItem(LIKE_INTENT_STORAGE_KEY, eventId, STORAGE_TEST_KEY);
}

export function consumeLikeIntent(): string | null {
  const eventId = safeGetItem(LIKE_INTENT_STORAGE_KEY, STORAGE_TEST_KEY);
  if (!eventId) return null;
  safeRemoveItem(LIKE_INTENT_STORAGE_KEY, STORAGE_TEST_KEY);
  return eventId;
}

export function clearLikeIntent(): void {
  safeRemoveItem(LIKE_INTENT_STORAGE_KEY, STORAGE_TEST_KEY);
}
