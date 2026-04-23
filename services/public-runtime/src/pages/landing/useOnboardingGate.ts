import { createEffect, createSignal } from 'solid-js';
import type { UserProfile } from '@localpulse/api-contracts';
import type { AuthEvent } from '@/stores/auth';
import { getAccessToken, isAuthBypassed } from '@/stores/auth';
import { markOnboardingPrompted } from '@/lib/api/users';
import { showError } from '@/lib/toast/runtime';

interface OnboardingGateOptions {
  user: () => { id: string; created_at?: string; last_sign_in_at?: string | null } | null;
  profile: () => UserProfile | null;
  profileLoaded: () => boolean;
  initialized: () => boolean;
  authEvent: () => AuthEvent | null;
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
  if (typeof window === 'undefined') return false;
  try {
    return window.localStorage.getItem(getOnboardingStorageKey(userId)) === 'true';
  } catch {
    return false;
  }
}

function markOnboardingSeen(userId: string): void {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(getOnboardingStorageKey(userId), 'true');
  } catch {
    // Best-effort persistence; onboarding should not block if storage is unavailable.
  }
}

/**
 * Persist the "onboarding modal was shown" timestamp. A failure leaves
 * `onboarding_prompted_at` null on the profile, which would re-prompt
 * the modal on next reload — so retry once before surfacing the toast.
 */
async function markOnboardingPromptedWithRetry(token: string): Promise<void> {
  try {
    await markOnboardingPrompted(token);
    return;
  } catch {
    // first attempt failed — fall through to one retry
  }
  try {
    await markOnboardingPrompted(token);
  } catch {
    showError('We could not save your onboarding state. You may see this again on reload.');
  }
}

/** Pure predicate: does this profile still need onboarding completion? */
export function isProfileComplete(profile: UserProfile | null): boolean {
  if (!profile) return false;
  return !!profile.display_name && (profile.cities?.length ?? 0) > 0;
}

function isFirstSignIn(user: { created_at?: string; last_sign_in_at?: string | null }): boolean {
  if (!user.created_at) return true;
  const { created_at: createdAt, last_sign_in_at: lastSignIn } = user;
  if (!lastSignIn || lastSignIn === createdAt) return true;
  const createdAtMs = Date.parse(createdAt);
  const lastSignInMs = Date.parse(lastSignIn);
  if (Number.isNaN(createdAtMs) || Number.isNaN(lastSignInMs)) return false;
  return Math.abs(lastSignInMs - createdAtMs) <= FIRST_SIGN_IN_WINDOW_MS;
}

export function useOnboardingGate(options: OnboardingGateOptions): OnboardingGateState {
  const [showOnboardingModal, setShowOnboardingModal] = createSignal(false);
  const [onboardingDismissed, setOnboardingDismissed] = createSignal(false);
  const [promptedThisSession, setPromptedThisSession] = createSignal(false);

  const handleOnboardingOpenChange = (open: boolean) => {
    setShowOnboardingModal(open);
    if (!open) {
      setOnboardingDismissed(true);
      const currentUser = options.user();
      if (currentUser?.id) markOnboardingSeen(currentUser.id);
    }
  };

  createEffect(() => {
    if (!options.initialized()) return;
    if (isAuthBypassed()) return;

    if (!options.user()) {
      setShowOnboardingModal(false);
      setOnboardingDismissed(false);
      setPromptedThisSession(false);
      return;
    }

    if (!options.profileLoaded()) return;

    const userId = options.user()?.id;
    if (!userId || hasSeenOnboarding(userId) || onboardingDismissed()) return;
    if (options.authEvent() !== 'SIGNED_IN') return;

    const currentUser = options.user();
    if (!currentUser || !isFirstSignIn(currentUser)) return;

    const currentProfile = options.profile();
    if (currentProfile?.onboarding_prompted_at || isProfileComplete(currentProfile)) return;

    if (!promptedThisSession()) {
      setPromptedThisSession(true);
      const token = getAccessToken();
      if (token) {
        void markOnboardingPromptedWithRetry(token);
      }
    }

    setShowOnboardingModal(true);
    markOnboardingSeen(userId);
  });

  return { showOnboardingModal, handleOnboardingOpenChange };
}
