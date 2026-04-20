/**
 * `/dev?user_code=ABCD-EFGH` approval modal.
 *
 * Auto-opens when the operator lands on `/dev` with a `user_code` query
 * param from the CLI's `localpulse auth login --device` prompt. Mounts
 * inside the canonical `ModalShell` so the pairing flow gets the same
 * scroll-lock / focus-trap / mobile-sheet behavior as the auth and
 * onboarding modals, and the rendering doesn't hijack the DevDocs page.
 *
 * States:
 *   - Unauthenticated → segmented code display + "Sign in" CTA that
 *     swaps the modal content for the canonical Hanko `<hanko-auth />`
 *     panel. After Hanko fires `SIGNED_IN` the modal re-renders in the
 *     authenticated state without reloading.
 *   - Authenticated → segmented code + "Approve" button.
 *   - Approved → ✓ confirmation; we clear the query param so a refresh
 *     doesn't re-prompt, and the modal stays mounted via the
 *     `state === 'approved'` branch until the operator dismisses it.
 *
 * Backend wire is `approveDeviceCode` (POST /api/auth/device/approve)
 * — see `lib/api/deviceAuth.ts`. The CLI's polling loop picks up the
 * approved row on its next tick and mints the `lp_cli_*` token; the
 * SPA never touches the token.
 */

import { createMemo, createSignal, Show, For } from "solid-js";
import { useSearchParams } from "@solidjs/router";

import {
  formatUserCodeForDisplay,
  normalizeUserCode,
  DEVICE_CODE,
} from "@localpulse/api-contracts";

import AuthPanel from "@/components/AuthPanel";
import { Button } from "@/design-system/primitives/Button";
import ModalShell from "@/design-system/primitives/ModalShell";
import { buildModalSurfaceClass } from "@/design-system/primitives/modalPrimitives";
import { ApiError } from "@/lib/api/client";
import { approveDeviceCode } from "@/lib/api/deviceAuth";
import { useAuth } from "@/stores/auth";

type ApprovalState =
  | { kind: "idle" }
  | { kind: "approving" }
  | { kind: "approved" }
  | { kind: "error"; message: string };

type ModalView = "approval" | "sign-in";

export function DeviceApprovalCard() {
  const [searchParams, setSearchParams] = useSearchParams<{ user_code?: string }>();
  const { session, isAuthenticated, authEvent } = useAuth();

  const userCode = createMemo<string | null>(() => {
    const raw = searchParams.user_code;
    if (!raw) return null;
    const normalized = normalizeUserCode(raw);
    if (normalized.length !== DEVICE_CODE.USER_CODE_LENGTH) return null;
    return normalized;
  });

  const [state, setState] = createSignal<ApprovalState>({ kind: "idle" });
  const [modalView, setModalView] = createSignal<ModalView>("approval");
  const [manuallyClosed, setManuallyClosed] = createSignal(false);

  // Auto-swap back to the approval view the moment Hanko fires SIGNED_IN.
  // `SIGNED_IN` is only set once per session, so this fires cleanly after
  // a completed passkey sign-in without bouncing back on re-renders.
  createMemo(() => {
    if (authEvent() === "SIGNED_IN") {
      setModalView("approval");
    }
  });

  // Modal is open whenever there's a live pairing in the URL (or we just
  // finished approving one), unless the operator explicitly dismissed
  // the confirmation via the overlay close.
  const open = createMemo<boolean>(() => {
    if (manuallyClosed()) return false;
    return userCode() !== null || state().kind === "approved";
  });

  const contentClass = () =>
    buildModalSurfaceClass({
      size: "md",
      mobileSheet: true,
      scrollable: false,
    });

  const onOpenChange = (next: boolean) => {
    if (!next) {
      setManuallyClosed(true);
      // Clear the URL param on close so the modal doesn't re-open from
      // the same landing URL on refresh.
      setSearchParams({ user_code: undefined }, { replace: true });
    }
  };

  const handleApprove = async () => {
    const code = userCode();
    const accessToken = session()?.access_token;
    if (!code || !accessToken) return;
    setState({ kind: "approving" });
    try {
      await approveDeviceCode(code, accessToken);
      setState({ kind: "approved" });
      // Clear the query param so a page refresh doesn't re-prompt. The
      // `open` memo keeps the modal visible via the approved state.
      setSearchParams({ user_code: undefined }, { replace: true });
    } catch (err) {
      setState({
        kind: "error",
        message: errorMessage(err),
      });
    }
  };

  return (
    <ModalShell
      open={open()}
      onOpenChange={onOpenChange}
      contentClass={contentClass()}
    >
      <div class="modal-sheet-handle" aria-hidden="true" />
      <div class="device-approval-modal" data-testid="device-approval-card">
        <Show when={modalView() === "sign-in" && !isAuthenticated()} fallback={
          <ApprovalBody
            userCode={userCode}
            state={state}
            isAuthenticated={isAuthenticated}
            onApprove={handleApprove}
            onOpenSignIn={() => setModalView("sign-in")}
          />
        }>
          <div class="device-approval-modal__signin-wrap">
            <header class="device-approval-modal__header">
              <h2 class="device-approval-modal__title">Sign in to authorize CLI</h2>
              <p class="device-approval-modal__subtitle">
                We'll bring you back to the pairing step right after.
              </p>
            </header>
            <AuthPanel />
          </div>
        </Show>
      </div>
    </ModalShell>
  );
}

interface ApprovalBodyProps {
  userCode: () => string | null;
  state: () => ApprovalState;
  isAuthenticated: () => boolean;
  onApprove: () => void;
  onOpenSignIn: () => void;
}

function ApprovalBody(props: ApprovalBodyProps) {
  return (
    <>
      <header class="device-approval-modal__header">
        <Show when={props.state().kind === "approved"} fallback={
          <>
            <h2 class="device-approval-modal__title">Authorize CLI device pairing</h2>
            <p class="device-approval-modal__subtitle">
              Confirm that this code matches the one printed by your CLI.
            </p>
          </>
        }>
          <h2 class="device-approval-modal__title" data-testid="device-approval-success">
            ✓ Approved
          </h2>
          <p class="device-approval-modal__subtitle">
            Return to your terminal — the CLI will pick up the token within ~5 seconds.
          </p>
        </Show>
      </header>

      <Show when={props.state().kind !== "approved" && props.userCode() !== null}>
        <SegmentedCode value={props.userCode()!} />
      </Show>

      <Show when={props.state().kind !== "approved"}>
        <Show
          when={props.isAuthenticated()}
          fallback={
            <div class="device-approval-modal__actions">
              <Button
                onClick={props.onOpenSignIn}
                data-testid="device-approval-signin"
              >
                Sign in to authorize
              </Button>
            </div>
          }
        >
          <div class="device-approval-modal__actions">
            <Button
              onClick={props.onApprove}
              disabled={props.state().kind === "approving"}
              data-testid="device-approval-approve"
            >
              {props.state().kind === "approving" ? "Approving…" : "Approve pairing"}
            </Button>
            <Show when={props.state().kind === "error"}>
              <span
                class="device-approval-modal__error"
                role="alert"
                data-testid="device-approval-error"
              >
                {(props.state() as { kind: "error"; message: string }).message}
              </span>
            </Show>
          </div>
        </Show>
      </Show>
    </>
  );
}

/**
 * Render the 8-char user_code as two 4-char segment rows, styled like
 * the Hanko passcode input (mono glyphs, underscore border, action-
 * primary tint) so the pairing surface feels native to the auth flow.
 */
function SegmentedCode(props: { value: string }) {
  const groups = createMemo(() => {
    const formatted = formatUserCodeForDisplay(props.value);
    return formatted.split("-");
  });
  return (
    <div
      class="device-approval-modal__code"
      data-testid="device-approval-user-code"
      aria-label={`Device pairing code ${props.value.split("").join(" ")}`}
    >
      <For each={groups()}>
        {(group, groupIdx) => (
          <>
            <Show when={groupIdx() > 0}>
              <span class="device-approval-modal__code-separator" aria-hidden="true">-</span>
            </Show>
            <div class="device-approval-modal__code-group">
              <For each={group.split("")}>
                {(char) => (
                  <span class="device-approval-modal__code-slot">{char}</span>
                )}
              </For>
            </div>
          </>
        )}
      </For>
    </div>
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
