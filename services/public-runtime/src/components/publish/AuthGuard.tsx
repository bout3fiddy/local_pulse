import { createEffect, Show, type ParentProps } from 'solid-js';
import { useNavigate } from '@solidjs/router';
import { useAuth } from '@/stores/auth';
import { setAuthIntent } from '@/utils/authIntent';

function AuthGuard(props: ParentProps) {
  const navigate = useNavigate();
  const { isAuthenticated, initialized } = useAuth();

  createEffect(() => {
    if (!initialized()) return;
    if (!isAuthenticated()) {
      setAuthIntent('upload');
      void navigate('/', { replace: true });
    }
  });

  return (
    <Show
      when={initialized() && isAuthenticated()}
      fallback={
        <div class="flex flex-col min-h-screen items-center justify-center">
          <div class="size-6 border-2 border-[var(--color-action-primary)] border-t-transparent rounded-full animate-spin" />
        </div>
      }
    >
      <div class="flex flex-col min-h-screen">{props.children}</div>
    </Show>
  );
}

export default AuthGuard;
