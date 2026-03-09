import { beforeEach, describe, expect, it, vi } from 'vitest';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
}));

vi.mock('@/lib/api', () => ({
  api: apiMock,
}));

const loadWorkosModule = async () => import('./workos');

describe('workos client', () => {
  beforeEach(() => {
    vi.resetModules();
    apiMock.get.mockReset();
  });

  describe('getAuthConfig', () => {
    it('fetches /auth/config and caches the result', async () => {
      apiMock.get.mockResolvedValue({
        provider: 'workos',
        workos_client_id: 'client_test123',
        redirect_uri: 'https://localpulse.nl/auth/callback',
      });

      const { getAuthConfig } = await loadWorkosModule();

      const config1 = await getAuthConfig();
      const config2 = await getAuthConfig();

      expect(apiMock.get).toHaveBeenCalledTimes(1);
      expect(apiMock.get).toHaveBeenCalledWith('/auth/config');
      expect(config1).toBe(config2);
      expect(config1.provider).toBe('workos');
      expect(config1.workos_client_id).toBe('client_test123');
    });
  });

  describe('getSignInUrl', () => {
    it('constructs correct authorization URL with required params', async () => {
      const { getSignInUrl } = await loadWorkosModule();

      const url = getSignInUrl('client_abc', 'https://localpulse.nl/auth/callback');

      expect(url).toContain('https://api.workos.com/user_management/authorize?');
      expect(url).toContain('client_id=client_abc');
      expect(url).toContain('redirect_uri=https%3A%2F%2Flocalpulse.nl%2Fauth%2Fcallback');
      expect(url).toContain('response_type=code');
      expect(url).toContain('provider=authkit');
    });

    it('includes state param when returnTo is provided', async () => {
      const { getSignInUrl } = await loadWorkosModule();

      const url = getSignInUrl('client_abc', 'https://localpulse.nl/auth/callback', {
        returnTo: '/events',
      });

      expect(url).toContain('state=%2Fevents');
    });

    it('includes login_hint param when provided', async () => {
      const { getSignInUrl } = await loadWorkosModule();

      const url = getSignInUrl('client_abc', 'https://localpulse.nl/auth/callback', {
        loginHint: 'user@example.com',
      });

      expect(url).toContain('login_hint=user%40example.com');
    });

    it('includes screen_hint param when provided', async () => {
      const { getSignInUrl } = await loadWorkosModule();

      const url = getSignInUrl('client_abc', 'https://localpulse.nl/auth/callback', {
        screenHint: 'sign-up',
      });

      expect(url).toContain('screen_hint=sign-up');
    });
  });

  describe('refreshAccessToken', () => {
    it('calls POST /auth/refresh with credentials', async () => {
      const mockFetch = vi.fn().mockResolvedValue({
        ok: true,
        json: () =>
          Promise.resolve({
            access_token: 'new-token',
            expires_in: 300,
            user: {
              id: 'user-123',
              email: 'user@example.com',
              created_at: '2026-03-01T00:00:00Z',
              last_sign_in_at: '2026-03-02T00:00:00Z',
            },
          }),
      });
      vi.stubGlobal('fetch', mockFetch);

      const { refreshAccessToken } = await loadWorkosModule();

      const result = await refreshAccessToken();

      expect(result).not.toBeNull();
      if (!result) {
        throw new Error('Expected refresh result');
      }
      expect(mockFetch).toHaveBeenCalledWith('/auth/refresh', {
        method: 'POST',
        credentials: 'include',
      });
      expect(result.access_token).toBe('new-token');
      expect(result.expires_in).toBe(300);
      expect(result.user.id).toBe('user-123');
      expect(result.user.created_at).toBe('2026-03-01T00:00:00Z');

      vi.unstubAllGlobals();
    });

    it('throws when refresh fails', async () => {
      const mockFetch = vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
      });
      vi.stubGlobal('fetch', mockFetch);

      const { refreshAccessToken } = await loadWorkosModule();

      await expect(refreshAccessToken()).rejects.toThrow('Session expired');

      vi.unstubAllGlobals();
    });

    it('returns null when refresh reports no active session', async () => {
      const mockFetch = vi.fn().mockResolvedValue({
        ok: true,
        status: 204,
      });
      vi.stubGlobal('fetch', mockFetch);

      const { refreshAccessToken } = await loadWorkosModule();

      await expect(refreshAccessToken()).resolves.toBeNull();

      vi.unstubAllGlobals();
    });
  });

  describe('getLogoutUrl', () => {
    it('returns the backend logout endpoint', async () => {
      const { getLogoutUrl } = await loadWorkosModule();

      expect(getLogoutUrl()).toBe('/auth/logout');
    });
  });
});
