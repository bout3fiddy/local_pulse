/**
 * Isolated test for auth bypass profile loading.
 *
 * The auth store is a module-level singleton with a "first init wins" guard,
 * so this test lives in its own file to get a fresh module scope.
 */
import { createRoot } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';

const mockApiGet = vi.fn();

vi.mock('@/lib/api/client', () => ({
  api: {
    get: (...args: unknown[]) => mockApiGet(...args),
  },
}));

vi.mock('@/lib/api/auth', () => ({
  buildAuthHeaders: (token: string) => ({ Authorization: `Bearer ${token}` }),
}));

vi.mock('@/lib/auth', () => ({
  createAdapter: () => ({
    init: () => () => {},
    getSessionToken: () => null,
    validateSession: () => Promise.resolve(null),
    signIn: () => {},
    signOut: () => Promise.resolve(),
    onSessionCreated: () => () => {},
    onSessionExpired: () => () => {},
  }),
}));

import { initAuth, signIn, useAuth } from './auth';

describe('auth bypass profile loading', () => {
  it('fetches profile from API after signIn in bypass mode', async () => {
    const mockProfile = {
      id: 'bypass-user-id',
      email: 'bypass@example.com',
      display_name: 'Bypass User',
      avatar_url: null,
      cities: ['Amsterdam'],
      likes_count: 0,
      likes: [],
    };

    let resolveProfileFetch!: (value: unknown) => void;
    const profilePromise = new Promise((resolve) => {
      resolveProfileFetch = resolve;
    });

    mockApiGet.mockImplementation((url: string) => {
      if (url === '/auth/config') {
        return Promise.resolve({
          provider: 'hanko',
          provider_config: { api_url: 'https://hanko.example.com' },
          auth_bypass: true,
          auth_bypass_user: { id: 'bypass-user-id', email: 'bypass@example.com' },
          auth_bypass_token: 'bypass-token-123',
        });
      }
      if (url === '/users/me') {
        resolveProfileFetch(true);
        return Promise.resolve(mockProfile);
      }
      return Promise.resolve(null);
    });

    await initAuth();

    // In bypass mode, initAuth doesn't auto-sign-in.
    // signIn() triggers the bypass session + profile fetch.
    signIn();

    // Wait for the async profile fetch to complete
    await profilePromise;
    // Allow microtasks to flush
    await new Promise((r) => setTimeout(r, 0));

    expect(mockApiGet).toHaveBeenCalledWith(
      '/users/me',
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: 'Bearer bypass-token-123' }),
      })
    );

    createRoot((dispose) => {
      const auth = useAuth();
      expect(auth.profile()?.display_name).toBe('Bypass User');
      expect(auth.profile()?.cities).toEqual(['Amsterdam']);
      expect(auth.profileLoaded()).toBe(true);
      dispose();
    });
  });
});
