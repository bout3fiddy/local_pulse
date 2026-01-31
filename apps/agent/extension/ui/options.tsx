import { createSignal, onMount } from 'solid-js';
import { render } from 'solid-js/web';
import './styles.css';
import { DEFAULT_SETTINGS, loadSettings, saveSettings } from './lib/settings';

function OptionsApp() {
  const [apiBaseUrl, setApiBaseUrl] = createSignal(DEFAULT_SETTINGS.apiBaseUrl);
  const [webAppOrigin, setWebAppOrigin] = createSignal(DEFAULT_SETTINGS.webAppOrigin);
  const [debugDomSnapshot, setDebugDomSnapshot] = createSignal(false);
  const [status, setStatus] = createSignal<string | null>(null);

  onMount(async () => {
    const settings = await loadSettings();
    setApiBaseUrl(settings.apiBaseUrl);
    setWebAppOrigin(settings.webAppOrigin);
    setDebugDomSnapshot(settings.debugDomSnapshot);
  });

  const handleSubmit = async (event: Event) => {
    event.preventDefault();
    await saveSettings({
      apiBaseUrl: apiBaseUrl(),
      webAppOrigin: webAppOrigin(),
      debugDomSnapshot: debugDomSnapshot(),
    });
    setStatus('Saved! Reconnect in the panel if auth breaks.');
  };

  return (
    <main class="app">
      <header>
        <div class="title-block">
          <small>Local Pulse</small>
          <h1>Extension Settings</h1>
        </div>
        <span class="pill">Config</span>
      </header>

      <section class="card">
        <form class="options-grid" onSubmit={handleSubmit}>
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
          <label class="field">
            <span>Debug DOM snapshot logging</span>
            <input
              type="checkbox"
              checked={debugDomSnapshot()}
              onChange={(event) => setDebugDomSnapshot(event.currentTarget.checked)}
            />
          </label>
          <button class="button primary" type="submit">
            Save settings
          </button>
          {status() ? <p class="status-note">{status()}</p> : null}
        </form>
      </section>
    </main>
  );
}

render(() => <OptionsApp />, document.getElementById('app')!);
