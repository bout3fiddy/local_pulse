import { createMemo, createSignal, onMount } from 'solid-js';
import {
  buildConsentPreferences,
  readConsentPreferences,
  writeConsentPreferences,
  type ConsentPreferences,
} from '@/lib/consent';
import { requestLocationSnapshot } from '@/lib/location';

interface ConsentState {
  showConsentModal: () => boolean;
  consentPreferences: () => ConsentPreferences | null;
  consentForModal: () => ConsentPreferences;
  openConsentModal: () => void;
  handleConsentOpenChange: (open: boolean) => void;
  handleConsentSave: (preferences: ConsentPreferences) => void;
  acceptAll: () => void;
  rejectAll: () => void;
}

export function useConsentState(): ConsentState {
  const [showConsentModal, setShowConsentModal] = createSignal(false);
  const [consentPreferences, setConsentPreferences] = createSignal<ConsentPreferences | null>(null);
  const [hasStoredConsent, setHasStoredConsent] = createSignal(false);

  const consentForModal = createMemo(
    () => consentPreferences() ?? buildConsentPreferences(false, false)
  );

  const applyConsent = (preferences: ConsentPreferences) => {
    setConsentPreferences(preferences);
    writeConsentPreferences(preferences);
    setHasStoredConsent(true);
    setShowConsentModal(false);
    if (preferences.location) {
      void requestLocationSnapshot();
    }
  };

  const handleConsentSave = (preferences: ConsentPreferences) => {
    applyConsent(buildConsentPreferences(preferences.analytics, preferences.location));
  };

  const handleConsentOpenChange = (open: boolean) => {
    if (open) {
      setShowConsentModal(true);
      return;
    }

    if (!hasStoredConsent()) {
      applyConsent(buildConsentPreferences(false, false));
      return;
    }

    setShowConsentModal(false);
  };

  onMount(() => {
    const stored = readConsentPreferences();
    if (stored) {
      setConsentPreferences(stored);
      setHasStoredConsent(true);
    } else {
      setShowConsentModal(true);
    }
  });

  return {
    showConsentModal,
    consentPreferences,
    consentForModal,
    openConsentModal: () => setShowConsentModal(true),
    handleConsentOpenChange,
    handleConsentSave,
    acceptAll: () => applyConsent(buildConsentPreferences(true, true)),
    rejectAll: () => applyConsent(buildConsentPreferences(false, false)),
  };
}
