importScripts('shared.js');

const AUTH_STORAGE_KEY = 'lpAuth';
const RUNS_STORAGE_KEY = 'lpRuns';
const MAX_RUNS = 20;
const FINAL_RUN_STATUSES = ['compiled', 'failed'];
const PROGRESS_BY_STATUS = {
  queued: 5,
  processing: 20,
  compiling: 70,
  compiled: 100,
  failed: 100,
};

let pendingAuth = null;

function nowSeconds() {
  return Math.floor(Date.now() / 1000);
}

function withChrome(callback) {
  return new Promise((resolve) => callback(resolve));
}

async function getAuthState() {
  const data = await withChrome((resolve) => {
    chrome.storage.local.get({ [AUTH_STORAGE_KEY]: null }, resolve);
  });
  return data[AUTH_STORAGE_KEY];
}

async function setAuthState(authState) {
  await withChrome((resolve) => {
    chrome.storage.local.set({ [AUTH_STORAGE_KEY]: authState }, resolve);
  });
}

async function clearAuthState() {
  await withChrome((resolve) => {
    chrome.storage.local.remove(AUTH_STORAGE_KEY, resolve);
  });
}

async function getRuns() {
  const data = await withChrome((resolve) => {
    chrome.storage.local.get({ [RUNS_STORAGE_KEY]: [] }, resolve);
  });
  return data[RUNS_STORAGE_KEY];
}

async function setRuns(runs) {
  await withChrome((resolve) => {
    chrome.storage.local.set({ [RUNS_STORAGE_KEY]: runs }, resolve);
  });
}

async function updateRun(nextRun) {
  const runs = await getRuns();
  const updated = runs.filter((run) => run.runId !== nextRun.runId);
  updated.unshift(nextRun);
  await setRuns(updated.slice(0, MAX_RUNS));
}

async function updateRunFields(runId, updates) {
  const runs = await getRuns();
  const updated = runs.map((run) => {
    if (run.runId !== runId) return run;
    return { ...run, ...updates };
  });
  await setRuns(updated.slice(0, MAX_RUNS));
}

async function getAccessToken() {
  const auth = await getAuthState();
  if (!auth || !auth.accessToken) {
    return null;
  }
  if (auth.expiresAt && auth.expiresAt - 60 < nowSeconds()) {
    return null;
  }
  return auth.accessToken;
}

async function beginAuthFlow() {
  const settings = await loadSettings();
  const origin = settings.webAppOrigin;
  if (!origin) {
    return { ok: false, error: 'Missing web app origin' };
  }
  const permissionGranted = await new Promise((resolve) => {
    chrome.permissions.request({ origins: [`${origin}/*`] }, resolve);
  });
  if (!permissionGranted) {
    return { ok: false, error: 'Permission denied' };
  }

  const tab = await withChrome((resolve) => {
    chrome.tabs.create({ url: `${origin}/?extension_auth=1`, active: true }, resolve);
  });

  pendingAuth = {
    tabId: tab.id,
    origin,
    startedAt: Date.now(),
  };
  return { ok: true };
}

async function extractSessionFromTab(tabId) {
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId },
      func: () => {
        const keys = Object.keys(localStorage || {});
        for (const key of keys) {
          if (!key.startsWith('sb-') || !key.endsWith('-auth-token')) {
            continue;
          }
          try {
            const raw = localStorage.getItem(key);
            if (!raw) continue;
            const value = JSON.parse(raw);
            if (value && value.access_token) {
              return value;
            }
            if (value && value.currentSession && value.currentSession.access_token) {
              return value.currentSession;
            }
          } catch {
            // Ignore malformed auth entries.
          }
        }
        return null;
      },
    });
    if (!results || results.length === 0) return null;
    return results[0].result ?? null;
  } catch {
    return null;
  }
}

async function handleAuthTabUpdate(tabId, tab) {
  if (!pendingAuth || tabId !== pendingAuth.tabId) return;
  if (!tab.url || !tab.url.startsWith(pendingAuth.origin)) return;

  const session = await extractSessionFromTab(tabId);
  if (!session || !session.access_token) return;

  await setAuthState({
    accessToken: session.access_token,
    refreshToken: session.refresh_token || null,
    expiresAt: session.expires_at || null,
    tokenType: session.token_type || 'bearer',
    userEmail: session.user?.email || null,
    capturedAt: new Date().toISOString(),
  });

  pendingAuth = null;
}

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.status !== 'complete') return;
  void handleAuthTabUpdate(tabId, tab);
});

function buildDraftMetadata(metadata) {
  if (!metadata) return null;
  const allowed = [
    'post_url',
    'account_handle',
    'account_url',
    'post_id',
    'timestamp_iso',
    'location_name',
    'location_url',
  ];
  const result = {};
  allowed.forEach((key) => {
    if (metadata[key]) result[key] = metadata[key];
  });
  if (Array.isArray(metadata.hashtags)) {
    result.hashtags_count = metadata.hashtags.filter(Boolean).length;
  }
  if (Array.isArray(metadata.mentions)) {
    result.mentions_count = metadata.mentions.filter(Boolean).length;
  }
  return Object.keys(result).length ? result : null;
}

async function createDraftWithMedia({ file, metadata, token, webAppOrigin }) {
  if (!file) {
    throw new Error('Missing draft media');
  }
  const draftResponse = await fetch(`${webAppOrigin}/api/drafts`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      status: 'uploading',
      metadata: buildDraftMetadata(metadata),
    }),
  });

  if (!draftResponse.ok) {
    throw new Error(`Draft creation failed (${draftResponse.status})`);
  }
  const draftPayload = await draftResponse.json();
  const draftId = draftPayload.id;
  if (!draftId) {
    throw new Error('Draft creation missing id');
  }

  const formData = new FormData();
  formData.append('file', file);
  formData.append('media_type', 'image');
  formData.append('sort_order', '0');
  formData.append('is_primary', 'true');

  const uploadResponse = await fetch(`${webAppOrigin}/api/drafts/${draftId}/media`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
    },
    body: formData,
  });

  if (!uploadResponse.ok) {
    throw new Error(`Draft media upload failed (${uploadResponse.status})`);
  }
  return draftId;
}

async function ingestPoster(payload) {
  const settings = await loadSettings();
  const token = await getAccessToken();
  if (!token) {
    return { ok: false, error: 'Not authenticated' };
  }

  const { buffer, contentType, filename, metadata } = payload;
  const fileBlob = buffer
    ? new Blob([buffer], { type: contentType || 'image/jpeg' })
    : null;
  const file = fileBlob
    ? new File([fileBlob], filename || 'poster.jpg', { type: fileBlob.type })
    : null;

  if (settings.ingestMode === 'manual') {
    try {
      const draftId = await createDraftWithMedia({
        file,
        metadata,
        token,
        webAppOrigin: settings.webAppOrigin,
      });
      const targetUrl = `${settings.webAppOrigin}/?upload=1&draftId=${encodeURIComponent(
        draftId
      )}`;
      await withChrome((resolve) => {
        chrome.tabs.create({ url: targetUrl, active: true }, resolve);
      });
      return { ok: true, manualOpened: true, draftId };
    } catch (error) {
      if (String(error).includes('401')) {
        await clearAuthState();
      }
      const targetUrl = `${settings.webAppOrigin}/?upload=1`;
      await withChrome((resolve) => {
        chrome.tabs.create({ url: targetUrl, active: true }, resolve);
      });
      return { ok: true, manualOpened: true, draftId: null };
    }
  }

  if (!buffer) {
    return { ok: false, error: 'Missing image data' };
  }

  if (!file) {
    return { ok: false, error: 'Missing image data' };
  }
  const formData = new FormData();
  formData.append('file', file);
  formData.append('mode', 'agentic');
  if (metadata) {
    formData.append('metadata', JSON.stringify(metadata));
  }

  const response = await fetch(`${settings.apiBaseUrl}/api/agentic/ingest`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
    },
    body: formData,
  });

  if (!response.ok) {
    if (response.status === 401) {
      await clearAuthState();
    }
    const detail = await response.text();
    return { ok: false, error: `Ingest failed (${response.status})`, detail };
  }

  const data = await response.json();
  const runEntry = {
    runId: data.run_id,
    status: data.status,
    mode: data.mode,
    draftId: data.draft_id ?? null,
    idempotencyHit: data.idempotency_hit ?? false,
    postUrl: metadata?.post_url ?? null,
    createdAt: new Date().toISOString(),
    draftStatus: null,
    draftMetadata: null,
    progress: PROGRESS_BY_STATUS[data.status] ?? null,
  };
  await updateRun(runEntry);
  return { ok: true, run: runEntry };
}

async function refreshRuns() {
  const settings = await loadSettings();
  const token = await getAccessToken();
  if (!token) {
    return { ok: false, error: 'Not authenticated' };
  }

  const runs = await getRuns();
  const pending = runs.filter((run) => !FINAL_RUN_STATUSES.includes(run.status));
  const updated = [...runs];

  for (const run of pending) {
    try {
      const response = await fetch(`${settings.apiBaseUrl}/api/agentic/runs/${run.runId}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) {
        continue;
      }
      const data = await response.json();
      const nextRun = {
        ...run,
        status: data.status,
        progress: data.progress ?? run.progress ?? null,
        draftId: data.draft_id ?? run.draftId,
        draftStatus: data.draft_status ?? null,
        draftMetadata: data.draft_metadata ?? null,
        errorMessage: data.error_message ?? null,
        updatedAt: new Date().toISOString(),
      };
      const index = updated.findIndex((entry) => entry.runId === run.runId);
      if (index >= 0) {
        updated[index] = nextRun;
      }
    } catch {
      // Ignore refresh errors.
    }
  }

  await setRuns(updated.slice(0, MAX_RUNS));
  return { ok: true };
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || typeof message.type !== 'string') {
    sendResponse({ ok: false, error: 'Unknown message' });
    return false;
  }

  if (message.type === 'auth:connect') {
    void beginAuthFlow().then(sendResponse);
    return true;
  }

  if (message.type === 'auth:clear') {
    void clearAuthState().then(() => sendResponse({ ok: true }));
    return true;
  }

  if (message.type === 'auth:get') {
    void getAuthState().then((auth) => sendResponse({ ok: true, auth }));
    return true;
  }

  if (message.type === 'runs:list') {
    void getRuns().then((runs) => sendResponse({ ok: true, runs }));
    return true;
  }

  if (message.type === 'runs:refresh') {
    void refreshRuns().then(sendResponse);
    return true;
  }

  if (message.type === 'runs:update') {
    const payload = message.payload || {};
    if (payload.runId && payload.updates) {
      void updateRunFields(payload.runId, payload.updates).then(() => sendResponse({ ok: true }));
      return true;
    }
    sendResponse({ ok: false, error: 'Missing run update payload' });
    return false;
  }

  if (message.type === 'ingest') {
    void ingestPoster(message.payload || {}).then(sendResponse);
    return true;
  }

  sendResponse({ ok: false, error: 'Unhandled message' });
  return false;
});
