/**
 * CLI token lifecycle + metadata formatting hook. Backs the token setup
 * modal on the `/dev` page. Consumer: `../DevDocs.tsx`.
 *
 * Hook contract: caller owns auth state (`isAuthenticated`, `session`) and
 * the API base URL; this hook owns token list/create/revoke, secret
 * visibility, and local-storage caching of the last plaintext token.
 */

import {
  createEffect,
  createSignal,
  type Accessor,
} from "solid-js";
import type { AuthSession, AuthUser } from "@localpulse/api-contracts";
import {
  createCliToken,
  listCliTokens,
  revokeCliToken,
  type CliTokenRecord,
} from "@/lib/api/mcp";
import { ApiError } from "@/lib/api/client";
import { showToast } from "@/design-system/primitives/Toast";
import { showErrorWithFallback } from "@/lib/toast/showErrorWithFallback";

type UseMcpTokenManagerOptions = {
  isAuthenticated: Accessor<boolean>;
  session: Accessor<AuthSession | null>;
  user: Accessor<AuthUser | null>;
};

type UseMcpTokenManagerResult = {
  createToken: () => Promise<void>;
  error: Accessor<string | null>;
  formatTokenExpiry: (expiresAt: string | null) => string;
  loading: Accessor<boolean>;
  newToken: Accessor<string | null>;
  revokeToken: (token: CliTokenRecord) => Promise<void>;
  revokingTokenId: Accessor<string | null>;
  tokens: Accessor<CliTokenRecord[]>;
};

export const useCliTokenManager = (
  options: UseMcpTokenManagerOptions,
): UseMcpTokenManagerResult => {
  const [tokens, setTokens] = createSignal<CliTokenRecord[]>([]);
  const [loading, setLoading] = createSignal(false);
  const [error, setError] = createSignal<string | null>(null);
  const [newToken, setNewToken] = createSignal<string | null>(null);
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
      const records = await listCliTokens(options.session()!.access_token);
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
      const response = await createCliToken(accessToken);
      setNewToken(response.token);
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

  const revokeToken = async (token: CliTokenRecord) => {
    if (!options.session()) {
      return;
    }
    setRevokingTokenId(token.id);
    try {
      await revokeCliToken(options.session()!.access_token, token.id);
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

  createEffect(() => {
    void loadTokens();
  });

  // Clear the just-minted plaintext and any cached token metadata when
  // the signed-in identity changes (sign-out, or sign-in-as-a-different-
  // user on a shared browser tab). Otherwise `newToken` — and the
  // fallback panel that renders it — can survive into a different
  // user's session, exposing user A's secret to user B.
  let lastUserId: string | null | undefined;
  createEffect(() => {
    const currentUserId = options.user()?.id ?? null;
    if (lastUserId !== undefined && lastUserId !== currentUserId) {
      setNewToken(null);
      setTokens([]);
    }
    lastUserId = currentUserId;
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
    createToken,
    error,
    formatTokenExpiry,
    loading,
    newToken,
    revokeToken,
    revokingTokenId,
    tokens,
  };
};

function getApiErrorDetail(error: ApiError): string {
  if (typeof error.body === "string" || !error.body) return "";
  const detail = error.body.detail;
  if (typeof detail === "string") return detail;
  // Structured `{code, details?}` detail — surface the code as the
  // user-facing string fallback.
  if (detail && typeof detail === "object" && "code" in detail) {
    return detail.code;
  }
  return "";
}
