const DEFAULT_SETTINGS = {
  apiBaseUrl: 'http://localhost:8003',
  webAppOrigin: 'http://localhost:3000',
  ingestMode: 'agentic',
  debugDomSnapshot: false,
};

function normalizeOrigin(value) {
  if (!value) return value;
  return value.trim().replace(/\/$/, '');
}

function normalizeApiBase(value) {
  if (!value) return value;
  return value.trim().replace(/\/$/, '');
}

function loadSettings() {
  return new Promise((resolve) => {
    chrome.storage.sync.get(DEFAULT_SETTINGS, (items) => {
      resolve({
        ...DEFAULT_SETTINGS,
        ...items,
        apiBaseUrl: normalizeApiBase(items.apiBaseUrl || DEFAULT_SETTINGS.apiBaseUrl),
        webAppOrigin: normalizeOrigin(items.webAppOrigin || DEFAULT_SETTINGS.webAppOrigin),
      });
    });
  });
}

function saveSettings(settings) {
  const payload = { ...settings };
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
