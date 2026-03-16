import type { AuthConfig, AuthUser } from '@/types/auth';
import { api } from '@/lib/api';

let authConfigPromise: Promise<AuthConfig> | null = null;

export async function getAuthConfig(): Promise<AuthConfig> {
  if (!authConfigPromise) {
    authConfigPromise = api.get<AuthConfig>('/auth/config');
  }
  return authConfigPromise;
}

export interface SignInOptions {
  /** URL to return to after sign-in */
  returnTo?: string;
  /** Pre-fill email hint */
  loginHint?: string;
  /** Show sign-up instead of sign-in */
  screenHint?: 'sign-in' | 'sign-up';
}

export function getSignInUrl(
  clientId: string,
  redirectUri: string,
  options?: SignInOptions,
): string {
  const params = new URLSearchParams({
    client_id: clientId,
    redirect_uri: redirectUri,
    response_type: 'code',
    provider: 'authkit',
  });
  if (options?.returnTo) {
    params.set('state', options.returnTo);
  }
  if (options?.loginHint) {
    params.set('login_hint', options.loginHint);
  }
  if (options?.screenHint) {
    params.set('screen_hint', options.screenHint);
  }
  return `https://api.workos.com/user_management/authorize?${params.toString()}`;
}

export interface RefreshResult {
  access_token: string;
  expires_in: number;
  user: AuthUser;
}

export class SessionExpiredError extends Error {
  constructor() {
    super('Session expired');
    this.name = 'SessionExpiredError';
  }
}

export async function refreshAccessToken(): Promise<RefreshResult | null> {
  const response = await fetch('/auth/refresh', {
    method: 'POST',
    credentials: 'include', // send session cookie
  });
  if (response.status === 204) {
    return null;
  }
  if (response.status === 401 || response.status === 403) {
    throw new SessionExpiredError();
  }
  if (!response.ok) {
    throw new Error(`Token refresh failed (${response.status})`);
  }
  return response.json();
}

export function getLogoutUrl(): string {
  return '/auth/logout';
}
