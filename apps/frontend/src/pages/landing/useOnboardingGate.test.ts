import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it } from 'vitest';
import { useOnboardingGate } from './useOnboardingGate';
import type { UserProfile } from '@/types/auth';
import type { AuthChangeEvent } from '@supabase/auth-js';

describe('useOnboardingGate', () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it('toggles onboarding modal based on profile state after sign-in', () => {
    const [user, setUser] = createSignal<{
      id: string;
      created_at?: string;
      last_sign_in_at?: string | null;
    } | null>(null);
    const [profile, setProfile] = createSignal<UserProfile | null>(null);
    const [initialized, setInitialized] = createSignal(false);
    const [authEvent, setAuthEvent] = createSignal<AuthChangeEvent | null>(null);

    let state!: ReturnType<typeof useOnboardingGate>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useOnboardingGate({ user, profile, initialized, authEvent });
    });

    expect(state.showOnboardingModal()).toBe(false);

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
    });
    setAuthEvent('SIGNED_IN');

    expect(state.showOnboardingModal()).toBe(true);
    expect(window.localStorage.getItem('lp:onboarding-seen:user-1')).toBe('true');

    state.handleOnboardingOpenChange(false);
    expect(state.showOnboardingModal()).toBe(false);

    dispose();
  });

  it('does not auto-open onboarding modal without sign-in event', () => {
    const [user, setUser] = createSignal<{
      id: string;
      created_at?: string;
      last_sign_in_at?: string | null;
    } | null>(null);
    const [profile, setProfile] = createSignal<UserProfile | null>(null);
    const [initialized, setInitialized] = createSignal(false);
    const [authEvent, setAuthEvent] = createSignal<AuthChangeEvent | null>(null);

    let state!: ReturnType<typeof useOnboardingGate>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useOnboardingGate({ user, profile, initialized, authEvent });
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
    });
    setAuthEvent('INITIAL_SESSION');

    expect(state.showOnboardingModal()).toBe(false);

    dispose();
  });

  it('does not auto-open onboarding modal after subsequent sign-ins', () => {
    const [user, setUser] = createSignal<{
      id: string;
      created_at?: string;
      last_sign_in_at?: string | null;
    } | null>(null);
    const [profile, setProfile] = createSignal<UserProfile | null>(null);
    const [initialized, setInitialized] = createSignal(false);
    const [authEvent, setAuthEvent] = createSignal<AuthChangeEvent | null>(null);

    let state!: ReturnType<typeof useOnboardingGate>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useOnboardingGate({ user, profile, initialized, authEvent });
    });

    setInitialized(true);
    setUser({
      id: 'user-1',
      created_at: '2024-01-01T00:00:00.000Z',
      last_sign_in_at: '2024-06-01T00:00:00.000Z',
    });
    setProfile({
      id: 'user-1',
      email: 'user@example.com',
      display_name: '',
      avatar_url: null,
      cities: [],
      likes_count: 0,
      likes: [],
    });
    setAuthEvent('SIGNED_IN');

    expect(state.showOnboardingModal()).toBe(false);

    dispose();
  });

  it('does not reopen onboarding after it has been seen', () => {
    const [user, setUser] = createSignal<{
      id: string;
      created_at?: string;
      last_sign_in_at?: string | null;
    } | null>(null);
    const [profile, setProfile] = createSignal<UserProfile | null>(null);
    const [initialized, setInitialized] = createSignal(false);
    const [authEvent, setAuthEvent] = createSignal<AuthChangeEvent | null>(null);

    window.localStorage.setItem('lp:onboarding-seen:user-1', 'true');

    let state!: ReturnType<typeof useOnboardingGate>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useOnboardingGate({ user, profile, initialized, authEvent });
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
    });
    setAuthEvent('SIGNED_IN');

    expect(state.showOnboardingModal()).toBe(false);

    dispose();
  });
});
