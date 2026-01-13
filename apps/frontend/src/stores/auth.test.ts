import { createRoot } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from 'vitest';
import type { Session, User, AuthChangeEvent } from '@supabase/auth-js';
import type { UserProfile } from '@/types/auth';

// Mock dependencies before importing auth store
const mockGetSession = vi.fn();
const mockOnAuthStateChange = vi.fn();
const mockSignInWithOAuth = vi.fn();
const mockSignInWithOtp = vi.fn();
const mockSignOut = vi.fn();
const mockUnsubscribe = vi.fn();

const mockSupabaseClient = {
  auth: {
    getSession: mockGetSession,
    onAuthStateChange: mockOnAuthStateChange,
    signInWithOAuth: mockSignInWithOAuth,
    signInWithOtp: mockSignInWithOtp,
    signOut: mockSignOut,
  },
};

vi.mock('@/lib/supabase', () => ({
  initSupabase: vi.fn(() => Promise.resolve(mockSupabaseClient)),
  getSupabase: vi.fn(() => mockSupabaseClient),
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
  signInWithOAuth,
  signInWithMagicLink,
  signOut,
  refreshProfile,
  useAuth,
  getAccessToken,
} from './auth';
import { getSupabase } from '@/lib/supabase';
import { api } from '@/lib/api';
import { submitAuthStartedTelemetry, submitAuthCompletedTelemetry } from '@/lib/telemetry';

// Helper to create mock user
function createMockUser(overrides: Partial<User> = {}): User {
  return {
    id: 'user-123',
    email: 'test@example.com',
    app_metadata: {},
    user_metadata: {},
    aud: 'authenticated',
    created_at: '2024-01-01T00:00:00Z',
    ...overrides,
  } as User;
}

// Helper to create mock session
function createMockSession(overrides: Partial<Session> = {}): Session {
  return {
    access_token: 'mock-access-token',
    refresh_token: 'mock-refresh-token',
    token_type: 'bearer',
    expires_in: 3600,
    expires_at: Date.now() / 1000 + 3600,
    user: createMockUser(),
    ...overrides,
  } as Session;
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
  beforeEach(() => {
    vi.clearAllMocks();
    // Reset to default mock implementations
    mockGetSession.mockResolvedValue({ data: { session: null } });
    mockOnAuthStateChange.mockReturnValue({
      data: { subscription: { unsubscribe: mockUnsubscribe } },
    });
    mockSignInWithOAuth.mockResolvedValue({ error: null });
    mockSignInWithOtp.mockResolvedValue({ error: null });
    mockSignOut.mockResolvedValue({ error: null });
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

  describe('signInWithOAuth', () => {
    it('calls supabase signInWithOAuth with correct provider', async () => {
      const originalHash = window.location.hash;
      window.location.hash = '#deep-link';

      await signInWithOAuth('google');

      expect(mockSignInWithOAuth).toHaveBeenCalledWith({
        provider: 'google',
        options: {
          redirectTo: `${window.location.origin}${window.location.pathname}${window.location.search}`,
        },
      });

      window.location.hash = originalHash;
    });

    it('submits auth started telemetry', async () => {
      await signInWithOAuth('spotify');

      expect(submitAuthStartedTelemetry).toHaveBeenCalledWith('spotify');
    });

    it('sets error when supabase is not initialized', async () => {
      (getSupabase as Mock).mockReturnValueOnce(null);

      await signInWithOAuth('google');

      createRoot((dispose) => {
        const auth = useAuth();
        expect(auth.error()).toBe('Auth not initialized');
        dispose();
      });
    });

    it('handles auth errors', async () => {
      const authError = new Error('OAuth failed');
      mockSignInWithOAuth.mockResolvedValueOnce({ error: authError });

      await signInWithOAuth('google');

      createRoot((dispose) => {
        const auth = useAuth();
        expect(auth.error()).toBe('OAuth failed');
        dispose();
      });
    });

    it('handles non-Error exceptions', async () => {
      mockSignInWithOAuth.mockRejectedValueOnce('string error');

      await signInWithOAuth('google');

      createRoot((dispose) => {
        const auth = useAuth();
        expect(auth.error()).toBe('Sign in failed');
        dispose();
      });
    });
  });

  describe('signInWithMagicLink', () => {
    it('calls supabase signInWithOtp with email', async () => {
      const originalHash = window.location.hash;
      window.location.hash = '#deep-link';

      await signInWithMagicLink('user@example.com');

      expect(mockSignInWithOtp).toHaveBeenCalledWith({
        email: 'user@example.com',
        options: {
          emailRedirectTo: `${window.location.origin}${window.location.pathname}${window.location.search}`,
        },
      });

      window.location.hash = originalHash;
    });

    it('submits email auth started telemetry', async () => {
      await signInWithMagicLink('user@example.com');

      expect(submitAuthStartedTelemetry).toHaveBeenCalledWith('email');
    });

    it('sets error when supabase is not initialized', async () => {
      (getSupabase as Mock).mockReturnValueOnce(null);

      await signInWithMagicLink('user@example.com');

      createRoot((dispose) => {
        const auth = useAuth();
        expect(auth.error()).toBe('Auth not initialized');
        dispose();
      });
    });

    it('handles auth errors', async () => {
      const authError = new Error('Rate limit exceeded');
      mockSignInWithOtp.mockResolvedValueOnce({ error: authError });

      await signInWithMagicLink('user@example.com');

      createRoot((dispose) => {
        const auth = useAuth();
        expect(auth.error()).toBe('Rate limit exceeded');
        dispose();
      });
    });

    it('handles non-Error exceptions', async () => {
      mockSignInWithOtp.mockRejectedValueOnce({ code: 'UNKNOWN' });

      await signInWithMagicLink('user@example.com');

      createRoot((dispose) => {
        const auth = useAuth();
        expect(auth.error()).toBe('Magic link sign in failed');
        dispose();
      });
    });
  });

  describe('signOut', () => {
    it('calls supabase signOut', async () => {
      await signOut();

      expect(mockSignOut).toHaveBeenCalled();
    });

    it('does nothing when supabase is not initialized', async () => {
      (getSupabase as Mock).mockReturnValueOnce(null);

      await signOut();

      expect(mockSignOut).not.toHaveBeenCalled();
    });

    it('handles sign out errors', async () => {
      const authError = new Error('Network error');
      mockSignOut.mockResolvedValueOnce({ error: authError });

      await signOut();

      createRoot((dispose) => {
        const auth = useAuth();
        expect(auth.error()).toBe('Network error');
        dispose();
      });
    });

    it('handles non-Error exceptions', async () => {
      mockSignOut.mockRejectedValueOnce('unexpected');

      await signOut();

      createRoot((dispose) => {
        const auth = useAuth();
        expect(auth.error()).toBe('Sign out failed');
        dispose();
      });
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
});
