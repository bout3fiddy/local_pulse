import { createSignal } from 'solid-js';
import { signInWithOAuth, useAuth } from '@/stores/auth';
import type { OAuthProvider } from '@/types/auth';

export interface OAuthSignInState {
  loading: () => boolean;
  error: () => string | null;
  signingIn: () => OAuthProvider | null;
  handleOAuth: (provider: OAuthProvider) => Promise<void>;
}

export function useOAuthSignIn(): OAuthSignInState {
  const { loading, error } = useAuth();
  const [signingIn, setSigningIn] = createSignal<OAuthProvider | null>(null);

  const handleOAuth = async (provider: OAuthProvider) => {
    setSigningIn(provider);
    try {
      await signInWithOAuth(provider);
    } finally {
      setSigningIn(null);
    }
  };

  return {
    loading,
    error,
    signingIn,
    handleOAuth,
  };
}
