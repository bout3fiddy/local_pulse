import { createSignal } from 'solid-js';
import { A } from '@solidjs/router';
import { Button, ErrorMessage, Input } from '@/components/ui';
import { AppleIcon, GoogleIcon, SpotifyIcon } from '@/components/icons';
import { signInWithMagicLink, signInWithOAuth, useAuth } from '@/stores/auth';
import type { OAuthProvider } from '@/types/auth';

const MAGIC_LINK_HINT = 'We will email you a sign-in link.';

function AuthPanel() {
  const { loading, error } = useAuth();
  const [email, setEmail] = createSignal('');
  const [magicLinkSent, setMagicLinkSent] = createSignal(false);
  const [signingIn, setSigningIn] = createSignal<OAuthProvider | null>(null);
  const [sendingMagic, setSendingMagic] = createSignal(false);

  const handleMagicLink = async () => {
    if (!email().trim()) return;
    setSendingMagic(true);
    await signInWithMagicLink(email().trim());
    if (!error()) {
      setMagicLinkSent(true);
    }
    setSendingMagic(false);
  };

  const handleOAuth = async (provider: OAuthProvider) => {
    setSigningIn(provider);
    await signInWithOAuth(provider);
    setSigningIn(null);
  };

  return (
    <div class="auth-panel">
      <ErrorMessage message={error()} variant="banner" color="magenta" class="mb-4" />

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
    </div>
  );
}

export default AuthPanel;
