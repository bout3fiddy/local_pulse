import { createSignal, Show } from 'solid-js';
import { A } from '@solidjs/router';
import { Button, ErrorMessage } from '@/components/ui';
import { signIn, useAuth } from '@/stores/auth';

type AuthPanelVariant = 'full' | 'compact';

interface AuthPanelProps {
  variant?: AuthPanelVariant;
}

/** Map raw API/server errors to user-friendly messages. */
function sanitizeError(raw: string | null): string | null {
  if (!raw) return null;
  if (/\b(?:http|status(?: code)?)\s*5\d{2}\b|^5\d{2}$|internal server/i.test(raw)) {
    return 'Something went wrong. Please try again.';
  }
  if (/network|fetch|timeout/i.test(raw)) return 'Connection issue. Check your network and try again.';
  if (/\b401\b|unauthorized/i.test(raw)) return 'Your session has expired. Please sign in again.';
  if (/misconfigured/i.test(raw)) return 'Sign-in is temporarily unavailable.';
  return raw;
}

function AuthPanel(props: AuthPanelProps) {
  const { loading, error } = useAuth();
  const isCompact = () => props.variant === 'compact';
  const [attempted, setAttempted] = createSignal(false);

  /** Only show errors after the user has attempted to sign in,
   *  or if the error appeared after init (non-stale). */
  const visibleError = () => {
    const raw = error();
    if (!raw) return null;
    // Always show after a user-initiated attempt
    if (attempted()) return sanitizeError(raw);
    // Suppress preloaded init errors until the user acts
    return null;
  };

  const handleSignIn = () => {
    setAttempted(true);
    signIn({ returnTo: window.location.pathname + window.location.search });
  };

  return (
    <div class="auth-panel">
      <ErrorMessage message={visibleError()} variant="banner" color="magenta" class="mb-4" />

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

            <p class="auth-legal">
              By signing in, you agree to our{' '}
              <A href="/terms" class="auth-intro-link">terms</A>.
            </p>
          </>
        }
      >
        <div class="auth-section">
          <Button
            variant="action"
            class="auth-email-button"
            onClick={handleSignIn}
            disabled={loading()}
            loading={loading()}
            aria-label={loading() ? 'Signing in...' : 'Sign in'}
          >
            {loading() ? 'Signing in...' : 'Sign in'}
          </Button>
        </div>

        <p class="auth-legal">
          By continuing, you accept our{' '}
          <A href="/privacy" class="auth-intro-link">privacy policy</A>
          {' '}and{' '}
          <A href="/terms" class="auth-intro-link">terms</A>.
        </p>
      </Show>
    </div>
  );
}

export default AuthPanel;
