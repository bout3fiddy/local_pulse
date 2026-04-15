import { ApiError } from './client';
import { signOut } from '@/stores/auth';
import { showError } from '@/lib/toast/runtime';

const AUTH_ERROR_STATUSES = new Set([401, 403]);
const SESSION_EXPIRED_MESSAGE = 'Your session has expired. Please sign in again.';
let authErrorNotified = false;

export function isAuthError(error: unknown): error is ApiError {
  return error instanceof ApiError && AUTH_ERROR_STATUSES.has(error.status);
}

export function resetAuthErrorNotification(): void {
  authErrorNotified = false;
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
