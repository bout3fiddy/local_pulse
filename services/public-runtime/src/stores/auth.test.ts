import { createRoot } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { UserProfile } from '@/types/auth';

// Mock dependencies before importing auth store
const mockGetAuthConfig = vi.fn();
const mockRefreshAccessToken = vi.fn();
const mockGetSignInUrl = vi.fn(
  (_clientId: string, _redirectUri: string, _options?: unknown) =>
    'https://api.workos.com/user_management/authorize?test=1',
);
const mockGetLogoutUrl = vi.fn(() => '/auth/logout');

vi.mock('@/lib/workos', () => ({
  getAuthConfig: () => mockGetAuthConfig(),
  refreshAccessToken: () => mockRefreshAccessToken(),
  getSignInUrl: (clientId: string, redirectUri: string, options?: unknown) =>
    mockGetSignInUrl(clientId, redirectUri, options),
  getLogoutUrl: () => mockGetLogoutUrl(),
}));

vi.mock('@/lib/api', () => ({
  api: {
    get: vi.fn(),
  },
}));

vi.mock('@/lib/telemetry', () => ({
  submitAuthStartedTelemetry: vi.fn(() => Promise.resolve()),
  submitAuthCompletedTelemetry: vi.fn(() => Promise.resolve()),
}));

// Import after mocks are set up
import {
  initAuth,
  signIn,
  signOut,
  refreshProfile,
  useAuth,
  getAccessToken,
  triggerTokenRefresh,
} from './auth';
import { api } from '@/lib/api';
import { submitAuthStartedTelemetry, submitAuthCompletedTelemetry } from '@/lib/telemetry';

// Helper to create a mock JWT with sub and email claims
function createMockJwt(claims: Record<string, unknown>): string {
  const header = btoa(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
  const payload = btoa(JSON.stringify(claims));
  return `${header}.${payload}.mock-signature`;
}

// Helper to create mock profile
function createMockProfile(overrides: Partial<UserProfile> = {}): UserProfile {
  return {
    id: 'user-123',
    email: 'test@example.com',
    display_name: 'Test User',
    avatar_url: 'https://example.com/avatar.jpg',
    cities: ['San Francisco'],
    likes_count: 5,
    likes: [
      {
        poster_id: 'event-1',
        title: 'Event 1',
        event_datetime: '2024-01-01T00:00:00Z',
        location: 'San Francisco',
        liked_at: '2024-01-02T00:00:00Z',
      },
      {
        poster_id: 'event-2',
        title: 'Event 2',
        event_datetime: '2024-01-03T00:00:00Z',
        location: 'Oakland',
        liked_at: '2024-01-04T00:00:00Z',
      },
    ],
    ...overrides,
  };
}

describe('auth store', () => {
  const originalLocation = window.location;

  beforeEach(() => {
    vi.clearAllMocks();
    mockGetAuthConfig.mockResolvedValue({
      provider: 'workos',
      workos_client_id: 'client_test123',
      redirect_uri: 'https://localpulse.nl/auth/callback',
    });
    mockRefreshAccessToken.mockRejectedValue(new Error('No session'));
  });

  afterEach(() => {
    vi.clearAllMocks();
    Object.defineProperty(window, 'location', {
      value: originalLocation,
      writable: true,
      configurable: true,
    });
  });

  describe('useAuth', () => {
    it('returns auth state signals', () => {
      createRoot((dispose) => {
        const auth = useAuth();

        expect(auth.user).toBeDefined();
        expect(auth.session).toBeDefined();
        expect(auth.profile).toBeDefined();
        expect(auth.profileLoaded).toBeDefined();
        expect(auth.loading).toBeDefined();
        expect(auth.initialized).toBeDefined();
        expect(auth.error).toBeDefined();
        expect(auth.refreshProfile).toBeDefined();
        expect(auth.isAuthenticated).toBeDefined();

        dispose();
      });
    });

    it('isAuthenticated returns false when no user', () => {
      createRoot((dispose) => {
        const auth = useAuth();

        expect(auth.isAuthenticated()).toBe(false);

        dispose();
      });
    });
  });

  describe('getAccessToken', () => {
    it('returns null when no session', () => {
      const token = getAccessToken();
      expect(token).toBeNull();
    });
  });

  describe('signIn', () => {
    it('is exported as a function', () => {
      expect(signIn).toBeTypeOf('function');
    });
  });

  describe('signOut', () => {
    it('is exported as a function', () => {
      expect(signOut).toBeTypeOf('function');
    });
  });

  describe('triggerTokenRefresh', () => {
    it('is exported as a function', () => {
      expect(triggerTokenRefresh).toBeTypeOf('function');
    });
  });

  describe('refreshProfile', () => {
    it('is exported as a function', () => {
      expect(refreshProfile).toBeTypeOf('function');
    });

    it('can be called without error when no session exists', async () => {
      // When no session exists, refreshProfile should complete without throwing
      await expect(refreshProfile()).resolves.toBeUndefined();
    });
  });

  describe('signIn behavior', () => {
    it('fails fast when redirect_uri is missing', async () => {
      mockGetAuthConfig.mockResolvedValueOnce({
        provider: 'workos',
        workos_client_id: 'client_test123',
        redirect_uri: null,
      });

      Object.defineProperty(window, 'location', {
        value: {
          ...originalLocation,
          pathname: '/events',
          search: '?city=ams',
          href: 'https://localpulse.nl/events?city=ams',
        },
        writable: true,
        configurable: true,
      });

      await initAuth();

      createRoot((dispose) => {
        const auth = useAuth();

        signIn();

        expect(mockGetSignInUrl).not.toHaveBeenCalled();
        expect(submitAuthStartedTelemetry).not.toHaveBeenCalled();
        expect(auth.error()).toBe('Authentication is misconfigured');

        dispose();
      });
    });
  });
});
