import { Show } from 'solid-js';
import { A } from '@solidjs/router';
import ErrorMessage from '@/design-system/primitives/ErrorMessage';
import { useAuth, isAuthBypassed } from '@/stores/auth';
import MockHankoAuth from '@/components/MockHankoAuth';

function AuthPanel() {
  const { error } = useAuth();

  return (
    <div class="auth-panel">
      <Show when={error()}>
        <ErrorMessage message={error()} variant="banner" color="magenta" class="mb-4" />
      </Show>

      <Show when={isAuthBypassed()} fallback={<hanko-auth />}>
        <MockHankoAuth />
      </Show>

      <p class="auth-legal">
        By continuing, you accept our{' '}
        <A href="/privacy" class="auth-intro-link">privacy policy</A>
        {' '}and{' '}
        <A href="/terms" class="auth-intro-link">terms</A>.
      </p>
    </div>
  );
}

export default AuthPanel;
