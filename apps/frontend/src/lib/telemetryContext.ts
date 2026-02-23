import { MOBILE_BREAKPOINT } from '@/hooks/useMobile';

const BROWSER_MATCHERS: Array<{ label: string; matcher: RegExp }> = [
  { label: 'edge', matcher: /Edg\// },
  { label: 'chrome', matcher: /Chrome\// },
  { label: 'safari', matcher: /Safari\// },
  { label: 'firefox', matcher: /Firefox\// },
];

const DEFAULT_ROUTE = '/';
const UTM_KEYS = [
  'utm_source',
  'utm_medium',
  'utm_campaign',
  'utm_term',
  'utm_content',
] as const;

type UtmParams = Record<typeof UTM_KEYS[number], string | null>;

const EMPTY_UTM_PARAMS: UtmParams = {
  utm_source: null,
  utm_medium: null,
  utm_campaign: null,
  utm_term: null,
  utm_content: null,
};

function getBrowserLabel(): string | null {
  if (typeof navigator === 'undefined') return null;
  const agent = navigator.userAgent || '';
  const match = BROWSER_MATCHERS.find(({ matcher }) => matcher.test(agent));
  return match ? match.label : null;
}

function getDeviceType(): string | null {
  if (typeof window === 'undefined') return null;
  return window.innerWidth < MOBILE_BREAKPOINT ? 'mobile' : 'desktop';
}

function getTimezone(): string | null {
  if (typeof Intl === 'undefined') return null;
  return Intl.DateTimeFormat().resolvedOptions().timeZone || null;
}

function getLanguage(): string | null {
  if (typeof navigator === 'undefined') return null;
  return navigator.language || null;
}

function getRoute(): string | null {
  if (typeof window === 'undefined') return null;
  const path = window.location.pathname || '';
  const hash = window.location.hash || '';
  return (path + hash) || DEFAULT_ROUTE;
}

function getReferrer(): string | null {
  if (typeof document === 'undefined') return null;
  return document.referrer || null;
}

function getUtmParams(): UtmParams {
  if (typeof window === 'undefined') return { ...EMPTY_UTM_PARAMS };
  const params = new URLSearchParams(window.location.search);
  const utm: UtmParams = { ...EMPTY_UTM_PARAMS };

  for (const key of UTM_KEYS) {
    utm[key] = params.get(key);
  }

  return utm;
}

export interface FullTelemetryContext {
  timezone: string | null;
  deviceType: string | null;
  browser: string | null;
  language: string | null;
  referrer: string | null;
  utmParams: UtmParams;
}

export function resolveTelemetryRoute(routeOverride?: string | null): string | null {
  return routeOverride ?? getRoute();
}

export function buildFullTelemetryContext(): FullTelemetryContext {
  return {
    timezone: getTimezone(),
    deviceType: getDeviceType(),
    browser: getBrowserLabel(),
    language: getLanguage(),
    referrer: getReferrer(),
    utmParams: getUtmParams(),
  };
}
