import { createRoot } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// Mock the auth store
const mockSignInWithOAuth = vi.fn();
const mockLoading = vi.fn(() => false);
const mockError = vi.fn((): string | null => null);

vi.mock('@/stores/auth', () => ({
  signInWithOAuth: (...args: unknown[]) => mockSignInWithOAuth(...args),
  useAuth: () => ({
    loading: mockLoading,
    error: mockError,
  }),
}));

import { useOAuthSignIn } from './useOAuthSignIn';

describe('useOAuthSignIn', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockSignInWithOAuth.mockResolvedValue(undefined);
    mockLoading.mockReturnValue(false);
    mockError.mockReturnValue(null);
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it('returns loading and error from useAuth', () => {
    mockLoading.mockReturnValue(true);
    mockError.mockReturnValue('Some error');

    createRoot((dispose) => {
      const state = useOAuthSignIn();

      expect(state.loading()).toBe(true);
      expect(state.error()).toBe('Some error');

      dispose();
    });
  });

  it('initially has signingIn as null', () => {
    createRoot((dispose) => {
      const state = useOAuthSignIn();

      expect(state.signingIn()).toBeNull();

      dispose();
    });
  });

  it('sets signingIn to provider during OAuth flow', async () => {
    let resolvePromise: () => void = () => {};
    mockSignInWithOAuth.mockImplementation(
      () => new Promise<void>((resolve) => {
        resolvePromise = resolve;
      }),
    );

    await new Promise<void>((done) => {
      createRoot(async (dispose) => {
        const state = useOAuthSignIn();

        const handlePromise = state.handleOAuth('google');

        // Should be signing in with google
        expect(state.signingIn()).toBe('google');

        // Complete the sign-in
        resolvePromise();
        await handlePromise;

        // Should be null after completion
        expect(state.signingIn()).toBeNull();

        dispose();
        done();
      });
    });
  });

  it('calls signInWithOAuth with the correct provider', async () => {
    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const state = useOAuthSignIn();

        await state.handleOAuth('spotify');

        expect(mockSignInWithOAuth).toHaveBeenCalledWith('spotify');

        dispose();
        resolve();
      });
    });
  });

  it('clears signingIn even when OAuth fails', async () => {
    mockSignInWithOAuth.mockRejectedValue(new Error('Failed'));

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const state = useOAuthSignIn();

        try {
          await state.handleOAuth('apple');
        } catch {
          // Expected to fail
        }

        expect(state.signingIn()).toBeNull();

        dispose();
        resolve();
      });
    });
  });

  it('handles multiple providers correctly', async () => {
    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const state = useOAuthSignIn();

        await state.handleOAuth('google');
        expect(mockSignInWithOAuth).toHaveBeenLastCalledWith('google');

        await state.handleOAuth('spotify');
        expect(mockSignInWithOAuth).toHaveBeenLastCalledWith('spotify');

        await state.handleOAuth('apple');
        expect(mockSignInWithOAuth).toHaveBeenLastCalledWith('apple');

        expect(mockSignInWithOAuth).toHaveBeenCalledTimes(3);

        dispose();
        resolve();
      });
    });
  });
});
