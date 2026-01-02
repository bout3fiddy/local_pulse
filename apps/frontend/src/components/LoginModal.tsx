import { createSignal, Show } from 'solid-js';
import { signInWithOAuth, useAuth } from '@stores/auth';
import type { OAuthProvider } from '@/types/auth';
import { BaseModal, ErrorMessage } from '@/components/ui';
import { GoogleIcon } from '@/components/icons';

interface LoginModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

function LoginModal(props: LoginModalProps) {
  const { loading, error } = useAuth();
  const [signingIn, setSigningIn] = createSignal(false);

  const handleSignIn = async (provider: OAuthProvider) => {
    setSigningIn(true);
    await signInWithOAuth(provider);
  };

  return (
    <BaseModal
      open={props.open}
      onOpenChange={props.onOpenChange}
      title="Sign In"
      description="Sign in to save your favorite events and upload posters."
    >
      <ErrorMessage message={error()} variant="banner" color="magenta" class="mb-4" />

      <div class="space-y-3">
        <button
          type="button"
          onClick={() => handleSignIn('google')}
          disabled={loading() || signingIn()}
          class="flex w-full items-center justify-center gap-3 rounded border border-border bg-bg-secondary px-4 py-3 font-mono text-sm font-bold uppercase tracking-wider text-fg-primary shadow-soft-sm transition-all hover:border-accent-gold hover:bg-accent-gold/10 hover:text-accent-gold hover:shadow-soft-md disabled:cursor-not-allowed disabled:opacity-50"
        >
          <GoogleIcon class="h-5 w-5" />
          {signingIn() ? 'Signing in...' : 'Continue with Google'}
        </button>
      </div>

      <p class="mt-6 text-center font-mono text-xs text-fg-tertiary">
        By signing in, you agree to our terms of service.
      </p>
    </BaseModal>
  );
}

export default LoginModal;
