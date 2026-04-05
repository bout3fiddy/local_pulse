import { createRoot } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// Mock dependencies before importing auth store
const mockApiGet = vi.fn();
const mockSignIn = vi.fn();
const mockSignOut = vi.fn(() => Promise.resolve());
const mockValidateSession = vi.fn(() => Promise.resolve(null));
const mockGetSessionToken = vi.fn(() => null);
const mockOnSessionCreated = vi.fn(() => () => {});
const mockOnSessionExpired = vi.fn(() => () => {});

vi.mock('@/lib/auth', () => ({
  createAdapter: () => ({
    init: () => () => {},
    getSessionToken: () => mockGetSessionToken(),
    validateSession: () => mockValidateSession(),
    signIn: () => mockSignIn(),
    signOut: () => mockSignOut(),
    onSessionCreated: (_cb: (token: string) => void) => { mockOnSessionCreated(); return () => {}; },
    onSessionExpired: (_cb: () => void) => { mockOnSessionExpired(); return () => {}; },
  }),
}));

vi.mock('@/lib/api/client', () => ({
  api: {
    get: (...args: unknown[]) => mockApiGet(...args),
  },
}));

vi.mock('@/lib/api/auth', () => ({
  buildAuthHeaders: (token: string) => ({ Authorization: `Bearer ${token}` }),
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

describe('auth store', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockApiGet.mockImplementation((url: string) => {
      if (url === '/auth/config') {
        return Promise.resolve({
          provider: 'hanko',
          provider_config: { api_url: 'https://hanko.example.com' },
        });
      }
      return Promise.resolve(null);
    });
  });

  afterEach(() => {
    vi.clearAllMocks();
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
    it('sets error when provider_config api_url is missing', async () => {
      mockApiGet.mockImplementation((url: string) => {
        if (url === '/auth/config') {
          return Promise.resolve({
            provider: 'hanko',
            provider_config: {},
          });
        }
        return Promise.resolve(null);
      });

      await initAuth();

      createRoot((dispose) => {
        const auth = useAuth();

        expect(auth.error()).toBe('Authentication is misconfigured');

        dispose();
      });
    });
  });
});
