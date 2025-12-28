import { A, useLocation } from '@solidjs/router';

/**
 * 404 Not Found page.
 * Displayed when no route matches the current URL.
 */
function NotFound() {
  const location = useLocation();
  
  return (
    <div class="min-h-[60vh] flex items-center justify-center px-4">
      <div class="text-center">
        {/* Error code */}
        <div class="mb-6">
          <span class="text-8xl font-bold text-accent-primary">404</span>
        </div>
        
        {/* Message */}
        <h1 class="text-2xl font-bold text-fg-primary mb-2">
          Page Not Found
        </h1>
        <p class="text-fg-secondary mb-2">
          The page you're looking for doesn't exist.
        </p>
        <p class="text-fg-tertiary text-sm font-mono mb-8">
          Path: {location.pathname}
        </p>
        
        {/* Action */}
        <A href="/" class="btn-primary inline-block">
          Go Home
        </A>
      </div>
    </div>
  );
}

export default NotFound;
