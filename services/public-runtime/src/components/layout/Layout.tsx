import { Suspense, type ParentProps } from 'solid-js';
import AppToaster from '@/components/ui/AppToaster';
import { useAuth } from '@/stores/auth';
import { useLikeIntentConsumer } from '@/hooks/useLikeIntentConsumer';

function Layout(props: ParentProps) {
  const { user } = useAuth();
  useLikeIntentConsumer(user);

  return (
    <div class="min-h-screen bg-bg-primary">
      <AppToaster />
      <Suspense fallback={<PageLoadingFallback />}>
        {props.children}
      </Suspense>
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
