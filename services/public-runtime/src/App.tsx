import { lazy, onMount, onCleanup } from 'solid-js';
import { Router, Route, Navigate } from '@solidjs/router';
import Layout from '@/components/layout/Layout';
import { initAuth } from '@/stores/auth';

const Landing = lazy(() => import('@/pages/Landing'));
const EventPage = lazy(() => import('@/pages/EventPage'));
const About = lazy(() => import('@/pages/About'));
const MCPConnect = lazy(() => import('@/pages/MCPConnect'));
const Privacy = lazy(() => import('@/pages/Privacy'));
const Terms = lazy(() => import('@/pages/Terms'));
const NotFound = lazy(() => import('@/pages/NotFound'));
const PublishDashboard = lazy(() => import('@/pages/publish/PublishDashboard'));
const UploadFlowPage = lazy(() => import('@/pages/publish/UploadFlowPage'));

const ROUTE_PREFETCH_FALLBACK_DELAY_MS = 0;
const ROUTE_PREFETCH_IDLE_TIMEOUT_MS = 2000;

/**
 * Main application component with routing configuration.
 * Initializes auth on mount and sets up lazy-loaded routes.
 */
function App() {
  let cleanupAuth: (() => void) | undefined;

  onMount(async () => {
    cleanupAuth = await initAuth();
    scheduleRoutePrefetch();
  });

  onCleanup(() => {
    cleanupAuth?.();
  });

  return (
    <Router root={Layout}>
      <Route path="/" component={Landing} />
      <Route path="/cities/:citySlug" component={Landing} />
      <Route path="/events/e/:eventSlug" component={EventPage} />
      <Route path="/events/:citySlug/e/:eventSlug" component={EventPage} />
      <Route path="/publish/preview/:posterId" component={EventPage} />
      <Route path="/publish" component={PublishDashboard} />
      <Route path="/publish/new" component={UploadFlowPage} />
      <Route path="/publish/edit/:draftId" component={UploadFlowPage} />
      <Route path="/about" component={About} />
      <Route path="/dev" component={MCPConnect} />
      <Route path="/mcp-api" component={() => <Navigate href="/dev" />} />
      <Route path="/privacy" component={Privacy} />
      <Route path="/terms" component={Terms} />
      <Route path="*404" component={NotFound} />
    </Router>
  );
}

function scheduleRoutePrefetch() {
  const prefetch = () => {
    void import('@/pages/About').catch(() => {
      // Prefetch failures are non-critical and should not block the UI.
    });
    void import('@/pages/MCPConnect').catch(() => {
      // Prefetch failures are non-critical and should not block the UI.
    });
  };

  if ('requestIdleCallback' in window) {
    window.requestIdleCallback(prefetch, { timeout: ROUTE_PREFETCH_IDLE_TIMEOUT_MS });
    return;
  }

  setTimeout(prefetch, ROUTE_PREFETCH_FALLBACK_DELAY_MS);
}

export default App;
