import { getAccessToken } from '@/stores/auth';
import { buildAuthHeaders } from './auth';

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
