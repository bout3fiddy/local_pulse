import { lazy, onMount, onCleanup } from 'solid-js';
import { Router, Route } from '@solidjs/router';
import Layout from '@components/layout/Layout';
import { initAuth } from '@stores/auth';

const Landing = lazy(() => import('@pages/Landing'));
const EventDetail = lazy(() => import('@pages/EventDetail'));
const Timeline = lazy(() => import('@pages/Timeline'));
const About = lazy(() => import('@pages/About'));
const NotFound = lazy(() => import('@pages/NotFound'));

/**
 * Main application component with routing configuration.
 * Initializes auth on mount and sets up lazy-loaded routes.
 */
function App() {
  let cleanupAuth: (() => void) | undefined;

  onMount(async () => {
    cleanupAuth = await initAuth();
  });

  onCleanup(() => {
    cleanupAuth?.();
  });

  return (
    <Router root={Layout}>
      <Route path="/" component={Landing} />
      <Route path="/events/:city/:slug" component={EventDetail} />
      <Route path="/event/:posterId" component={EventDetail} />
      <Route path="/timeline" component={Timeline} />
      <Route path="/about" component={About} />
      <Route path="*404" component={NotFound} />
    </Router>
  );
}

export default App;
