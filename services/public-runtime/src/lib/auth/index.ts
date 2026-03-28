/**
 * Auth provider factory.
 *
 * Creates the appropriate adapter based on the provider name
 * from /api/auth/config.
 */

import type { AuthProviderAdapter } from './provider';
import { createHankoAdapter } from './hanko';

export type { AuthProviderAdapter } from './provider';

export function createAdapter(provider: string): AuthProviderAdapter {
  if (provider === 'hanko') return createHankoAdapter();
  throw new Error(`Unknown auth provider: ${provider}`);
}
