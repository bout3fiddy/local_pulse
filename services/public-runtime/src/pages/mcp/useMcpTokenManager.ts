import { createEffect, createMemo, createResource, createSignal, type Accessor } from 'solid-js';
import type { AuthSession } from '@/types/auth';
import { createMcpToken, listMcpTokens, revokeMcpToken, type MCPTokenRecord } from '@/lib/api/mcp';
import { ApiError } from '@/lib/api/client';
import { showToast } from '@design-system/components/solidui/toast';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';

const MCP_TOKEN_LOCAL_STORAGE_KEY = 'lp_mcp_token_value';

type UseMcpTokenManagerOptions = {
  isAuthenticated: Accessor<boolean>;
  serverUrl: Accessor<string>;
  session: Accessor<AuthSession | null>;
};

type UseMcpTokenManagerResult = {
  canRevealFullSecret: Accessor<boolean>;
  createToken: () => Promise<void>;
  error: Accessor<string | null>;
  formatTokenExpiry: (expiresAt: string | null) => string;
  loading: Accessor<boolean>;
  newToken: Accessor<string | null>;
  revokeToken: (token: MCPTokenRecord) => Promise<void>;
  revokingTokenId: Accessor<string | null>;
  setShowSecretToken: (setter: boolean | ((prev: boolean) => boolean)) => boolean;
  showSecretToken: Accessor<boolean>;
  tokenEnvExample: Accessor<string>;
  tokens: Accessor<MCPTokenRecord[]>;
  visibleTokenValue: Accessor<string>;
};

export const useMcpTokenManager = (options: UseMcpTokenManagerOptions): UseMcpTokenManagerResult => {
  const [error, setError] = createSignal<string | null>(null);
  const [newToken, setNewToken] = createSignal<string | null>(null);
  const [cachedTokenValue, setCachedTokenValue] = createSignal('');
  const [showSecretToken, setShowSecretToken] = createSignal(false);
  const [revokingTokenId, setRevokingTokenId] = createSignal<string | null>(null);
  const [mutationLoading, setMutationLoading] = createSignal(false);

  const tokenSourceKey = (): string | false => {
    const session = options.session();
    if (!options.isAuthenticated() || !session) return false;
    return session.access_token;
  };

  const [tokensResource, { refetch: refetchTokens }] = createResource(
    tokenSourceKey,
    async (accessToken: string): Promise<MCPTokenRecord[]> => {
      try {
        return await listMcpTokens(accessToken);
      } catch (err) {
        showErrorWithFallback(err, 'Failed to load MCP tokens', (message) => {
          setError(message);
          showToast({
            title: 'Token metadata unavailable',
            description: message,
            variant: 'error',
          });
        });
        return [];
      }
    },
    { initialValue: [] as MCPTokenRecord[] }
  );

  const tokens = () => tokensResource.latest ?? [];
  const loading = () => tokensResource.loading || mutationLoading();

  const createToken = async () => {
    if (!options.session()) {
      const message = 'Sign in to create an MCP write token.';
      setError(message);
      showToast({
        title: 'Authentication required',
        description: message,
        variant: 'warning',
      });
      return;
    }

    setMutationLoading(true);
    setError(null);
    try {
      const accessToken = options.session()!.access_token;
      let response;
      try {
        response = await createMcpToken(accessToken);
      } catch (tokenError) {
        if (!(tokenError instanceof ApiError) || tokenError.status !== 409) {
          throw tokenError;
        }
        const detail =
          typeof tokenError.body === 'object' &&
            tokenError.body !== null &&
            'detail' in tokenError.body &&
            typeof (tokenError.body as { detail?: unknown }).detail === 'string'
            ? (tokenError.body as { detail: string }).detail
            : '';
        if (!detail.toLowerCase().includes('maximum active mcp tokens')) {
          const uniqueName = `MCP Write Token ${new Date().toISOString().replace(/[:.]/g, '-')}`;
          response = await createMcpToken(accessToken, { name: uniqueName });
        } else {
          throw tokenError;
        }
      }
      setNewToken(response.token);
      setCachedTokenValue(response.token);
      if (typeof window !== 'undefined') {
        window.localStorage.setItem(MCP_TOKEN_LOCAL_STORAGE_KEY, response.token);
      }
      await refetchTokens();
      showToast({
        title: 'Token created',
        description: 'Copy and store the token now. It is only shown once.',
        variant: 'success',
      });
    } catch (tokenError) {
      const message =
        tokenError instanceof ApiError &&
          tokenError.status === 409 &&
          typeof tokenError.body === 'object' &&
          tokenError.body !== null &&
          'detail' in tokenError.body &&
          typeof (tokenError.body as { detail?: unknown }).detail === 'string' &&
          (tokenError.body as { detail: string }).detail
            .toLowerCase()
            .includes('maximum active mcp tokens')
          ? 'Maximum active tokens reached. Existing token metadata cannot reveal the secret value. Use a previously copied token, or revoke one active token before creating a new one.'
          : tokenError instanceof Error
            ? tokenError.message
            : 'Failed to create MCP token';
      setError(message);
      showToast({
        title: 'Token creation failed',
        description: message,
        variant: 'error',
      });
    } finally {
      setMutationLoading(false);
    }
  };

  const revokeToken = async (token: MCPTokenRecord) => {
    if (!options.session()) {
      return;
    }
    setRevokingTokenId(token.id);
    try {
      await revokeMcpToken(options.session()!.access_token, token.id);
      await refetchTokens();
      showToast({
        title: 'Token revoked',
        description: `${token.name} was revoked.`,
        variant: 'success',
      });
    } catch (tokenError) {
      showErrorWithFallback(tokenError, 'Failed to revoke token', (message) => {
        showToast({
          title: 'Token revoke failed',
          description: message,
          variant: 'error',
        });
      });
    } finally {
      setRevokingTokenId(null);
    }
  };

  const resolvedTokenValue = createMemo(() => (newToken() || cachedTokenValue()).trim());
  const resolvedTokenPrefix = createMemo(() => {
    const fullToken = resolvedTokenValue();
    if (fullToken) {
      const separatorIndex = fullToken.lastIndexOf('_');
      if (separatorIndex > 0) return fullToken.slice(0, separatorIndex);
    }
    return tokens()[0]?.token_prefix?.trim() || 'lp_mcp_<token_id>';
  });
  const maskedTokenValue = createMemo(() => `${resolvedTokenPrefix()}_********`);
  const visibleTokenValue = createMemo(() => {
    const fullToken = resolvedTokenValue();
    if (showSecretToken() && fullToken) return fullToken;
    return maskedTokenValue();
  });
  const canRevealFullSecret = createMemo(() => resolvedTokenValue().length > 0);
  const tokenEnvExample = createMemo(
    () => `export LOCAL_PULSE_MCP_URL="${options.serverUrl()}"
export LOCAL_PULSE_MCP_TOKEN="${visibleTokenValue()}"`
  );

  createEffect(() => {
    if (typeof window === 'undefined') return;
    const savedToken = window.localStorage.getItem(MCP_TOKEN_LOCAL_STORAGE_KEY);
    if (savedToken && savedToken.trim().length > 0) {
      setCachedTokenValue(savedToken.trim());
    }
  });

  const formatTokenExpiry = (expiresAt: string | null): string => {
    if (!expiresAt) return 'Unknown';
    const parsed = new Date(expiresAt);
    if (Number.isNaN(parsed.getTime())) return expiresAt;
    return new Intl.DateTimeFormat(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      timeZoneName: 'short',
    }).format(parsed);
  };

  return {
    canRevealFullSecret,
    createToken,
    error,
    formatTokenExpiry,
    loading,
    newToken,
    revokeToken,
    revokingTokenId,
    setShowSecretToken,
    showSecretToken,
    tokenEnvExample,
    tokens,
    visibleTokenValue,
  };
};
