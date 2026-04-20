/**
 * `/dev?user_code=ABCD-EFGH` approval card.
 *
 * Lives at the top of the DevDocs page. Renders nothing when no
 * `user_code` query param is present. When present:
 *
 *   - Unauthenticated → "Sign in to authorize CLI: ABCD-EFGH" + sign-in
 *     button. After Hanko sign-in fires `'SIGNED_IN'`, the card re-renders
 *     in the authenticated state.
 *   - Authenticated → big user_code + "Approve" button.
 *   - Approved → "✓ Return to your terminal" + clears the query param so
 *     a refresh doesn't re-prompt.
 *
 * Backend wire is `approveDeviceCode` (POST /api/auth/device/approve)
 * — see `lib/api/deviceAuth.ts`. The CLI's polling loop picks up the
 * approved row on its next tick and mints the `lp_cli_*` token; the SPA
 * never touches the token.
 */

import { createMemo, createSignal, Show } from "solid-js";
import { useSearchParams } from "@solidjs/router";

import {
  formatUserCodeForDisplay,
  normalizeUserCode,
  DEVICE_CODE,
} from "@localpulse/api-contracts";

import { Button } from "@/design-system/primitives/Button";
import { ApiError } from "@/lib/api/client";
import { approveDeviceCode } from "@/lib/api/deviceAuth";
import { signIn, useAuth } from "@/stores/auth";

type ApprovalState =
  | { kind: "idle" }
  | { kind: "approving" }
  | { kind: "approved" }
  | { kind: "error"; message: string };

export function DeviceApprovalCard(): ReturnType<typeof Show> {
  const [searchParams, setSearchParams] = useSearchParams<{ user_code?: string }>();
  const { session, isAuthenticated } = useAuth();

  const userCode = createMemo<string | null>(() => {
    const raw = searchParams.user_code;
    if (!raw) return null;
    const normalized = normalizeUserCode(raw);
    if (normalized.length !== DEVICE_CODE.USER_CODE_LENGTH) return null;
    return normalized;
  });

  const [state, setState] = createSignal<ApprovalState>({ kind: "idle" });

  const handleApprove = async () => {
    const code = userCode();
    const accessToken = session()?.access_token;
    if (!code || !accessToken) return;
    setState({ kind: "approving" });
    try {
      await approveDeviceCode(code, accessToken);
      setState({ kind: "approved" });
      // Clear the query param so a page refresh doesn't re-prompt.
      setSearchParams({ user_code: undefined }, { replace: true });
    } catch (err) {
      setState({
        kind: "error",
        message: errorMessage(err),
      });
    }
  };

  return (
    <Show when={userCode() !== null}>
      <section
        aria-label="CLI device pairing approval"
        data-testid="device-approval-card"
        style={{
          margin: "0 0 var(--space-4) 0",
          padding: "var(--space-4)",
          border: "1px solid var(--color-border)",
          "border-radius": "var(--radius-md)",
          background: "var(--color-bg-secondary)",
        }}
      >
        <header style={{ "margin-bottom": "var(--space-3)" }}>
          <h2 style={{ margin: 0, "font-size": "var(--text-lg)" }}>
            Authorize CLI device pairing
          </h2>
          <p style={{ margin: "var(--space-1) 0 0 0", color: "var(--color-fg-tertiary)" }}>
            Confirm that this code matches the one printed by your CLI.
          </p>
        </header>

        <div
          data-testid="device-approval-user-code"
          style={{
            "font-family": "var(--font-mono)",
            "font-size": "var(--text-2xl)",
            "letter-spacing": "0.1em",
            padding: "var(--space-3)",
            background: "var(--color-bg-primary)",
            "border-radius": "var(--radius-md)",
            "text-align": "center",
            "margin-bottom": "var(--space-3)",
          }}
        >
          {formatUserCodeForDisplay(userCode()!)}
        </div>

        <Show
          when={isAuthenticated()}
          fallback={
            <div>
              <p style={{ margin: "0 0 var(--space-2) 0" }}>
                Sign in to confirm this CLI pairing on your account.
              </p>
              <Button
                onClick={() => signIn()}
                data-testid="device-approval-signin"
              >
                Sign in
              </Button>
            </div>
          }
        >
          <Show
            when={state().kind !== "approved"}
            fallback={
              <p
                role="status"
                data-testid="device-approval-success"
                style={{ margin: 0, color: "var(--color-action-primary)" }}
              >
                ✓ Approved. Return to your terminal — the CLI will pick up
                the token within ~5 seconds.
              </p>
            }
          >
            <div style={{ display: "flex", gap: "var(--space-2)", "align-items": "center" }}>
              <Button
                onClick={handleApprove}
                disabled={state().kind === "approving"}
                data-testid="device-approval-approve"
              >
                {state().kind === "approving" ? "Approving…" : "Approve"}
              </Button>
              <Show when={state().kind === "error"}>
                <span
                  role="alert"
                  data-testid="device-approval-error"
                  style={{ color: "var(--color-action-primary)" }}
                >
                  {(state() as { kind: "error"; message: string }).message}
                </span>
              </Show>
            </div>
          </Show>
        </Show>
      </section>
    </Show>
  );
}

function errorMessage(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 404) {
      return "This pairing code is no longer pending — it may have expired or already been approved.";
    }
    if (err.status === 401 || err.status === 403) {
      return "Sign-in required. Please sign in again.";
    }
    return err.message || "Failed to approve pairing.";
  }
  return err instanceof Error ? err.message : "Failed to approve pairing.";
}
