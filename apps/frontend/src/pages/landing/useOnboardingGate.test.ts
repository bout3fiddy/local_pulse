import { createRoot, createSignal } from 'solid-js';
import { describe, expect, it } from 'vitest';
import { useOnboardingGate } from './useOnboardingGate';
import type { UserProfile } from '@/types/auth';

describe('useOnboardingGate', () => {
  it('toggles onboarding modal based on profile state', () => {
    const [user, setUser] = createSignal<{ id: string } | null>(null);
    const [profile, setProfile] = createSignal<UserProfile | null>(null);
    const [initialized, setInitialized] = createSignal(false);

    let state!: ReturnType<typeof useOnboardingGate>;
    let dispose = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useOnboardingGate({ user, profile, initialized });
    });

    expect(state.showOnboardingModal()).toBe(false);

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
    });

    expect(state.showOnboardingModal()).toBe(true);

    state.handleOnboardingOpenChange(false);
    expect(state.showOnboardingModal()).toBe(false);

    dispose();
  });
});
