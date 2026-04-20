/**
 * `/dev?user_code=ABCD-EFGH` approval card.
 *
 * Lives at the top of the DevDocs page. Renders nothing when no
 * `user_code` query param is present. When present:
 *
 *   - Unauthenticated → "Sign in to authorize CLI: ABCD-EFGH" + sign-in
 *     button. Clicking it opens the canonical `AuthModal` so the Hanko
 *     `<hanko-auth />` UI can run — the provider `signIn()` hook is a
 *     no-op, so we drive the modal directly. After sign-in, the card
 *     re-renders in the authenticated state.
 *   - Authenticated → big user_code + "Approve" button.
 *   - Approved → "✓ Return to your terminal". We clear the query param
 *     so a refresh doesn't re-prompt, but the card stays mounted via
 *     the `state === 'approved'` branch so the operator actually sees
 *     the confirmation instead of the card vanishing mid-frame.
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

import AuthModal from "@/components/AuthModal";
import { Button } from "@/design-system/primitives/Button";
import { ApiError } from "@/lib/api/client";
import { approveDeviceCode } from "@/lib/api/deviceAuth";
import { useAuth } from "@/stores/auth";

type ApprovalState =
  | { kind: "idle" }
  | { kind: "approving" }
  | { kind: "approved" }
  | { kind: "error"; message: string };

export function DeviceApprovalCard() {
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
  const [authModalOpen, setAuthModalOpen] = createSignal(false);

  // Keep the card mounted through the "approved" state even after we
  // clear the URL param, otherwise the outer gate on `userCode()` would
  // unmount the success message in the same tick.
  const shouldRender = (): boolean =>
    userCode() !== null || state().kind === "approved";

  const handleApprove = async () => {
    const code = userCode();
    const accessToken = session()?.access_token;
    if (!code || !accessToken) return;
    setState({ kind: "approving" });
    try {
      await approveDeviceCode(code, accessToken);
      setState({ kind: "approved" });
      // Clear the query param so a page refresh doesn't re-prompt. The
      // `shouldRender` gate keeps the card visible via the approved state.
      setSearchParams({ user_code: undefined }, { replace: true });
    } catch (err) {
      setState({
        kind: "error",
        message: errorMessage(err),
      });
    }
  };

  return (
    <Show when={shouldRender()}>
      <section
        class="device-approval-card"
        aria-label="CLI device pairing approval"
        data-testid="device-approval-card"
      >
        <header class="device-approval-card__header">
          <h2 class="device-approval-card__title">Authorize CLI device pairing</h2>
          <p class="device-approval-card__subtitle">
            Confirm that this code matches the one printed by your CLI.
          </p>
        </header>

        <Show when={state().kind === "approved"} fallback={
          <>
            <div
              class="device-approval-card__user-code"
              data-testid="device-approval-user-code"
            >
              {formatUserCodeForDisplay(userCode()!)}
            </div>

            <Show
              when={isAuthenticated()}
              fallback={
                <div>
                  <p class="device-approval-card__signin">
                    Sign in to confirm this CLI pairing on your account.
                  </p>
                  <Button
                    onClick={() => setAuthModalOpen(true)}
                    data-testid="device-approval-signin"
                  >
                    Sign in
                  </Button>
                  <AuthModal
                    open={authModalOpen()}
                    onOpenChange={setAuthModalOpen}
                    titleSuffix="to approve CLI device pairing"
                  />
                </div>
              }
            >
              <div class="device-approval-card__row">
                <Button
                  onClick={handleApprove}
                  disabled={state().kind === "approving"}
                  data-testid="device-approval-approve"
                >
                  {state().kind === "approving" ? "Approving…" : "Approve"}
                </Button>
                <Show when={state().kind === "error"}>
                  <span
                    class="device-approval-card__error"
                    role="alert"
                    data-testid="device-approval-error"
                  >
                    {(state() as { kind: "error"; message: string }).message}
                  </span>
                </Show>
              </div>
            </Show>
          </>
        }>
          <p
            class="device-approval-card__success"
            role="status"
            data-testid="device-approval-success"
          >
            ✓ Approved. Return to your terminal — the CLI will pick up the
            token within ~5 seconds.
          </p>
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
