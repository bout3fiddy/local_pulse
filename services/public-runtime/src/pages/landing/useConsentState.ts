import { createMemo, createSignal, onMount } from 'solid-js';
import {
  buildConsentPreferences,
  clearAnonId,
  loadConsentPreferences,
  writeConsentPreferences,
  type AnalyticsLevel,
  type ConsentPreferences,
} from '@/lib/consent';
import { syncGaConsent } from '@/lib/ga4';
import { deleteAnalyticsData } from '@/lib/telemetry';
import { showError, showSuccess } from '@/lib/toast/runtime';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';
import { isAuthBypassed } from '@/stores/auth';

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
  enableRicher: () => void;
  optOut: () => void;
  deleteAnalytics: () => Promise<void>;
}

export function useConsentState(): ConsentState {
  const [showConsentBanner, setShowConsentBanner] = createSignal(false);
  const [showConsentModal, setShowConsentModal] = createSignal(false);
  const [consentPreferences, setConsentPreferences] = createSignal<ConsentPreferences | null>(null);

  const consentForModal = createMemo(
    () => consentPreferences() ?? buildConsentPreferences('none')
  );

  const applyConsent = async (preferences: ConsentPreferences) => {
    try {
      const clearedAnonId = await writeConsentPreferences(preferences);
      setConsentPreferences(preferences);
      syncGaConsent(preferences);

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
    } catch (err) {
      // Consent writes can fail due to network errors; keep UI open so users can retry.
      showErrorWithFallback(err, 'Failed to save consent preferences', showError);
    }
  };

  const handleConsentSave = (preferences: ConsentPreferences) => {
    void applyConsent(buildConsentPreferences(preferences.analytics));
  };
  const handleConsentOpenChange = (open: boolean) => {
    setShowConsentModal(open);
  };

  const setAnalyticsLevel = (level: AnalyticsLevel) => {
    void applyConsent(buildConsentPreferences(level));
  };

  const enableRicher = () => setAnalyticsLevel('full');
  const optOut = () => setAnalyticsLevel('none');

  const deleteAnalytics = async () => {
    try {
      await deleteAnalyticsData();
      clearAnonId();
      showSuccess('Analytics data deleted');
    } catch (err) {
      showErrorWithFallback(err, 'Failed to delete analytics data', showError);
    }
  };

  onMount(() => {
    // Skip consent UI entirely in local dev mode (auth bypass)
    if (isAuthBypassed()) return;

    const hydrateConsent = async () => {
      try {
        const stored = await loadConsentPreferences();
        if (stored) {
          setConsentPreferences(stored);
          syncGaConsent(stored);
        } else {
          syncGaConsent(null);
          setShowConsentBanner(true);
        }
      } catch (err) {
        // Consent fetch failures should not block access; default to showing banner.
        showErrorWithFallback(err, 'Failed to load consent preferences', showError);
        syncGaConsent(null);
        setShowConsentBanner(true);
      }
    };

    void hydrateConsent();
  });

  return {
    showConsentBanner,
    showConsentModal,
    consentPreferences,
    consentForModal,
    openConsentModal: () => { if (!isAuthBypassed()) setShowConsentModal(true); },
    handleConsentOpenChange,
    handleConsentSave,
    acceptAll: () => setAnalyticsLevel('full'),
    rejectAll: () => setAnalyticsLevel('none'),
    enableRicher,
    optOut,
    deleteAnalytics,
  };
}
