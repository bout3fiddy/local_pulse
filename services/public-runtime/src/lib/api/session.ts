import { getAccessToken } from '@/stores/auth';
import { showError } from '@/lib/toast/runtime';
import { buildAuthHeaders } from './auth';

/**
 * Get the current access token or show a sign-in error toast.
 *
 * @param action - describes the action requiring auth (used in the toast message)
 * @returns the access token string, or null if not authenticated
 */
export function requireTokenOrToast(action: string): string | null {
  const token = getAccessToken();
  if (!token) {
    showError(`Please sign in to ${action}`);
    return null;
  }
  return token;
}

export function requireAccessToken(): string {
  const token = getAccessToken();
  return requireProvidedToken(token);
}

export function requireProvidedToken(token: string | null | undefined): string {
  if (!token) {
    throw new Error('Not authenticated');
  }
  return token;
}

export function requireAuthHeaders(): Record<string, string> {
  return buildAuthHeaders(requireAccessToken());
}

export function requireAuthHeadersFromToken(token: string | null | undefined): Record<string, string> {
  return buildAuthHeaders(requireProvidedToken(token));
}

export function authHeadersFromOptionalToken(
  token: string | null | undefined
): Record<string, string> {
  if (!token) {
    return {};
  }
  return buildAuthHeaders(token);
}

export function optionalAuthHeadersFromToken(
  token: string | null | undefined
): Record<string, string> | undefined {
  return token ? buildAuthHeaders(token) : undefined;
}
