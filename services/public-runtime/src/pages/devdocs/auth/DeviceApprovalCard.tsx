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

import { createEffect, createMemo, createSignal, Show } from "solid-js";
import { useSearchParams } from "@solidjs/router";

import {
  formatUserCodeForDisplay,
  normalizeUserCode,
  DEVICE_CODE,
} from "@localpulse/api-contracts";

import AuthPanel from "@/components/AuthPanel";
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

  // Swap back to the approval view after Hanko completes sign-in so the
  // operator lands directly on the Approve button without having to
  // re-open anything.
  createEffect(() => {
    if (authEvent() === "SIGNED_IN") {
      setModalView("approval");
    }
  });

  // A fresh `?user_code=...` means a new pairing attempt — reset any
  // carry-over state from a previous pairing so the modal renders the
  // approval form for the new code:
  //   - `manuallyClosed`: so a second landing after a previous dismissal
  //     re-opens the modal.
  //   - `state`: a lingering `{ kind: "approved" }` would keep the "✓
  //     Approved" header showing and hide the code pill + Approve button;
  //     a lingering `{ kind: "error" }` would pin a stale error message
  //     onto the new pairing. Forcing `idle` clears both.
  //   - `modalView`: if the operator opened the sign-in panel but
  //     dismissed the modal before completing auth, `modalView` stays
  //     `"sign-in"`. Without this reset, the next landing renders the
  //     AuthPanel immediately and the operator never sees the new code
  //     to eyeball against their CLI terminal.
  createEffect(() => {
    if (userCode() !== null) {
      setManuallyClosed(false);
      setState({ kind: "idle" });
      setModalView("approval");
    }
  });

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
      // Drop the query param so a refresh doesn't re-prompt; the
      // approved state keeps the modal mounted so the user still sees
      // the confirmation.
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
        <FlatCode value={props.userCode()!} />
      </Show>

      <Show when={props.state().kind !== "approved"}>
        <Show
          when={props.isAuthenticated()}
          fallback={
            <div class="device-approval-modal__actions">
              <button
                type="button"
                class="mcp-token-cta"
                onClick={props.onOpenSignIn}
                data-testid="device-approval-signin"
              >
                Sign in to authorize
              </button>
            </div>
          }
        >
          <div class="device-approval-modal__actions">
            <button
              type="button"
              class="mcp-token-cta"
              onClick={props.onApprove}
              disabled={props.state().kind === "approving"}
              data-testid="device-approval-approve"
            >
              {props.state().kind === "approving" ? "Approving…" : "Approve pairing"}
            </button>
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
 * The code is meant to be eyeballed against the CLI's printout rather
 * than typed, so we use a single wide-tracked mono pill instead of
 * per-character slot boxes.
 */
function FlatCode(props: { value: string }) {
  const display = createMemo(() =>
    formatUserCodeForDisplay(props.value).replace("-", " - "),
  );
  return (
    <div
      class="device-approval-modal__code-flat"
      data-testid="device-approval-user-code"
      aria-label={`Device pairing code ${props.value.split("").join(" ")}`}
    >
      {display()}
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
