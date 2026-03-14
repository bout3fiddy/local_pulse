import { Show } from 'solid-js';
import { A } from '@solidjs/router';
import { Button, ErrorMessage } from '@/components/ui';
import { signIn, useAuth } from '@/stores/auth';

type AuthPanelVariant = 'full' | 'compact';

interface AuthPanelProps {
  variant?: AuthPanelVariant;
}

function AuthPanel(props: AuthPanelProps) {
  const { loading, error } = useAuth();
  const isCompact = () => props.variant === 'compact';

  const handleSignIn = () => {
    signIn({ returnTo: window.location.pathname + window.location.search });
  };

  return (
    <div class="auth-panel">
      <ErrorMessage message={error()} variant="banner" color="magenta" class="mb-4" />

      <Show
        when={!isCompact()}
        fallback={
          <>
            <Button
              variant="action"
              onClick={handleSignIn}
              disabled={loading()}
              class="auth-provider-button"
            >
              {loading() ? 'Signing in...' : 'Sign in'}
            </Button>

            <p class="mt-6 text-center font-mono text-xs text-fg-tertiary">
              By signing in, you agree to our terms of service.
            </p>
          </>
        }
      >
        <p class="auth-intro">
          By continuing, you accept our{' '}
          <A href="/privacy" class="auth-intro-link">Privacy Policy</A>
          {' '}and{' '}
          <A href="/terms" class="auth-intro-link">Terms</A>.
        </p>

        <div class="auth-section">
          <Button
            variant="action"
            class="auth-email-button"
            onClick={handleSignIn}
            disabled={loading()}
            loading={loading()}
          >
            Sign in
          </Button>
        </div>
      </Show>
    </div>
  );
}

export default AuthPanel;
