import { lazy } from 'solid-js';
import { Router, Route } from '@solidjs/router';
import Layout from '@components/layout/Layout';

// Lazy-loaded pages for code splitting
const Landing = lazy(() => import('@pages/Landing'));
const EventDetail = lazy(() => import('@pages/EventDetail'));
const Timeline = lazy(() => import('@pages/Timeline'));
const About = lazy(() => import('@pages/About'));
const NotFound = lazy(() => import('@pages/NotFound'));

/**
 * Main application component with routing configuration.
 * Uses Solid Router with lazy-loaded pages for optimal bundle splitting.
 */
function App() {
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
