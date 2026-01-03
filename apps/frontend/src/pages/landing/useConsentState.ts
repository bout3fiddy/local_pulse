import { createMemo, createSignal, onMount } from 'solid-js';
import {
  buildConsentPreferences,
  clearAnonId,
  readConsentPreferences,
  writeConsentPreferences,
  type AnalyticsLevel,
  type ConsentPreferences,
} from '@/lib/consent';
import { deleteAnalyticsData } from '@/lib/telemetry';
import { showError, showSuccess } from '@/stores/toast';

interface ConsentState {
  showConsentBanner: () => boolean;
  showConsentModal: () => boolean;
  consentPreferences: () => ConsentPreferences | null;
  consentForModal: () => ConsentPreferences;
  openConsentModal: () => void;
  handleConsentOpenChange: (open: boolean) => void;
  handleConsentSave: (preferences: ConsentPreferences) => void;
  acceptAll: () => void;
  rejectAll: () => void;
  keepMinimal: () => void;
  enableRicher: () => void;
  optOut: () => void;
  dismissBanner: () => void;
  deleteAnalytics: () => Promise<void>;
}

export function useConsentState(): ConsentState {
  const [showConsentBanner, setShowConsentBanner] = createSignal(false);
  const [showConsentModal, setShowConsentModal] = createSignal(false);
  const [consentPreferences, setConsentPreferences] = createSignal<ConsentPreferences | null>(null);

  const consentForModal = createMemo(
    () => consentPreferences() ?? buildConsentPreferences('minimal', false)
  );

  const applyConsent = async (preferences: ConsentPreferences) => {
    setConsentPreferences(preferences);
    const clearedAnonId = writeConsentPreferences(preferences);

    // If downgrading from full analytics, delete server-side telemetry data
    // using the anon_id that was just cleared from localStorage
    if (clearedAnonId) {
      try {
        await deleteAnalyticsData(clearedAnonId);
      } catch {
        // Telemetry deletion failures should not block consent changes
      }
    }

    setShowConsentModal(false);
    setShowConsentBanner(false);
  };

  const handleConsentSave = (preferences: ConsentPreferences) => {
    applyConsent(buildConsentPreferences(preferences.analytics, preferences.location));
  };

  const handleConsentOpenChange = (open: boolean) => {
    setShowConsentModal(open);
  };

  const setAnalyticsLevel = (level: AnalyticsLevel, location: boolean) => {
    applyConsent(buildConsentPreferences(level, location));
  };

  const keepMinimal = () => setAnalyticsLevel('minimal', false);
  const enableRicher = () => setAnalyticsLevel('full', false);
  const optOut = () => setAnalyticsLevel('none', false);
  const dismissBanner = () => keepMinimal();

  const deleteAnalytics = async () => {
    try {
      await deleteAnalyticsData();
      clearAnonId();
      showSuccess('Analytics data deleted');
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to delete analytics data';
      showError(message);
    }
  };

  onMount(() => {
    const stored = readConsentPreferences();
    if (stored) {
      setConsentPreferences(stored);
    } else {
      setShowConsentBanner(true);
    }
  });

  return {
    showConsentBanner,
    showConsentModal,
    consentPreferences,
    consentForModal,
    openConsentModal: () => setShowConsentModal(true),
    handleConsentOpenChange,
    handleConsentSave,
    acceptAll: () => setAnalyticsLevel('full', true),
    rejectAll: () => setAnalyticsLevel('none', false),
    keepMinimal,
    enableRicher,
    optOut,
    dismissBanner,
    deleteAnalytics,
  };
}
