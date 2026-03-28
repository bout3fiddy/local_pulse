import { Show } from 'solid-js';
import { A } from '@solidjs/router';
import { ErrorMessage } from '@/components/ui';
import { useAuth } from '@/stores/auth';

function AuthPanel() {
  const { error } = useAuth();

  return (
    <div class="auth-panel">
      <Show when={error()}>
        <ErrorMessage message={error()} variant="banner" color="magenta" class="mb-4" />
      </Show>

      <hanko-auth />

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
