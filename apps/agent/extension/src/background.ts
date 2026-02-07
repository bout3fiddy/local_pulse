import { looksLikeVideoBytes } from './media-utils';
import { loadSettings } from './shared';

type AuthState = {
  accessToken?: string | null;
  refreshToken?: string | null;
  expiresAt?: number | null;
  tokenType?: string | null;
  userEmail?: string | null;
  capturedAt?: string | null;
};

type PendingAuth = {
  tabId: number;
  origin: string;
  startedAt: number;
  polling?: boolean;
  injected?: boolean;
};

type RunEntry = {
  runId: string;
  status: string;
  mode: 'agentic' | 'manual';
  draftId: string | null;
  idempotencyHit?: boolean;
  postUrl?: string | null;
  createdAt?: string | null;
  draftStatus?: string | null;
  draftMetadata?: Record<string, unknown> | null;
  progress?: number | null;
  errorMessage?: string | null;
};

type IngestPayload = {
  buffer?: ArrayBuffer;
  contentType?: string;
  filename?: string;
  metadata?: Record<string, unknown>;
  mediaUrl?: string;
  posterUrl?: string;
  mediaType?: 'image' | 'video';
  fallbackMediaUrl?: string;
};

const AUTH_STORAGE_KEY = 'lpAuth';
const AUTH_WARNING_KEY = 'lpAuthWarning';
const RUNS_STORAGE_KEY = 'lpRuns';
const MEDIA_DIAGNOSTICS_KEY = 'lpMediaDiagnostics';
const MAX_RUNS = 20;
const MAX_MEDIA_DIAGNOSTICS = 10;
const MAX_IMAGE_BYTES = 20 * 1024 * 1024;
const MAX_VIDEO_BYTES = 50 * 1024 * 1024;
const ALLOWED_MEDIA_PROTOCOLS = new Set(['http:', 'https:']);
const CREDENTIALS_HOST_SUFFIXES = ['.instagram.com', '.cdninstagram.com', '.fbcdn.net'];
const BLOCKED_HOST_SUFFIXES = ['.local', '.internal'];
const FINAL_RUN_STATUSES = ['compiled', 'failed', 'duplicate', 'rejected', 'missing'];
const AUTH_POLL_ATTEMPTS = 20;
const AUTH_POLL_INTERVAL_MS = 1000;
const PROGRESS_BY_STATUS: Record<string, number> = {
  queued: 5,
  processing: 20,
  compiling: 70,
  compiled: 100,
  duplicate: 100,
  rejected: 100,
  failed: 100,
  missing: 100,
};

let pendingAuth: PendingAuth | null = null;

function nowSeconds(): number {
  return Math.floor(Date.now() / 1000);
}

function inferMediaType(file: File | null): 'image' | 'video' {
  if (!file) return 'image';
  if (file.type && file.type.startsWith('video/')) return 'video';
  if (file.name && file.name.toLowerCase().endsWith('.mp4')) return 'video';
  return 'image';
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function withChrome<T>(callback: (resolve: (value: T) => void) => void): Promise<T> {
  return new Promise((resolve) => callback(resolve));
}

function isIpv4(hostname: string): boolean {
  const parts = hostname.split('.');
  if (parts.length !== 4) return false;
  return parts.every((part) => {
    if (!/^\d+$/.test(part)) return false;
    const value = Number(part);
    return value >= 0 && value <= 255;
  });
}

function isPrivateIpv4(hostname: string): boolean {
  if (!isIpv4(hostname)) return false;
  const [first, second] = hostname.split('.').map((part) => Number(part));
  if (first === 10) return true;
  if (first === 127) return true;
  if (first === 0) return true;
  if (first === 169 && second === 254) return true;
  if (first === 192 && second === 168) return true;
  if (first === 172 && second >= 16 && second <= 31) return true;
  return false;
}

function isPrivateIpv6(hostname: string): boolean {
  const lower = hostname.toLowerCase();
  return (
    lower === '::1' ||
    lower.startsWith('fe80:') ||
    lower.startsWith('fc') ||
    lower.startsWith('fd')
  );
}

function isPrivateHostname(hostname: string): boolean {
  const lower = hostname.toLowerCase();
  if (lower === 'localhost') return true;
  if (BLOCKED_HOST_SUFFIXES.some((suffix) => lower.endsWith(suffix))) return true;
  if (isPrivateIpv4(lower)) return true;
  if (lower.includes(':') && isPrivateIpv6(lower)) return true;
  return false;
}

function shouldIncludeCredentials(hostname: string): boolean {
  const lower = hostname.toLowerCase();
  if (lower === 'instagram.com') return true;
  return CREDENTIALS_HOST_SUFFIXES.some((suffix) => lower.endsWith(suffix));
}

function parseMediaUrl(mediaUrl: string): URL | null {
  try {
    const parsed = new URL(mediaUrl);
    if (!ALLOWED_MEDIA_PROTOCOLS.has(parsed.protocol)) return null;
    if (isPrivateHostname(parsed.hostname)) return null;
    return parsed;
  } catch {
    return null;
  }
}

async function readResponseBuffer(response: Response, maxBytes: number): Promise<ArrayBuffer> {
  const reader = response.body?.getReader();
  if (!reader) {
    const blob = await response.blob();
    if (blob.size > maxBytes) {
      throw new Error('Media too large');
    }
    return blob.arrayBuffer();
  }
  const chunks: Uint8Array[] = [];
  let total = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    if (!value) continue;
    total += value.byteLength;
    if (total > maxBytes) {
      await reader.cancel();
      throw new Error('Media too large');
    }
    chunks.push(value);
  }
  const buffer = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    buffer.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return buffer.buffer;
}

async function fetchMediaBuffer(
  mediaUrl: string,
  maxBytes: number
): Promise<{ buffer: ArrayBuffer; contentType?: string } | null> {
  const parsed = parseMediaUrl(mediaUrl);
  if (!parsed) {
    throw new Error('Unsupported media URL');
  }
  const credentials = shouldIncludeCredentials(parsed.hostname) ? 'include' : 'omit';
  const response = await fetch(parsed.toString(), {
    credentials,
    cache: 'no-store',
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  const contentLength = response.headers.get('content-length');
  if (contentLength) {
    const length = Number(contentLength);
    if (!Number.isNaN(length) && length > maxBytes) {
      throw new Error('Media too large');
    }
  }
  const buffer = await readResponseBuffer(response, maxBytes);
  const contentType = response.headers.get('content-type')?.split(';')[0]?.trim() || undefined;
  return { buffer, contentType };
}

type MediaDiagnosticResult = {
  label: string;
  url: string;
  status?: number;
  contentType?: string | null;
  bytesLength?: number;
  videoSignature?: boolean;
  error?: string;
};

async function probeMediaUrl(
  candidate: { label: string; url: string },
  maxBytes = 256
): Promise<MediaDiagnosticResult> {
  const parsed = parseMediaUrl(candidate.url);
  if (!parsed) {
    return { label: candidate.label, url: candidate.url, error: 'Unsupported media URL' };
  }
  const credentials = shouldIncludeCredentials(parsed.hostname) ? 'include' : 'omit';
  try {
    const response = await fetch(parsed.toString(), {
      credentials,
      cache: 'no-store',
      headers: {
        Range: `bytes=0-${maxBytes - 1}`,
      },
    });
    const status = response.status;
    const contentType = response.headers.get('content-type')?.split(';')[0]?.trim() || null;
    if (!response.ok) {
      return {
        label: candidate.label,
        url: candidate.url,
        status,
        contentType,
        error: `HTTP ${status}`,
      };
    }
    const buffer = await readResponseBuffer(response, maxBytes);
    const bytesLength = buffer.byteLength;
    const videoSignature = looksLikeVideoBytes(buffer);
    return {
      label: candidate.label,
      url: candidate.url,
      status,
      contentType,
      bytesLength,
      videoSignature,
    };
  } catch (error) {
    return {
      label: candidate.label,
      url: candidate.url,
      error: error instanceof Error ? error.message : String(error),
    };
  }
}

async function storeMediaDiagnostics(entry: Record<string, unknown>): Promise<void> {
  await withChrome((resolve) => {
    chrome.storage.local.get({ [MEDIA_DIAGNOSTICS_KEY]: [] }, (items) => {
      const existing = Array.isArray(items[MEDIA_DIAGNOSTICS_KEY])
        ? (items[MEDIA_DIAGNOSTICS_KEY] as unknown[])
        : [];
      const next = [entry, ...existing].slice(0, MAX_MEDIA_DIAGNOSTICS);
      chrome.storage.local.set({ [MEDIA_DIAGNOSTICS_KEY]: next }, resolve);
    });
  });
}

async function diagnoseMediaFetch(payload: Record<string, unknown>): Promise<Record<string, unknown>> {
  const candidates = Array.isArray(payload.candidates)
    ? (payload.candidates as { label: string; url: string }[])
    : [];
  if (!candidates.length) {
    return { ok: false, error: 'No candidates provided' };
  }
  const results = await Promise.all(candidates.map((candidate) => probeMediaUrl(candidate)));
  const entry = {
    timestamp: new Date().toISOString(),
    postUrl: payload.postUrl || null,
    postId: payload.postId || null,
    mediaType: payload.mediaType || null,
    selected: payload.selected || null,
    results,
  };
  await storeMediaDiagnostics(entry);
  return { ok: true, results };
}

async function getAuthState(): Promise<AuthState | null> {
  const data = await withChrome<Record<string, AuthState | null>>((resolve) => {
    chrome.storage.local.get({ [AUTH_STORAGE_KEY]: null }, resolve);
  });
  return data[AUTH_STORAGE_KEY] || null;
}

async function setAuthState(authState: AuthState): Promise<void> {
  await withChrome((resolve) => {
    chrome.storage.local.set({ [AUTH_STORAGE_KEY]: authState }, resolve);
  });
}

async function clearAuthState(): Promise<void> {
  await withChrome((resolve) => {
    chrome.storage.local.remove(AUTH_STORAGE_KEY, resolve);
  });
}

async function setAuthWarning(message: string): Promise<void> {
  await withChrome((resolve) => {
    chrome.storage.local.set({ [AUTH_WARNING_KEY]: message }, resolve);
  });
}

async function getAuthWarning(): Promise<string | null> {
  const data = await withChrome<Record<string, string | null>>((resolve) => {
    chrome.storage.local.get({ [AUTH_WARNING_KEY]: null }, resolve);
  });
  return data[AUTH_WARNING_KEY] || null;
}

async function clearAuthWarning(): Promise<void> {
  await withChrome((resolve) => {
    chrome.storage.local.remove(AUTH_WARNING_KEY, resolve);
  });
}

async function getRuns(): Promise<RunEntry[]> {
  const data = await withChrome<Record<string, RunEntry[]>>((resolve) => {
    chrome.storage.local.get({ [RUNS_STORAGE_KEY]: [] }, resolve);
  });
  return data[RUNS_STORAGE_KEY] || [];
}

async function setRuns(runs: RunEntry[]): Promise<void> {
  await withChrome((resolve) => {
    chrome.storage.local.set({ [RUNS_STORAGE_KEY]: runs }, resolve);
  });
}

async function updateRun(nextRun: RunEntry): Promise<void> {
  const runs = await getRuns();
  const updated = runs.filter((run) => run.runId !== nextRun.runId);
  updated.unshift(nextRun);
  await setRuns(updated.slice(0, MAX_RUNS));
}

async function updateRunFields(runId: string, updates: Partial<RunEntry>): Promise<void> {
  const runs = await getRuns();
  const updated = runs.map((run) => {
    if (run.runId !== runId) return run;
    return { ...run, ...updates };
  });
  await setRuns(updated.slice(0, MAX_RUNS));
}

async function removeRun(runId: string): Promise<void> {
  const runs = await getRuns();
  const updated = runs.filter((run) => run.runId !== runId);
  await setRuns(updated.slice(0, MAX_RUNS));
}

async function getAccessToken(): Promise<string | null> {
  const auth = await getAuthState();
  if (!auth || !auth.accessToken) {
    return null;
  }
  // Supabase access tokens are JWTs (3 dot-separated segments). If we ever capture a bypass token
  // or other placeholder string, clear it so requests fail fast with a clear re-auth prompt.
  if (String(auth.accessToken).split('.').length !== 3) {
    await clearAuthState();
    await setAuthWarning('Stored auth token is invalid. Use "Connect" to sign in again.');
    return null;
  }
  if (auth.expiresAt && auth.expiresAt - 60 < nowSeconds()) {
    return null;
  }
  return auth.accessToken;
}

async function injectAuthBridge(tabId: number): Promise<void> {
  if (!pendingAuth || pendingAuth.tabId !== tabId) return;
  if (pendingAuth.injected) return;
  try {
    await chrome.scripting.executeScript({
      target: { tabId },
      files: ['dist/auth-bridge.js'],
    });
    pendingAuth.injected = true;
    await clearAuthWarning();
  } catch {
    await setAuthWarning('Auth bridge injection failed. Please reload and try again.');
  }
}

async function beginAuthFlow(): Promise<{ ok: boolean; error?: string }> {
  const settings = await loadSettings();
  const origin = settings.webAppOrigin;
  if (!origin) {
    return { ok: false, error: 'Missing web app origin' };
  }

  await clearAuthWarning();

  const tab = await withChrome<chrome.tabs.Tab>((resolve) => {
    chrome.tabs.create({ url: `${origin}/?extension_auth=1`, active: true }, resolve);
  });

  if (!tab.id) {
    return { ok: false, error: 'Unable to open auth tab' };
  }

  pendingAuth = {
    tabId: tab.id,
    origin,
    startedAt: Date.now(),
    injected: false,
  };
  await injectAuthBridge(tab.id);
  return { ok: true };
}

async function extractSessionFromTab(tabId: number): Promise<Record<string, unknown> | null> {
  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId },
      func: async () => {
        const readSessionFromValue = (value: unknown) => {
          if (!value || typeof value !== 'object') return null;
          const record = value as Record<string, unknown>;
          if (record.access_token) return record;
          const current = record.currentSession as Record<string, unknown> | undefined;
          if (current && current.access_token) return current;
          const session = record.session as Record<string, unknown> | undefined;
          if (session && session.access_token) return session;
          return null;
        };

        const readSessionFromStorage = (key: string) => {
          try {
            const raw = localStorage.getItem(key);
            if (!raw) return null;
            return readSessionFromValue(JSON.parse(raw));
          } catch {
            return null;
          }
        };

        const globalWindow = window as unknown as Record<string, unknown>;
        const candidates = [globalWindow.supabase, globalWindow.__supabase].filter(Boolean);
        for (const candidate of candidates) {
          const client = candidate as { auth?: { getSession?: () => Promise<unknown>; storageKey?: string } };
          if (client?.auth?.getSession) {
            try {
              const result = (await client.auth.getSession()) as Record<string, unknown> | null;
              const data = result?.data as Record<string, unknown> | undefined;
              const session = readSessionFromValue(data?.session);
              if (session) return session;
            } catch {
              // Ignore auth client failures.
            }
          }
        }

        const storageKey = candidates
          .map((candidate) =>
            (candidate as { auth?: { storageKey?: string } } | null)?.auth?.storageKey || null
          )
          .find((key) => typeof key === 'string');
        if (storageKey) {
          const session = readSessionFromStorage(storageKey as string);
          if (session) return session;
        }

        const keys = Object.keys(localStorage || {});
        for (const key of keys) {
          if (!key.includes('auth-token')) {
            continue;
          }
          const session = readSessionFromStorage(key);
          if (session) {
            return session;
          }
        }
        return null;
      },
    });
    if (!results || results.length === 0) return null;
    return (results[0].result as Record<string, unknown>) ?? null;
  } catch {
    return null;
  }
}

async function handleAuthTabUpdate(tabId: number, tab: chrome.tabs.Tab): Promise<void> {
  if (!pendingAuth || tabId !== pendingAuth.tabId) return;
  if (!tab.url || !tab.url.startsWith(pendingAuth.origin)) return;
  await injectAuthBridge(tabId);
  if (pendingAuth.polling) return;
  pendingAuth.polling = true;
  void pollForSession(tabId);
}

async function pollForSession(tabId: number): Promise<void> {
  for (let attempt = 0; attempt < AUTH_POLL_ATTEMPTS; attempt += 1) {
    if (!pendingAuth || tabId !== pendingAuth.tabId) {
      return;
    }
    const session = await extractSessionFromTab(tabId);
    if (session && session.access_token) {
      const accessToken = String(session.access_token);
      await setAuthState({
        accessToken,
        refreshToken: session.refresh_token ? String(session.refresh_token) : null,
        expiresAt: session.expires_at ? Number(session.expires_at) : null,
        tokenType: session.token_type ? String(session.token_type) : 'bearer',
        userEmail: session.user && typeof session.user === 'object'
          ? String((session.user as { email?: string }).email ?? '')
          : null,
        capturedAt: new Date().toISOString(),
      });
      pendingAuth = null;
      return;
    }
    await delay(AUTH_POLL_INTERVAL_MS);
  }
}

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.status !== 'complete') return;
  void handleAuthTabUpdate(tabId, tab);
});

function buildDraftMetadata(metadata: Record<string, unknown> | null | undefined): Record<string, unknown> | null {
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
  const result: Record<string, unknown> = {};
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

async function createDraftWithMedia({
  file,
  metadata,
  token,
  webAppOrigin,
}: {
  file: File;
  metadata: Record<string, unknown> | null | undefined;
  token: string;
  webAppOrigin: string;
}): Promise<string> {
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
  const draftPayload = (await draftResponse.json()) as { id?: string };
  const draftId = draftPayload.id;
  if (!draftId) {
    throw new Error('Draft creation missing id');
  }

  const formData = new FormData();
  formData.append('file', file);
  formData.append('media_type', inferMediaType(file));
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

async function ingestPoster(payload: IngestPayload): Promise<Record<string, unknown>> {
  const settings = await loadSettings();
  const token = await getAccessToken();

  let { buffer, contentType, filename } = payload;
  const { metadata, mediaUrl, posterUrl, fallbackMediaUrl } = payload;
  let fetchError: string | null = null;
  let mediaType: 'image' | 'video' =
    payload.mediaType ||
    (contentType && contentType.startsWith('video/') ? 'video' : 'image');
  const validateVideoBuffer = (
    candidate: { buffer: ArrayBuffer; contentType?: string } | null,
    sourceLabel: string
  ): boolean => {
    if (!candidate) return false;
    if (!looksLikeVideoBytes(candidate.buffer)) {
      fetchError = fetchError || `Video fetch returned non-video bytes (${sourceLabel})`;
      return false;
    }
    buffer = candidate.buffer;
    if (!candidate.contentType || !candidate.contentType.toLowerCase().startsWith('video/')) {
      contentType = 'video/mp4';
    } else {
      contentType = candidate.contentType;
    }
    return true;
  };

  if (!buffer && mediaUrl) {
    try {
      const fetched = await fetchMediaBuffer(
        mediaUrl,
        mediaType === 'video' ? MAX_VIDEO_BYTES : MAX_IMAGE_BYTES
      );
      if (fetched) {
        if (mediaType === 'video') {
          validateVideoBuffer(fetched, 'primary');
        } else {
          buffer = fetched.buffer;
          contentType = fetched.contentType || contentType || 'image/jpeg';
        }
      }
    } catch (error) {
      fetchError = error instanceof Error ? error.message : String(error);
      // Ignore fetch failures and fall through to missing image error.
    }
  }
  if (!buffer && fallbackMediaUrl) {
    try {
      const fetched = await fetchMediaBuffer(
        fallbackMediaUrl,
        mediaType === 'video' ? MAX_VIDEO_BYTES : MAX_IMAGE_BYTES
      );
      if (fetched) {
        if (mediaType === 'video') {
          validateVideoBuffer(fetched, 'fallback');
        } else {
          buffer = fetched.buffer;
          contentType = fetched.contentType || contentType || 'image/jpeg';
        }
      }
    } catch (error) {
      if (!fetchError) {
        fetchError = error instanceof Error ? error.message : String(error);
      }
      // Ignore fallback failures.
    }
  }

  if (!buffer && mediaType === 'video' && posterUrl) {
    try {
      const fetched = await fetchMediaBuffer(posterUrl, MAX_IMAGE_BYTES);
      if (fetched) {
        buffer = fetched.buffer;
        contentType = fetched.contentType || 'image/jpeg';
        mediaType = 'image';
        if (!filename || filename.endsWith('.mp4')) {
          filename = filename?.replace(/\.mp4$/i, '.jpg') || 'poster.jpg';
        }
      }
    } catch (error) {
      if (!fetchError) {
        fetchError = error instanceof Error ? error.message : String(error);
      }
      // Ignore fallback failures.
    }
  }

  const fileBlob = buffer
    ? new Blob([buffer], {
        type: contentType || (mediaType === 'video' ? 'video/mp4' : 'image/jpeg'),
      })
    : null;
  const file = fileBlob
    ? new File([fileBlob], filename || (mediaType === 'video' ? 'poster.mp4' : 'poster.jpg'), {
        type: fileBlob.type,
      })
    : null;

  if (settings.ingestMode === 'manual') {
    if (!token) {
      const targetUrl = `${settings.webAppOrigin}/?upload=1`;
      await withChrome((resolve) => {
        chrome.tabs.create({ url: targetUrl, active: true }, resolve);
      });
      return { ok: true, manualOpened: true, draftId: null };
    }
    try {
      const draftId = await createDraftWithMedia({
        file: file as File,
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

  if (!buffer || !file) {
    return {
      ok: false,
      error: fetchError ? `Media fetch failed (${fetchError})` : 'Missing media data',
    };
  }
  const formData = new FormData();
  formData.append('file', file);
  formData.append('mode', 'agentic');
  if (metadata) {
    formData.append('metadata', JSON.stringify(metadata));
  }

  let response: Response;
  try {
    const headers: HeadersInit = {};
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    }
    response = await fetch(`${settings.apiBaseUrl}/api/agentic/ingest`, {
      method: 'POST',
      headers,
      body: formData,
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    return { ok: false, error: `Ingest request failed: ${message}` };
  }

  if (!response.ok) {
    if (response.status === 401) {
      if (token) {
        await clearAuthState();
      }
    }
    const detail = await response.text();
    return {
      ok: false,
      error: response.status === 401 ? 'Not authenticated' : `Ingest failed (${response.status})`,
      detail,
    };
  }

  const data = (await response.json()) as {
    run_id: string;
    status: string;
    mode: 'agentic' | 'manual';
    draft_id?: string | null;
    idempotency_hit?: boolean;
  };
  const runEntry: RunEntry = {
    runId: data.run_id,
    status: data.status,
    mode: data.mode,
    draftId: data.draft_id ?? null,
    idempotencyHit: data.idempotency_hit ?? false,
    postUrl: metadata?.post_url as string | null,
    createdAt: new Date().toISOString(),
    draftStatus: null,
    draftMetadata: null,
    progress: PROGRESS_BY_STATUS[data.status] ?? null,
  };
  await updateRun(runEntry);
  return { ok: true, run: runEntry };
}

async function refreshRuns(): Promise<Record<string, unknown>> {
  const settings = await loadSettings();
  const token = await getAccessToken();

  const runs = await getRuns();
  const pending = runs.filter((run) => !FINAL_RUN_STATUSES.includes(run.status));
  const updated = [...runs];

  for (const run of pending) {
    try {
      const headers: HeadersInit = {};
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }
      const response = await fetch(`${settings.apiBaseUrl}/api/agentic/runs/${run.runId}`, {
        headers,
      });
      if (response.status === 401) {
        if (token) {
          await clearAuthState();
        }
        continue;
      }
      if (response.status === 404) {
        const index = updated.findIndex((entry) => entry.runId === run.runId);
        if (index >= 0) {
          updated[index] = {
            ...run,
            status: 'missing',
            progress: 100,
            errorMessage: 'Run not found (server restarted)',
            updatedAt: new Date().toISOString(),
          };
        }
        continue;
      }
      if (!response.ok) {
        continue;
      }
      const payload = (await response.json()) as {
        status?: string;
        progress?: number | null;
        draft_status?: string | null;
        draft_metadata?: Record<string, unknown> | null;
        poster_id?: string | null;
        error_message?: string | null;
      };
      const index = updated.findIndex((entry) => entry.runId === run.runId);
      if (index >= 0) {
        updated[index] = {
          ...run,
          status: payload.status || run.status,
          progress: payload.progress ?? run.progress,
          draftStatus: payload.draft_status ?? run.draftStatus,
          draftMetadata: payload.draft_metadata ?? run.draftMetadata,
          posterId: payload.poster_id ?? (run as Record<string, unknown>).posterId,
          errorMessage: payload.error_message ?? run.errorMessage,
          updatedAt: new Date().toISOString(),
        } as RunEntry & { posterId?: string | null };
      }
    } catch {
      // Ignore failures; try next run.
    }
  }

  await setRuns(updated.slice(0, MAX_RUNS));
  return { ok: true, runs: updated.slice(0, MAX_RUNS) };
}

async function deleteRun(payload: { runId?: string; deleteDraft?: boolean }): Promise<Record<string, unknown>> {
  const runId = payload?.runId;
  if (!runId) {
    return { ok: false, error: 'Missing runId' };
  }
  const deleteDraft = payload?.deleteDraft !== false;
  const runs = await getRuns();
  const run = runs.find((entry) => entry.runId === runId);
  if (!run) {
    return { ok: false, error: 'Run not found' };
  }

  if (deleteDraft && run.draftId) {
    const settings = await loadSettings();
    const token = await getAccessToken();
    if (token) {
      try {
        const response = await fetch(`${settings.webAppOrigin}/api/drafts/${run.draftId}`, {
          method: 'DELETE',
          headers: {
            Authorization: `Bearer ${token}`,
          },
        });
        if (response.status === 401) {
          await clearAuthState();
        }
      } catch {
        // Ignore delete failures; we still clear the run locally.
      }
    }
  }

  await removeRun(runId);
  return { ok: true };
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (!message || typeof message.type !== 'string') {
    sendResponse({ ok: false, error: 'Unknown message' });
    return false;
  }

  if (message.type === 'auth:capture') {
    const session = message.payload || {};
    if (!session.access_token) {
      sendResponse({ ok: false, error: 'Missing access token' });
      return false;
    }
    void Promise.all([
      setAuthState({
        accessToken: String(session.access_token),
        refreshToken: session.refresh_token ? String(session.refresh_token) : null,
        expiresAt: session.expires_at ? Number(session.expires_at) : null,
        tokenType: session.token_type ? String(session.token_type) : 'bearer',
        userEmail: session.user?.email ? String(session.user.email) : null,
        capturedAt: new Date().toISOString(),
      }),
      clearAuthWarning(),
    ]).then(() => sendResponse({ ok: true }));
    return true;
  }

  if (message.type === 'auth:connect') {
    void beginAuthFlow().then(sendResponse);
    return true;
  }

  if (message.type === 'auth:clear') {
    void Promise.all([clearAuthState(), clearAuthWarning()]).then(() =>
      sendResponse({ ok: true })
    );
    return true;
  }

  if (message.type === 'auth:get') {
    void Promise.all([getAuthState(), getAuthWarning()]).then(([auth, warning]) =>
      sendResponse({ ok: true, auth, warning })
    );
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

  if (message.type === 'runs:delete') {
    void deleteRun(message.payload || {}).then(sendResponse);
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

  if (message.type === 'media:diagnose') {
    void diagnoseMediaFetch(message.payload || {}).then(sendResponse);
    return true;
  }

  sendResponse({ ok: false, error: 'Unhandled message' });
  return false;
});
