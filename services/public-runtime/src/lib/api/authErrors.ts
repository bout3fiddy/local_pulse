import { ApiError } from './client';
import { signOut, triggerTokenRefresh } from '@/stores/auth';
import { showError } from '@/lib/toast/runtime';

const AUTH_ERROR_STATUSES = new Set([401, 403]);
const SESSION_EXPIRED_MESSAGE = 'Your session has expired. Please sign in again.';
let authErrorNotified = false;
let refreshAttemptInFlight = false;

export function isAuthError(error: unknown): error is ApiError {
  return error instanceof ApiError && AUTH_ERROR_STATUSES.has(error.status);
}

export function resetAuthErrorNotification(): void {
  authErrorNotified = false;
}

/**
 * Attempt to refresh the access token on a 401 error.
 * Returns true if the refresh succeeded (caller should retry the request).
 * Returns false if the refresh failed (session is truly expired).
 */
export async function attemptTokenRefresh(): Promise<boolean> {
  if (refreshAttemptInFlight) return false;
  refreshAttemptInFlight = true;
  try {
    await triggerTokenRefresh();
    return true;
  } catch {
    return false;
  } finally {
    refreshAttemptInFlight = false;
  }
}

export function handleAuthError(
  error: unknown,
  options: { notify?: boolean } = {}
): boolean {
  if (!isAuthError(error)) {
    return false;
  }

  if (!authErrorNotified) {
    authErrorNotified = true;
    if (options.notify !== false) {
      showError(SESSION_EXPIRED_MESSAGE);
    }
  }

  signOut();
  return true;
}
