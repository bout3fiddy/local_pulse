import { shouldTrackFullAnalytics } from '@/lib/consent';
import type { ConsentPreferences } from '@/lib/consentTypes';

const GA_TAG_ID = 'G-QQPRS04PQD';
const GA_SCRIPT_ID = 'ga4-gtag-script';
const GA_DISABLE_FLAG = `ga-disable-${GA_TAG_ID}` as const;

export function syncGaConsent(preferences: ConsentPreferences | null): void {
  if (shouldTrackFullAnalytics(preferences)) {
    enableGaTracking();
  } else {
    disableGaTracking();
  }
}

export function enableGaTracking(): void {
  if (typeof window === 'undefined') return;
  const win = window as Window & {
    dataLayer?: unknown[];
    gtag?: (...args: unknown[]) => void;
    [GA_DISABLE_FLAG]?: boolean;
  };

  win[GA_DISABLE_FLAG] = false;

  if (!document.getElementById(GA_SCRIPT_ID)) {
    const script = document.createElement('script');
    script.id = GA_SCRIPT_ID;
    script.async = true;
    script.src = `https://www.googletagmanager.com/gtag/js?id=${GA_TAG_ID}`;
    document.head.appendChild(script);
  }

  win.dataLayer = win.dataLayer ?? [];
  win.gtag = win.gtag ?? function gtag(...args: unknown[]) {
    win.dataLayer?.push(args);
  };

  win.gtag('js', new Date());
  win.gtag('config', GA_TAG_ID);
}

export function disableGaTracking(): void {
  if (typeof window === 'undefined') return;
  const win = window as Window & { [GA_DISABLE_FLAG]?: boolean };
  win[GA_DISABLE_FLAG] = true;
  const script = document.getElementById(GA_SCRIPT_ID);
  if (script?.parentNode) {
    script.parentNode.removeChild(script);
  }
}
