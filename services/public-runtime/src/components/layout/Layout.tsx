import { ErrorBoundary, Suspense, type ParentProps } from 'solid-js';
import AppToaster from '@/components/ui/AppToaster';

function Layout(props: ParentProps) {
  return (
    <div class="min-h-screen bg-bg-primary">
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
        <div class="size-8 border-2 border-hero-bg border-t-transparent rounded-full animate-spin" />
        <span class="text-fg-tertiary text-base font-sans">Loading</span>
      </div>
    </div>
  );
}

export default Layout;
