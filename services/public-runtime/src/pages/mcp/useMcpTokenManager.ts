import {
  createEffect,
  createMemo,
  createSignal,
  type Accessor,
} from "solid-js";
import type { AuthSession } from "@/types/auth";
import {
  createMcpToken,
  listMcpTokens,
  revokeMcpToken,
  type MCPTokenRecord,
} from "@/lib/api/mcp";
import { ApiError } from "@/lib/api/client";
import { showToast } from "@design-system/components/solidui/toast";
import { showErrorWithFallback } from "@/lib/toast/showErrorWithFallback";

const MCP_TOKEN_LOCAL_STORAGE_KEY = "lp_mcp_token_value";
const CLI_TOKEN_LOCAL_STORAGE_KEY = "lp_cli_token_value";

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
  setShowSecretToken: (
    setter: boolean | ((prev: boolean) => boolean),
  ) => boolean;
  showSecretToken: Accessor<boolean>;
  tokenEnvExample: Accessor<string>;
  tokens: Accessor<MCPTokenRecord[]>;
  visibleTokenValue: Accessor<string>;
};

export const useMcpTokenManager = (
  options: UseMcpTokenManagerOptions,
): UseMcpTokenManagerResult => {
  const [tokens, setTokens] = createSignal<MCPTokenRecord[]>([]);
  const [loading, setLoading] = createSignal(false);
  const [error, setError] = createSignal<string | null>(null);
  const [newToken, setNewToken] = createSignal<string | null>(null);
  const [cachedTokenValue, setCachedTokenValue] = createSignal("");
  const [showSecretToken, setShowSecretToken] = createSignal(false);
  const [revokingTokenId, setRevokingTokenId] = createSignal<string | null>(
    null,
  );

  const loadTokens = async () => {
    if (!options.isAuthenticated() || !options.session()) {
      setTokens([]);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const records = await listMcpTokens(options.session()!.access_token);
      setTokens(records);
    } catch (err) {
      showErrorWithFallback(err, "Failed to load CLI tokens", (message) => {
        setError(message);
        showToast({
          title: "CLI token metadata unavailable",
          description: message,
          variant: "error",
        });
      });
    } finally {
      setLoading(false);
    }
  };

  const createToken = async () => {
    if (!options.session()) {
      const message = "Sign in to create a Local Pulse CLI token.";
      setError(message);
      showToast({
        title: "Authentication required",
        description: message,
        variant: "warning",
      });
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const accessToken = options.session()!.access_token;
      const response = await createMcpToken(accessToken);
      setNewToken(response.token);
      setCachedTokenValue(response.token);
      if (typeof window !== "undefined") {
        window.localStorage.setItem(
          CLI_TOKEN_LOCAL_STORAGE_KEY,
          response.token,
        );
      }
      await loadTokens();
      showToast({
        title: "CLI token created",
        description: "Copy and store the token now. It is only shown once.",
        variant: "success",
      });
    } catch (tokenError) {
      const message =
        tokenError instanceof ApiError &&
        tokenError.status === 409 &&
        getApiErrorDetail(tokenError)
          .toLowerCase()
          .includes("maximum active cli tokens")
          ? "Maximum active tokens reached. Existing token metadata cannot reveal the secret value. Use a previously copied token, or revoke one active token before creating a new one."
          : tokenError instanceof Error
            ? tokenError.message
            : "Failed to create CLI token";
      setError(message);
      showToast({
        title: "CLI token creation failed",
        description: message,
        variant: "error",
      });
    } finally {
      setLoading(false);
    }
  };

  const revokeToken = async (token: MCPTokenRecord) => {
    if (!options.session()) {
      return;
    }
    setRevokingTokenId(token.id);
    try {
      await revokeMcpToken(options.session()!.access_token, token.id);
      await loadTokens();
      showToast({
        title: "CLI token revoked",
        description: `${token.name} was revoked.`,
        variant: "success",
      });
    } catch (tokenError) {
      showErrorWithFallback(
        tokenError,
        "Failed to revoke CLI token",
        (message) => {
          showToast({
            title: "CLI token revoke failed",
            description: message,
            variant: "error",
          });
        },
      );
    } finally {
      setRevokingTokenId(null);
    }
  };

  const resolvedTokenValue = createMemo(() =>
    (newToken() || cachedTokenValue()).trim(),
  );
  const resolvedTokenPrefix = createMemo(() => {
    const fullToken = resolvedTokenValue();
    if (fullToken) {
      const separatorIndex = fullToken.lastIndexOf("_");
      if (separatorIndex > 0) return fullToken.slice(0, separatorIndex);
    }
    return tokens()[0]?.token_prefix?.trim() || "lp_mcp_<token_id>";
  });
  const maskedTokenValue = createMemo(
    () => `${resolvedTokenPrefix()}_********`,
  );
  const visibleTokenValue = createMemo(() => {
    const fullToken = resolvedTokenValue();
    if (showSecretToken() && fullToken) return fullToken;
    return maskedTokenValue();
  });
  const canRevealFullSecret = createMemo(() => resolvedTokenValue().length > 0);
  const tokenEnvExample = createMemo(
    () => `export LP_API_URL="${options.serverUrl()}"
export LP_TOKEN="${visibleTokenValue()}"`,
  );

  createEffect(() => {
    void loadTokens();
  });

  createEffect(() => {
    if (typeof window === "undefined") return;
    const savedToken = migrateLegacyTokenValue(window.localStorage);
    if (savedToken && savedToken.trim().length > 0) {
      setCachedTokenValue(savedToken.trim());
    }
  });

  const formatTokenExpiry = (expiresAt: string | null): string => {
    if (!expiresAt) return "Unknown";
    const parsed = new Date(expiresAt);
    if (Number.isNaN(parsed.getTime())) return expiresAt;
    return new Intl.DateTimeFormat(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
      timeZoneName: "short",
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

function getApiErrorDetail(error: ApiError): string {
  if (
    typeof error.body === "object" &&
    error.body !== null &&
    "detail" in error.body &&
    typeof (error.body as { detail?: unknown }).detail === "string"
  ) {
    return (error.body as { detail: string }).detail;
  }
  return "";
}

function migrateLegacyTokenValue(storage: Storage): string | null {
  const cliToken = storage.getItem(CLI_TOKEN_LOCAL_STORAGE_KEY);
  if (cliToken?.trim()) {
    return cliToken.trim();
  }

  const legacyToken = storage.getItem(MCP_TOKEN_LOCAL_STORAGE_KEY);
  if (!legacyToken?.trim()) {
    return null;
  }

  const migratedToken = legacyToken.trim();
  storage.setItem(CLI_TOKEN_LOCAL_STORAGE_KEY, migratedToken);
  storage.removeItem(MCP_TOKEN_LOCAL_STORAGE_KEY);
  return migratedToken;
}
