/**
 * Isolated test for auth bypass profile loading.
 *
 * The auth store is a module-level singleton with a "first init wins" guard,
 * so this test lives in its own file to get a fresh module scope.
 */
import { createRoot } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';

const mockGetAuthConfig = vi.fn();
const mockApiGet = vi.fn();

vi.mock('@/lib/workos', () => ({
  getAuthConfig: () => mockGetAuthConfig(),
  refreshAccessToken: vi.fn(),
  getSignInUrl: vi.fn(),
  getLogoutUrl: vi.fn(),
}));

vi.mock('@/lib/api', () => ({
  api: {
    get: (...args: unknown[]) => mockApiGet(...args),
  },
}));

import { initAuth, useAuth } from './auth';

describe('auth bypass profile loading', () => {
  it('fetches profile from API on init in bypass mode', async () => {
    const mockProfile = {
      id: 'bypass-user-id',
      email: 'bypass@example.com',
      display_name: 'Bypass User',
      avatar_url: null,
      cities: ['Amsterdam'],
      likes_count: 0,
      likes: [],
    };

    mockApiGet.mockResolvedValue(mockProfile);
    mockGetAuthConfig.mockResolvedValue({
      provider: 'workos',
      auth_bypass: true,
      auth_bypass_user: { id: 'bypass-user-id', email: 'bypass@example.com' },
      auth_bypass_token: 'bypass-token-123',
    });

    await initAuth();

    // fetchProfile should have been called via api.get('/users/me')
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
