import { getAccessToken } from '@/stores/auth';
import { buildAuthHeaders } from './auth';

export function requireAccessToken(): string {
  const token = getAccessToken();
  if (!token) {
    throw new Error('Not authenticated');
  }
  return token;
}

export function requireAuthHeaders(): Record<string, string> {
  return buildAuthHeaders(requireAccessToken());
}
