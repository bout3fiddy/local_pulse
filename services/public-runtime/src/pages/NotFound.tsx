import { A } from '@solidjs/router';

/**
 * 404 Not Found page.
 * Displayed when no route matches the current URL.
 */
function NotFound() {
  return (
    <div class="event-page-empty">
      <div class="event-page-empty-icon">
        <svg viewBox="0 0 64 64" fill="none">
          {/* Outer ring */}
          <circle cx="32" cy="32" r="30" fill="#EDE6DD" stroke="#C9BFB3" stroke-width="2" />
          {/* Inner face */}
          <circle cx="32" cy="32" r="25" fill="#F7F2ED" />
          {/* Cardinal ticks */}
          <line x1="32" y1="9" x2="32" y2="14" stroke="#B8ADA3" stroke-width="1.5" stroke-linecap="round" />
          <line x1="32" y1="50" x2="32" y2="55" stroke="#B8ADA3" stroke-width="1.5" stroke-linecap="round" />
          <line x1="9" y1="32" x2="14" y2="32" stroke="#B8ADA3" stroke-width="1.5" stroke-linecap="round" />
          <line x1="50" y1="32" x2="55" y2="32" stroke="#B8ADA3" stroke-width="1.5" stroke-linecap="round" />
          {/* Minor ticks */}
          <line x1="16.2" y1="16.2" x2="19.7" y2="19.7" stroke="#D1C9C0" stroke-width="1" stroke-linecap="round" />
          <line x1="44.3" y1="44.3" x2="47.8" y2="47.8" stroke="#D1C9C0" stroke-width="1" stroke-linecap="round" />
          <line x1="47.8" y1="16.2" x2="44.3" y2="19.7" stroke="#D1C9C0" stroke-width="1" stroke-linecap="round" />
          <line x1="16.2" y1="47.8" x2="19.7" y2="44.3" stroke="#D1C9C0" stroke-width="1" stroke-linecap="round" />
          {/* Needle — north half (terracotta) */}
          <polygon points="32,14 35.5,32 28.5,32" fill="hsl(16,76%,42%)" />
          {/* Needle — south half (cream) */}
          <polygon points="32,50 35.5,32 28.5,32" fill="#D1C9C0" />
          {/* Center pin */}
          <circle cx="32" cy="32" r="3" fill="#1F1814" />
          <circle cx="32" cy="32" r="1.5" fill="#F7F2ED" />
        </svg>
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
