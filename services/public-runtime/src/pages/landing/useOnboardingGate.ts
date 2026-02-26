import { createEffect, createSignal } from 'solid-js';
import type { UserProfile } from '@/types/auth';
import type { AuthChangeEvent } from '@supabase/auth-js';
import { getAccessToken } from '@/stores/auth';
import { markOnboardingPrompted } from '@/lib/api/users';

interface OnboardingGateOptions {
  user: () => { id: string; created_at?: string; last_sign_in_at?: string | null } | null;
  profile: () => UserProfile | null;
  profileLoaded: () => boolean;
  initialized: () => boolean;
  authEvent: () => AuthChangeEvent | null;
}

interface OnboardingGateState {
  showOnboardingModal: () => boolean;
  handleOnboardingOpenChange: (open: boolean) => void;
}

const FIRST_SIGN_IN_WINDOW_MS = 5 * 60 * 1000;
const ONBOARDING_STORAGE_PREFIX = 'lp:onboarding-seen:';

function getOnboardingStorageKey(userId: string): string {
  return `${ONBOARDING_STORAGE_PREFIX}${userId}`;
}

function hasSeenOnboarding(userId: string): boolean {
  if (typeof window === 'undefined') {
    return false;
  }
  try {
    return window.localStorage.getItem(getOnboardingStorageKey(userId)) === 'true';
  } catch {
    // Local storage can be unavailable in private mode or locked environments.
    return false;
  }
}

function markOnboardingSeen(userId: string): void {
  if (typeof window === 'undefined') {
    return;
  }
  try {
    window.localStorage.setItem(getOnboardingStorageKey(userId), 'true');
  } catch {
    // Best-effort persistence; onboarding should not block if storage is unavailable.
  }
}

export function useOnboardingGate(options: OnboardingGateOptions): OnboardingGateState {
  const [showOnboardingModal, setShowOnboardingModal] = createSignal(false);
  const [onboardingDismissed, setOnboardingDismissed] = createSignal(false);
  const [promptedThisSession, setPromptedThisSession] = createSignal(false);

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

  const markPrompted = async (): Promise<void> => {
    const token = getAccessToken();
    if (!token) return;
    try {
      await markOnboardingPrompted(token);
    } catch {
      // Best-effort: failing to persist should not block onboarding UI.
    }
  };

  const handleOnboardingOpenChange = (open: boolean) => {
    setShowOnboardingModal(open);
    if (!open) {
      setOnboardingDismissed(true);
      const currentUser = options.user();
      if (currentUser?.id) {
        markOnboardingSeen(currentUser.id);
      }
    }
  };

  createEffect(() => {
    if (!options.initialized()) {
      return;
    }

    if (!options.user()) {
      setShowOnboardingModal(false);
      setOnboardingDismissed(false);
      setPromptedThisSession(false);
      return;
    }

    if (!options.profileLoaded()) {
      return;
    }

    const userId = options.user()?.id;
    if (!userId) {
      return;
    }

    if (hasSeenOnboarding(userId)) {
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
    if (currentProfile?.onboarding_prompted_at) {
      return;
    }

    const needsProfile =
      !currentProfile?.display_name ||
      (currentProfile?.cities?.length ?? 0) === 0;

    if (!needsProfile) {
      return;
    }

    if (!promptedThisSession()) {
      setPromptedThisSession(true);
      void markPrompted();
    }

    setShowOnboardingModal(true);
    markOnboardingSeen(userId);
  });

  return {
    showOnboardingModal,
    handleOnboardingOpenChange,
  };
}
