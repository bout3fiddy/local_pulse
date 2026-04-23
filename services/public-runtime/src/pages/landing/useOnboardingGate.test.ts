import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { UserProfile } from '@localpulse/api-contracts';
import type { AuthEvent } from '@/stores/auth';
import { useOnboardingGate, isProfileComplete } from './useOnboardingGate';

const markOnboardingPromptedMock = vi
  .fn()
  .mockResolvedValue({ onboarding_prompted_at: '2024-01-01T00:00:00.000Z' });

vi.mock('@/lib/api/users', () => ({
  markOnboardingPrompted: (...args: unknown[]) => markOnboardingPromptedMock(...args),
}));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'token-1',
  isAuthBypassed: () => false,
}));

vi.mock('@/lib/toast/runtime', async () =>
  (await import('@/test-utils/mockToast')).mockToastStore(),
);
import { resetMockToastStore, toastStoreMock } from '@/test-utils/mockToast';

describe('useOnboardingGate', () => {
  beforeEach(() => {
    markOnboardingPromptedMock.mockReset();
    markOnboardingPromptedMock.mockResolvedValue({
      onboarding_prompted_at: '2024-01-01T00:00:00.000Z',
    });
    resetMockToastStore();
    window.localStorage.clear();
  });

  it('opens onboarding modal once on first sign-in when profile incomplete', () => {
    const [user, setUser] = createSignal<{
      id: string;
      created_at?: string;
      last_sign_in_at?: string | null;
    } | null>(null);
    const [profile, setProfile] = createSignal<UserProfile | null>(null);
    const [profileLoaded, setProfileLoaded] = createSignal(false);
    const [initialized, setInitialized] = createSignal(false);
    const [authEvent, setAuthEvent] = createSignal<AuthEvent>(null);

    let state!: ReturnType<typeof useOnboardingGate>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useOnboardingGate({ user, profile, profileLoaded, initialized, authEvent });
    });

    setInitialized(true);
    setUser({
      id: 'user-1',
      created_at: '2024-01-01T00:00:00.000Z',
      last_sign_in_at: '2024-01-01T00:00:00.000Z',
    });
    setProfile({
      id: 'user-1',
      email: 'user@example.com',
      display_name: '',
      avatar_url: null,
      cities: [],
      likes_count: 0,
      likes: [],
      onboarding_prompted_at: null,
    });
    setProfileLoaded(true);
    setAuthEvent('SIGNED_IN');

    expect(state.showOnboardingModal()).toBe(true);
    expect(markOnboardingPromptedMock).toHaveBeenCalledTimes(1);

    setProfileLoaded(true);
    expect(markOnboardingPromptedMock).toHaveBeenCalledTimes(1);

    state.handleOnboardingOpenChange(false);
    expect(state.showOnboardingModal()).toBe(false);

    dispose();
  });

  it('does not auto-open onboarding modal when already prompted', () => {
    const [user, setUser] = createSignal<{ id: string } | null>(null);
    const [profile, setProfile] = createSignal<UserProfile | null>(null);
    const [profileLoaded, setProfileLoaded] = createSignal(false);
    const [initialized, setInitialized] = createSignal(false);
    const [authEvent, setAuthEvent] = createSignal<AuthEvent>(null);

    let state!: ReturnType<typeof useOnboardingGate>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useOnboardingGate({ user, profile, profileLoaded, initialized, authEvent });
    });

    setInitialized(true);
    setUser({ id: 'user-1', created_at: '2024-01-01T00:00:00.000Z', last_sign_in_at: '2024-01-01T00:00:00.000Z' });
    setProfile({
      id: 'user-1',
      email: 'user@example.com',
      display_name: 'User',
      avatar_url: null,
      cities: ['Amsterdam'],
      likes_count: 0,
      likes: [],
      onboarding_prompted_at: '2024-01-01T00:00:00.000Z',
    });
    setProfileLoaded(true);
    setAuthEvent('SIGNED_IN');

    expect(state.showOnboardingModal()).toBe(false);
    expect(markOnboardingPromptedMock).not.toHaveBeenCalled();

    dispose();
  });

  it('does not reopen onboarding after it has been seen', () => {
    const [user, setUser] = createSignal<{
      id: string;
      created_at?: string;
      last_sign_in_at?: string | null;
    } | null>(null);
    const [profile, setProfile] = createSignal<UserProfile | null>(null);
    const [profileLoaded, setProfileLoaded] = createSignal(false);
    const [initialized, setInitialized] = createSignal(false);
    const [authEvent, setAuthEvent] = createSignal<AuthEvent>(null);

    window.localStorage.setItem('lp:onboarding-seen:user-1', 'true');

    let state!: ReturnType<typeof useOnboardingGate>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useOnboardingGate({ user, profile, profileLoaded, initialized, authEvent });
    });

    setInitialized(true);
    setUser({
      id: 'user-1',
      created_at: '2024-01-01T00:00:00.000Z',
      last_sign_in_at: '2024-01-01T00:00:00.000Z',
    });
    setProfile({
      id: 'user-1',
      email: 'user@example.com',
      display_name: '',
      avatar_url: null,
      cities: [],
      likes_count: 0,
      likes: [],
      onboarding_prompted_at: null,
    });
    setProfileLoaded(true);
    setAuthEvent('SIGNED_IN');

    expect(state.showOnboardingModal()).toBe(false);

    dispose();
  });

  it('treats missing timestamps as first sign-in fallback', () => {
    const [user, setUser] = createSignal<{
      id: string;
      created_at?: string;
      last_sign_in_at?: string | null;
    } | null>(null);
    const [profile, setProfile] = createSignal<UserProfile | null>(null);
    const [profileLoaded, setProfileLoaded] = createSignal(false);
    const [initialized, setInitialized] = createSignal(false);
    const [authEvent, setAuthEvent] = createSignal<AuthEvent>(null);

    let state!: ReturnType<typeof useOnboardingGate>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useOnboardingGate({ user, profile, profileLoaded, initialized, authEvent });
    });

    setInitialized(true);
    setUser({ id: 'user-1' });
    setProfile({
      id: 'user-1',
      email: 'user@example.com',
      display_name: '',
      avatar_url: null,
      cities: [],
      likes_count: 0,
      likes: [],
      onboarding_prompted_at: null,
    });
    setProfileLoaded(true);
    setAuthEvent('SIGNED_IN');

    expect(state.showOnboardingModal()).toBe(true);
    expect(markOnboardingPromptedMock).toHaveBeenCalledTimes(1);

    dispose();
  });

  it('retries markOnboardingPrompted once on failure, then toasts', async () => {
    markOnboardingPromptedMock
      .mockRejectedValueOnce(new Error('first attempt failed'))
      .mockRejectedValueOnce(new Error('retry also failed'));

    const [user, setUser] = createSignal<{
      id: string;
      created_at?: string;
      last_sign_in_at?: string | null;
    } | null>(null);
    const [profile, setProfile] = createSignal<UserProfile | null>(null);
    const [profileLoaded, setProfileLoaded] = createSignal(false);
    const [initialized, setInitialized] = createSignal(false);
    const [authEvent, setAuthEvent] = createSignal<AuthEvent>(null);

    let dispose = () => {};
    createRoot((cleanup) => {
      dispose = cleanup;
      useOnboardingGate({ user, profile, profileLoaded, initialized, authEvent });
    });

    setInitialized(true);
    setUser({
      id: 'user-retry',
      created_at: '2024-01-01T00:00:00.000Z',
      last_sign_in_at: '2024-01-01T00:00:00.000Z',
    });
    setProfile({
      id: 'user-retry',
      email: 'user@example.com',
      display_name: '',
      avatar_url: null,
      cities: [],
      likes_count: 0,
      likes: [],
      onboarding_prompted_at: null,
    });
    setProfileLoaded(true);
    setAuthEvent('SIGNED_IN');

    // Both attempts run sequentially after the effect fires.
    await new Promise((r) => setTimeout(r, 0));
    await new Promise((r) => setTimeout(r, 0));

    expect(markOnboardingPromptedMock).toHaveBeenCalledTimes(2);
    expect(toastStoreMock.showError).toHaveBeenCalledTimes(1);

    dispose();
  });
});

describe('isProfileComplete', () => {
  it('returns false for null profile', () => {
    expect(isProfileComplete(null)).toBe(false);
  });

  it('returns false when display_name is empty', () => {
    expect(
      isProfileComplete({
        id: 'user-1',
        email: 'user@example.com',
        display_name: '',
        avatar_url: null,
        cities: ['Amsterdam'],
        likes_count: 0,
        likes: [],
      })
    ).toBe(false);
  });

  it('returns false when cities is empty', () => {
    expect(
      isProfileComplete({
        id: 'user-1',
        email: 'user@example.com',
        display_name: 'User',
        avatar_url: null,
        cities: [],
        likes_count: 0,
        likes: [],
      })
    ).toBe(false);
  });

  it('returns true when display_name and cities are present', () => {
    expect(
      isProfileComplete({
        id: 'user-1',
        email: 'user@example.com',
        display_name: 'User',
        avatar_url: null,
        cities: ['Amsterdam'],
        likes_count: 0,
        likes: [],
      })
    ).toBe(true);
  });
});
