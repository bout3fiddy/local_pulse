/* @refresh reload */
import { render } from 'solid-js/web';
import App from './App';
import { installDeployRecoveryHandlers } from './lib/deployRecovery';
import { buildServiceWorkerPath } from './lib/serviceWorkerPath';
import './styles/index.css';

// Activate deferred CSS — the full stylesheet ships with media="print" to avoid
// render-blocking; swap to "all" once JS runs (CSP-safe, no inline handler).
const deferredCss = document.getElementById('deferred-css') as HTMLLinkElement | null;
if (deferredCss) deferredCss.media = 'all';

const SERVICE_WORKER_PATH = buildServiceWorkerPath(__LP_BUILD_ID__);
const AUTH_HASH_KEYS = ['access_token=', 'refresh_token=', 'error='];

const root = document.getElementById('root');

if (!root) {
  throw new Error('Root element not found. Make sure there is a <div id="root"></div> in your HTML.');
}

const captureBootstrapHash = () => {
  const hash = window.location.hash || '';
  if (!hash) return;
  if (AUTH_HASH_KEYS.some((key) => hash.includes(key))) {
    (window as Window & { __LP_AUTH_HASH__?: string }).__LP_AUTH_HASH__ = hash;
    return;
  }

  // Some history integrations will strip non-auth hashes on first load.
  // Capture them so deep links can still resolve after the router mounts.
  (window as Window & { __LP_BOOTSTRAP_HASH__?: string }).__LP_BOOTSTRAP_HASH__ = hash;
};

captureBootstrapHash();

const cleanupDeployRecovery = installDeployRecoveryHandlers(__LP_BUILD_ID__);

render(() => <App />, root);

// In dev, stale service workers/caches can make the app appear "stuck" on old code.
// Only register in production builds; best-effort unregister in dev.
if ('serviceWorker' in navigator) {
  if (import.meta.env.DEV) {
    void navigator.serviceWorker
      .getRegistrations()
      .then((regs) => Promise.all(regs.map((reg) => reg.unregister())))
      .catch(() => {
        // Non-critical.
      });

    if ('caches' in window) {
      void caches
        .keys()
        .then((keys) => Promise.all(keys.map((key) => caches.delete(key))))
        .catch(() => {
          // Non-critical.
        });
    }
  }

  if (import.meta.env.PROD) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register(SERVICE_WORKER_PATH).catch(() => {
        // Service worker registration failure is non-critical to the user experience.
      });
    });
  }
}

window.addEventListener('beforeunload', cleanupDeployRecovery, { once: true });
