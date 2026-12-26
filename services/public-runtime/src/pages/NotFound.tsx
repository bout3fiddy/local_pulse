import { A } from '@solidjs/router';
import { Footer, Header } from '@/components/layout';
import InkVignette from '@/components/ui/InkVignette';
import { usePageTitle } from '@/hooks/usePageTitle';

/**
 * 404 Not Found page.
 * Displayed when no route matches the current URL.
 */
function NotFound() {
  usePageTitle(() => 'Not found');
  return (
    <div class="event-page">
      <Header />
      <main class="event-page-empty">
        <InkVignette name="raincoat" class="event-page-empty-art" />
        <h1 class="event-page-empty-heading">Page not found</h1>
        <p class="event-page-empty-body">
          The page you're looking for doesn't exist or has been moved.
        </p>
        <div class="event-page-empty-actions">
          <A href="/" class="event-page-empty-cta">
            Back to events
          </A>
        </div>
      </main>
      <Footer />
    </div>
  );
}

export default NotFound;
