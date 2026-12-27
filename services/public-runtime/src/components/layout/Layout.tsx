import { createEffect, ErrorBoundary, Suspense, type ParentProps } from 'solid-js';
import { useLocation } from '@solidjs/router';
import AppToaster from '@/components/ui/AppToaster';
import { Spinner } from '@/design-system';

function syncRouteCanonical(pathname: string): void {
  if (typeof document === 'undefined' || typeof window === 'undefined') return;
  const url = new URL(pathname || '/', window.location.origin).toString();

  let canonical = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (!canonical) {
    canonical = document.createElement('link');
    canonical.rel = 'canonical';
    document.head.appendChild(canonical);
  }
  canonical.href = url;

  const ogUrl = document.head.querySelector<HTMLMetaElement>('meta[property="og:url"]');
  if (ogUrl) ogUrl.content = url;
}

function Layout(props: ParentProps) {
  const location = useLocation();

  // Keep <link rel="canonical"> and og:url aligned with the current SPA route so
  // browser share sheets (notably iOS Safari) share the active page instead of "/".
  createEffect(() => {
    syncRouteCanonical(location.pathname);
  });

  return (
    <div class="paper-ground min-h-screen">
      <AppToaster />
      <ErrorBoundary fallback={(err, reset) => <PageErrorFallback error={err} reset={reset} />}>
        <Suspense fallback={<PageLoadingFallback />}>
          {props.children}
        </Suspense>
      </ErrorBoundary>
    </div>
  );
}

function PageErrorFallback(props: { error: unknown; reset: () => void }) {
  return (
    <div class="flex items-center justify-center min-h-[50vh]">
      <div class="flex flex-col items-center gap-4 max-w-md text-center px-4">
        <h2 class="text-fg-primary text-lg font-semibold">Something went wrong</h2>
        <p class="text-fg-tertiary text-base">
          {props.error instanceof Error ? props.error.message : 'An unexpected error occurred.'}
        </p>
        <button
          type="button"
          class="px-4 py-2 text-base font-medium rounded-sm bg-hero-bg text-bg-primary hover:bg-hero-bg-hover"
          onClick={() => props.reset()}
        >
          Try again
        </button>
      </div>
    </div>
  );
}

function PageLoadingFallback() {
  return (
    <div class="flex items-center justify-center min-h-[50vh]">
      <div class="flex flex-col items-center gap-4">
        <Spinner />
        <span class="text-fg-tertiary text-base font-sans">Loading</span>
      </div>
    </div>
  );
}

export default Layout;
