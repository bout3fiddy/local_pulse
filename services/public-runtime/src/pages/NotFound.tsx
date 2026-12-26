import { A } from '@solidjs/router';
import CompassIcon from '@/components/ui/CompassIcon';
import { usePageTitle } from '@/hooks/usePageTitle';

/**
 * 404 Not Found page.
 * Displayed when no route matches the current URL.
 */
function NotFound() {
  usePageTitle(() => 'Not found');
  return (
    <div class="event-page-empty">
      <div class="event-page-empty-icon">
        <CompassIcon />
      </div>
      <h1 class="event-page-empty-heading">Page not found</h1>
      <p class="event-page-empty-body">
        The page you're looking for doesn't exist or has been moved.
      </p>
      <div class="event-page-empty-actions">
        <A href="/" class="event-page-empty-cta">
          Back to events
        </A>
      </div>
    </div>
  );
}

export default NotFound;
