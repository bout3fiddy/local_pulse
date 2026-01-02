import { lazy, onMount, onCleanup } from 'solid-js';
import { Router, Route } from '@solidjs/router';
import Layout from '@components/layout/Layout';
import { initAuth } from '@stores/auth';
import { fetchFilterOptions } from '@/lib/api';
import { getNavigatorConnection, shouldPrefetch } from '@/lib/prefetch/network';

const Landing = lazy(() => import('@pages/Landing'));
const Timeline = lazy(() => import('@pages/Timeline'));
const About = lazy(() => import('@pages/About'));
const Privacy = lazy(() => import('@pages/Privacy'));
const Terms = lazy(() => import('@pages/Terms'));
const NotFound = lazy(() => import('@pages/NotFound'));

const ROUTE_PREFETCH_FALLBACK_DELAY_MS = 0;
const ROUTE_PREFETCH_IDLE_TIMEOUT_MS = 2000;
const FILTERS_PREFETCH_FALLBACK_DELAY_MS = 0;
const FILTERS_PREFETCH_IDLE_TIMEOUT_MS = 2000;

/**
 * Main application component with routing configuration.
 * Initializes auth on mount and sets up lazy-loaded routes.
 */
function App() {
  let cleanupAuth: (() => void) | undefined;

  onMount(async () => {
    cleanupAuth = await initAuth();
    scheduleRoutePrefetch();
    scheduleFilterPrefetch();
  });

  onCleanup(() => {
    cleanupAuth?.();
  });

  return (
    <Router root={Layout}>
      <Route path="/" component={Landing} />
      <Route path="/timeline" component={Timeline} />
      <Route path="/about" component={About} />
      <Route path="/privacy" component={Privacy} />
      <Route path="/terms" component={Terms} />
      <Route path="*404" component={NotFound} />
    </Router>
  );
}

function scheduleRoutePrefetch() {
  const prefetch = () => {
    void import('@pages/Timeline').catch(() => {
      // Prefetch failures are non-critical and should not block the UI.
    });
    void import('@pages/About').catch(() => {
      // Prefetch failures are non-critical and should not block the UI.
    });
  };

  if ('requestIdleCallback' in window) {
    window.requestIdleCallback(prefetch, { timeout: ROUTE_PREFETCH_IDLE_TIMEOUT_MS });
    return;
  }

  setTimeout(prefetch, ROUTE_PREFETCH_FALLBACK_DELAY_MS);
}

function scheduleFilterPrefetch() {
  if (!shouldPrefetch(getNavigatorConnection())) {
    return;
  }

  const prefetch = () => {
    void fetchFilterOptions().catch(() => {
      // Filter prefetch failures are non-critical and should not block the UI.
    });
  };

  if ('requestIdleCallback' in window) {
    window.requestIdleCallback(prefetch, { timeout: FILTERS_PREFETCH_IDLE_TIMEOUT_MS });
    return;
  }

  setTimeout(prefetch, FILTERS_PREFETCH_FALLBACK_DELAY_MS);
}

export default App;
