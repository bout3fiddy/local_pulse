import { createEffect, createSignal } from 'solid-js';
import type { UserProfile } from '@/types/auth';

interface OnboardingGateOptions {
  user: () => { id: string } | null;
  profile: () => UserProfile | null;
  initialized: () => boolean;
}

interface OnboardingGateState {
  showOnboardingModal: () => boolean;
  handleOnboardingOpenChange: (open: boolean) => void;
}

export function useOnboardingGate(options: OnboardingGateOptions): OnboardingGateState {
  const [showOnboardingModal, setShowOnboardingModal] = createSignal(false);
  const [onboardingDismissed, setOnboardingDismissed] = createSignal(false);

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
