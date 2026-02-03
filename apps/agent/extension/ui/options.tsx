import { createSignal, onCleanup, onMount } from 'solid-js';
import { render } from 'solid-js/web';
import './styles.css';
import { DEFAULT_SETTINGS, loadSettings, saveSettings } from './lib/settings';
import { sendMessage } from './lib/messages';
import type { AuthState } from './types';

type AuthResponse = {
  ok?: boolean;
  auth?: AuthState | null;
  warning?: string | null;
  error?: string;
};

function OptionsApp() {
  const [apiBaseUrl, setApiBaseUrl] = createSignal(DEFAULT_SETTINGS.apiBaseUrl);
  const [webAppOrigin, setWebAppOrigin] = createSignal(DEFAULT_SETTINGS.webAppOrigin);
  const [debugDomSnapshot, setDebugDomSnapshot] = createSignal(false);
  const [debugMediaFetch, setDebugMediaFetch] = createSignal(false);
  const [configStatus, setConfigStatus] = createSignal<string | null>(null);
  const [auth, setAuth] = createSignal<AuthState | null>(null);
  const [authWarning, setAuthWarning] = createSignal<string | null>(null);
  const [authStatus, setAuthStatus] = createSignal<string | null>(null);
  const [authBusy, setAuthBusy] = createSignal(false);

  const refreshAuth = async () => {
    const response = (await sendMessage<AuthResponse>({ type: 'auth:get' })) || {};
    setAuth(response.auth ?? null);
    setAuthWarning(response.warning ?? null);
  };

  onMount(async () => {
    const settings = await loadSettings();
    setApiBaseUrl(settings.apiBaseUrl);
    setWebAppOrigin(settings.webAppOrigin);
    setDebugDomSnapshot(settings.debugDomSnapshot);
    setDebugMediaFetch(settings.debugMediaFetch);
    if (settings.ingestMode !== 'agentic') {
      await saveSettings({ ingestMode: 'agentic' });
    }
    await refreshAuth();

    const storageListener: Parameters<typeof chrome.storage.onChanged.addListener>[0] = (
      _changes,
      areaName
    ) => {
      if (areaName !== 'local') return;
      void refreshAuth();
    };
    chrome.storage.onChanged.addListener(storageListener);
    onCleanup(() => {
      chrome.storage.onChanged.removeListener(storageListener);
    });
  });

  const handleAuthAction = async () => {
    setAuthStatus(null);
    setAuthBusy(true);
    if (auth()?.accessToken) {
      await sendMessage({ type: 'auth:clear' });
      await refreshAuth();
      setAuthStatus('Signed out.');
      setAuthBusy(false);
      return;
    }
    const response = (await sendMessage<AuthResponse>({ type: 'auth:connect' })) || {};
    if (response.error) {
      setAuthStatus(response.error);
    } else {
      setAuthStatus('Complete sign-in in the opened tab.');
    }
    setAuthBusy(false);
  };

  const handleSubmit = async (event: Event) => {
    event.preventDefault();
    await saveSettings({
      apiBaseUrl: apiBaseUrl(),
      webAppOrigin: webAppOrigin(),
      debugDomSnapshot: debugDomSnapshot(),
      debugMediaFetch: debugMediaFetch(),
      ingestMode: 'agentic',
    });
    setConfigStatus('Saved.');
    window.setTimeout(() => setConfigStatus(null), 2000);
  };

  const authLine = () => {
    if (auth()?.accessToken) {
      return auth()?.userEmail ? `Connected · ${auth()?.userEmail}` : 'Connected';
    }
    return authWarning() || 'Not connected.';
  };

  return (
    <main class="app">
      <header>
        <div class="title-block">
          <small>Local Pulse</small>
          <h1>Extension Popup</h1>
        </div>
        <span class="pill">Account</span>
      </header>

      <section class="drawer-section">
        <div>
          <h2>Sign in</h2>
          <p class="muted">Connect the extension to your Local Pulse account.</p>
        </div>
        <p class="muted">{authLine()}</p>
        <div class="drawer-actions">
          <button
            class={`button ${auth()?.accessToken ? 'outline' : 'primary'}`}
            type="button"
            onClick={handleAuthAction}
            disabled={authBusy()}
          >
            {auth()?.accessToken ? 'Sign out' : 'Sign in'}
          </button>
          {authBusy() ? <span class="muted">Working…</span> : null}
        </div>
        {authStatus() ? <p class="muted">{authStatus()}</p> : null}
      </section>

      <section class="drawer-section">
        <form class="options-grid" onSubmit={handleSubmit}>
          <div>
            <h2>Configuration</h2>
            <p class="muted">Local URLs and diagnostics.</p>
          </div>
          <div class="field">
            <label for="api-base">API Base URL</label>
            <input
              id="api-base"
              type="text"
              value={apiBaseUrl()}
              onInput={(event) => setApiBaseUrl(event.currentTarget.value)}
              required
            />
          </div>
          <div class="field">
            <label for="web-origin">Web App Origin</label>
            <input
              id="web-origin"
              type="text"
              value={webAppOrigin()}
              onInput={(event) => setWebAppOrigin(event.currentTarget.value)}
              required
            />
          </div>
          <label class="field checkbox-field">
            <span>Debug DOM snapshot logging</span>
            <input
              type="checkbox"
              checked={debugDomSnapshot()}
              onChange={(event) => setDebugDomSnapshot(event.currentTarget.checked)}
            />
          </label>
          <label class="field checkbox-field">
            <span>Debug media fetch diagnostics</span>
            <input
              type="checkbox"
              checked={debugMediaFetch()}
              onChange={(event) => setDebugMediaFetch(event.currentTarget.checked)}
            />
          </label>
          <div class="drawer-actions">
            <button class="button primary" type="submit">
              Save settings
            </button>
            {configStatus() ? <span class="muted">{configStatus()}</span> : null}
          </div>
        </form>
      </section>
    </main>
  );
}

render(() => <OptionsApp />, document.getElementById('app')!);
