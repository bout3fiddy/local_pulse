import { Suspense, type ParentProps } from 'solid-js';
import { ToastContainer } from '@/components/ui';

function Layout(props: ParentProps) {
  return (
    <div class="min-h-screen bg-bg-primary">
      <Suspense fallback={<PageLoadingFallback />}>
        {props.children}
      </Suspense>
      <ToastContainer />
    </div>
  );
}

function PageLoadingFallback() {
  return (
    <div class="flex items-center justify-center min-h-[50vh]">
      <div class="flex flex-col items-center gap-4">
        <div class="size-8 border-2 border-accent-primary border-t-transparent rounded-full animate-spin" />
        <span class="text-fg-tertiary text-sm font-mono">Loading...</span>
      </div>
    </div>
  );
}

export default Layout;
