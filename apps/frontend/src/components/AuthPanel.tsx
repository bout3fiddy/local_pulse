import { createSignal, Show } from 'solid-js';
import { A } from '@solidjs/router';
import { Button, ErrorMessage, Input } from '@/components/ui';
import { AppleIcon, GoogleIcon, SpotifyIcon } from '@/components/icons';
import { signInWithMagicLink } from '@/stores/auth';
import { useOAuthSignIn } from '@/hooks/useOAuthSignIn';

const MAGIC_LINK_HINT = 'We will email you a sign-in link.';

type AuthPanelVariant = 'full' | 'compact';

interface AuthPanelProps {
  variant?: AuthPanelVariant;
}

function AuthPanel(props: AuthPanelProps) {
  const { loading, error, signingIn, handleOAuth } = useOAuthSignIn();
  const [email, setEmail] = createSignal('');
  const [magicLinkSent, setMagicLinkSent] = createSignal(false);
  const [sendingMagic, setSendingMagic] = createSignal(false);

  const isCompact = () => props.variant === 'compact';

  const handleMagicLink = async () => {
    if (!email().trim()) return;
    setSendingMagic(true);
    await signInWithMagicLink(email().trim());
    if (!error()) {
      setMagicLinkSent(true);
    }
    setSendingMagic(false);
  };

  return (
    <div class="auth-panel">
      <ErrorMessage message={error()} variant="banner" color="magenta" class="mb-4" />

      <Show
        when={!isCompact()}
        fallback={
          <>
            <div class="space-y-3">
              <button
                type="button"
                onClick={() => handleOAuth('google')}
                disabled={loading() || signingIn() !== null}
                class="flex w-full items-center justify-center gap-3 rounded border border-border bg-bg-secondary px-4 py-3 font-mono text-sm font-bold uppercase tracking-wider text-fg-primary shadow-soft-sm transition-all hover:border-accent-gold hover:bg-accent-gold/10 hover:text-accent-gold hover:shadow-soft-md disabled:cursor-not-allowed disabled:opacity-50"
              >
                <GoogleIcon class="h-5 w-5" />
                {signingIn() === 'google' || loading() ? 'Signing in...' : 'Continue with Google'}
              </button>
            </div>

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
          <Input
            type="email"
            value={email()}
            placeholder="Enter your email"
            hint={MAGIC_LINK_HINT}
            onInput={(event) => {
              const target = event.currentTarget as HTMLInputElement | null;
              if (target) {
                setEmail(target.value);
                setMagicLinkSent(false);
              }
            }}
          />
          <Button
            class="auth-email-button"
            onClick={handleMagicLink}
            disabled={loading() || sendingMagic() || !email().trim()}
            loading={sendingMagic()}
          >
            {magicLinkSent() ? 'Check your email' : 'Send magic link'}
          </Button>
        </div>

        <div class="auth-divider">
          <span>or continue with</span>
        </div>

        <div class="auth-providers-icons">
          <button
            type="button"
            class="auth-provider-icon-btn auth-provider-icon-btn--google"
            onClick={() => handleOAuth('google')}
            disabled={loading() || signingIn() !== null}
            aria-label="Sign in with Google"
          >
            <GoogleIcon class="auth-provider-icon-svg" />
          </button>
          <button
            type="button"
            class="auth-provider-icon-btn auth-provider-icon-btn--spotify"
            onClick={() => handleOAuth('spotify')}
            disabled={loading() || signingIn() !== null}
            aria-label="Sign in with Spotify"
          >
            <SpotifyIcon class="auth-provider-icon-svg" />
          </button>
          <button
            type="button"
            class="auth-provider-icon-btn auth-provider-icon-btn--apple"
            onClick={() => handleOAuth('apple')}
            disabled={loading() || signingIn() !== null}
            aria-label="Sign in with Apple"
          >
            <AppleIcon class="auth-provider-icon-svg" />
          </button>
        </div>
      </Show>
    </div>
  );
}

export default AuthPanel;
