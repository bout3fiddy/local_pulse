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
      <span class="event-page-empty-heading">Page not found</span>
      <span class="event-page-empty-body">The page you're looking for doesn't exist or has been moved.</span>
      <A href="/" class="event-page-empty-cta">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6" /></svg>
        Back to events
      </A>
    </div>
  );
}

export default NotFound;
