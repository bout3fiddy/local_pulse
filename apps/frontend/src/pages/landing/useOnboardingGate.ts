import { createEffect, createSignal } from 'solid-js';
import type { UserProfile } from '@/types/auth';
import type { AuthChangeEvent } from '@supabase/auth-js';

interface OnboardingGateOptions {
  user: () => { id: string; created_at?: string; last_sign_in_at?: string | null } | null;
  profile: () => UserProfile | null;
  initialized: () => boolean;
  authEvent: () => AuthChangeEvent | null;
}

interface OnboardingGateState {
  showOnboardingModal: () => boolean;
  handleOnboardingOpenChange: (open: boolean) => void;
}

export function useOnboardingGate(options: OnboardingGateOptions): OnboardingGateState {
  const [showOnboardingModal, setShowOnboardingModal] = createSignal(false);
  const [onboardingDismissed, setOnboardingDismissed] = createSignal(false);
  const FIRST_SIGN_IN_WINDOW_MS = 5 * 60 * 1000;

  const isFirstSignIn = () => {
    const currentUser = options.user();
    if (!currentUser?.created_at) return false;
    const createdAt = currentUser.created_at;
    const lastSignIn = currentUser.last_sign_in_at;
    if (!lastSignIn) return true;
    if (lastSignIn === createdAt) return true;

    const createdAtMs = Date.parse(createdAt);
    const lastSignInMs = Date.parse(lastSignIn);
    if (Number.isNaN(createdAtMs) || Number.isNaN(lastSignInMs)) {
      return false;
    }
    return Math.abs(lastSignInMs - createdAtMs) <= FIRST_SIGN_IN_WINDOW_MS;
  };

  const handleOnboardingOpenChange = (open: boolean) => {
    setShowOnboardingModal(open);
    if (!open) {
      setOnboardingDismissed(true);
    }
  };

  createEffect(() => {
    if (!options.initialized()) {
      return;
    }

    if (!options.user()) {
      setShowOnboardingModal(false);
      setOnboardingDismissed(false);
      return;
    }

    if (onboardingDismissed()) {
      return;
    }

    if (options.authEvent() !== 'SIGNED_IN') {
      return;
    }

    if (!isFirstSignIn()) {
      return;
    }

    const currentProfile = options.profile();
    const needsProfile =
      !currentProfile?.display_name ||
      (currentProfile?.cities?.length ?? 0) === 0;

    setShowOnboardingModal(needsProfile);
  });

  return {
    showOnboardingModal,
    handleOnboardingOpenChange,
  };
}
