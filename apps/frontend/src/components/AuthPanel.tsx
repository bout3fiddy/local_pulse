import { createSignal } from 'solid-js';
import { Button, ErrorMessage, Input } from '@/components/ui';
import { AppleIcon, GoogleIcon, SpotifyIcon } from '@/components/icons';
import { signInWithMagicLink, signInWithOAuth, useAuth } from '@/stores/auth';
import type { OAuthProvider } from '@/types/auth';

const AUTH_INTRO_COPY = 'By continuing, you accept our privacy policy and terms.';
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

      <p class="auth-intro">{AUTH_INTRO_COPY}</p>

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

      <div class="auth-providers">
        <Button
          variant="ghost"
          class="auth-provider-button"
          onClick={() => handleOAuth('google')}
          disabled={loading() || signingIn() !== null}
        >
          <GoogleIcon class="auth-provider-icon" />
          {signingIn() === 'google' ? 'Signing in...' : 'Google'}
        </Button>
        <Button
          variant="ghost"
          class="auth-provider-button"
          onClick={() => handleOAuth('spotify')}
          disabled={loading() || signingIn() !== null}
        >
          <SpotifyIcon class="auth-provider-icon" />
          {signingIn() === 'spotify' ? 'Signing in...' : 'Spotify'}
        </Button>
        <Button
          variant="ghost"
          class="auth-provider-button"
          onClick={() => handleOAuth('apple')}
          disabled={loading() || signingIn() !== null}
        >
          <AppleIcon class="auth-provider-icon" />
          {signingIn() === 'apple' ? 'Signing in...' : 'Apple'}
        </Button>
      </div>
    </div>
  );
}

export default AuthPanel;
