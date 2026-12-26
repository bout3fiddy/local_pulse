import { lazy, onMount } from 'solid-js';
import { Router, Route, Navigate } from '@solidjs/router';
import Layout from '@/components/layout/Layout';

const CatalogHome = lazy(() => import('@/pages/catalog/CatalogHome'));
const CityView = lazy(() => import('@/pages/catalog/CityView'));
const EventPage = lazy(() => import('@/pages/event/EventPage'));
const About = lazy(() => import('@/pages/About'));
const DevDocs = lazy(() => import('@/pages/devdocs/DevDocs'));
const Privacy = lazy(() => import('@/pages/legal/Privacy'));
const Terms = lazy(() => import('@/pages/legal/Terms'));
const NotFound = lazy(() => import('@/pages/NotFound'));

const ROUTE_PREFETCH_FALLBACK_DELAY_MS = 0;
const ROUTE_PREFETCH_IDLE_TIMEOUT_MS = 2000;

function App() {
  onMount(() => {
    scheduleRoutePrefetch();
  });

  return (
    <Router root={Layout}>
      <Route path="/" component={CatalogHome} />
      <Route path="/cities/:citySlug" component={CityView} />
      <Route path="/events/e/:eventSlug" component={EventPage} />
      <Route path="/events/:citySlug/e/:eventSlug" component={EventPage} />
      <Route path="/about" component={About} />
      <Route path="/dev" component={DevDocs} />
      <Route path="/mcp-api" component={() => <Navigate href="/dev" />} />
      <Route path="/privacy" component={Privacy} />
      <Route path="/terms" component={Terms} />
      <Route path="*404" component={NotFound} />
    </Router>
  );
}

function scheduleRoutePrefetch() {
  const prefetch = () => {
    void import('@/pages/catalog/CityView').catch(() => {});
  };

  if ('requestIdleCallback' in window) {
    window.requestIdleCallback(prefetch, { timeout: ROUTE_PREFETCH_IDLE_TIMEOUT_MS });
    return;
  }

  setTimeout(prefetch, ROUTE_PREFETCH_FALLBACK_DELAY_MS);
}

export default App;
