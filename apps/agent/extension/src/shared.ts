export type Settings = {
  apiBaseUrl: string;
  webAppOrigin: string;
  ingestMode: 'agentic' | 'manual';
  debugDomSnapshot: boolean;
  debugMediaFetch: boolean;
};

export const DEFAULT_SETTINGS: Settings = {
  apiBaseUrl: 'http://localhost:8003',
  webAppOrigin: 'http://localhost:3000',
  ingestMode: 'agentic',
  debugDomSnapshot: false,
  debugMediaFetch: false,
};

function normalizeOrigin(value: string): string {
  return value.trim().replace(/\/$/, '');
}

function normalizeApiBase(value: string): string {
  return value.trim().replace(/\/$/, '');
}

export function loadSettings(): Promise<Settings> {
  return new Promise((resolve) => {
    chrome.storage.sync.get(DEFAULT_SETTINGS, (items) => {
      const apiBase =
        typeof items.apiBaseUrl === 'string' ? items.apiBaseUrl : DEFAULT_SETTINGS.apiBaseUrl;
      const webOrigin =
        typeof items.webAppOrigin === 'string' ? items.webAppOrigin : DEFAULT_SETTINGS.webAppOrigin;
      resolve({
        ...DEFAULT_SETTINGS,
        ...items,
        apiBaseUrl: normalizeApiBase(apiBase),
        webAppOrigin: normalizeOrigin(webOrigin),
      });
    });
  });
}

export function saveSettings(settings: Partial<Settings>): Promise<void> {
  const payload: Partial<Settings> = { ...settings };
  if (typeof payload.apiBaseUrl === 'string') {
    payload.apiBaseUrl = normalizeApiBase(payload.apiBaseUrl);
  }
  if (typeof payload.webAppOrigin === 'string') {
    payload.webAppOrigin = normalizeOrigin(payload.webAppOrigin);
  }
  return new Promise((resolve) => {
    chrome.storage.sync.set(payload, () => resolve());
  });
}
