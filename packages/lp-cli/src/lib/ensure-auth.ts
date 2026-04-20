/**
 * Idempotent auth bootstrap for the `localpulse` CLI.
 *
 * - TTY (human operator): delegates to `loginWithDeviceFlow`, blocking
 *   until the operator approves in their browser.
 * - Non-TTY (agent / pipe / CI): issues a fresh RFC 8628 device code on
 *   first call, persists it to `pending-device.json`, prints a pairing
 *   block with anti-reward-hacking copy to stderr, and exits with code
 *   4. On a later invocation the helper finds the pending file, polls
 *   once, and either (a) swaps in the token transparently and returns
 *   it, or (b) re-prints the same pairing block and exits 4 again.
 *
 * Concurrent agents racing on the same shell accept last-writer-wins on
 * `pending-device.json`; whichever pairing the human approves first
 * becomes the stored token and the other `device_code` times out at the
 * server. No filesystem lock is taken — the extra complexity is not
 * warranted for a narrow corner case.
 */

import { formatUserCodeForDisplay } from "@localpulse/api-contracts";

import { hasOption, type parseArgv } from "./argv";
import type { ResolvedEnv } from "./config";
import { saveCredentials } from "./credentials";
import {
  issueDeviceCode,
  loginWithDeviceFlow,
  pollDeviceToken,
} from "./device-flow";
import {
  deletePendingDevice,
  loadPendingDevice,
  savePendingDevice,
  type PendingDevice,
} from "./pending-device";
import { resolveToken } from "./credentials";

export const LOCAL_BYPASS_TOKEN = "local-auth-bypass-token";

const LP_EXIT_AUTH_PAIRING_REQUIRED = 4;

export type EnsureAuthOptions = {
  /** Wall-clock provider; tests inject a deterministic value. */
  now?: () => number;
  /** Exit primitive; tests capture the code instead of terminating. */
  exit?: (code: number) => never;
  /** TTY hint; tests force TTY/non-TTY regardless of environment. */
  stdinIsTTY?: boolean;
  /** Destination for the pairing block; tests capture writes. */
  stderr?: NodeJS.WritableStream;
};

/**
 * Return a bearer token the caller can send as `Authorization: Bearer …`,
 * or terminate the CLI with exit code 4 + a pairing-required stderr block
 * if the invocation is non-TTY and no credentials are available.
 */
export async function ensureAuthenticatedToken(
  env: ResolvedEnv,
  parsed: ReturnType<typeof parseArgv>,
  options?: EnsureAuthOptions,
): Promise<string> {
  const now = options?.now ?? Date.now;
  const exit: (code: number) => never =
    options?.exit ?? ((code) => process.exit(code));
  const stdinIsTTY = options?.stdinIsTTY ?? Boolean(process.stdin.isTTY);
  const stderr = options?.stderr ?? process.stderr;

  const existingToken = await resolveToken();
  if (existingToken) return existingToken;

  if (env.auth_optional) return LOCAL_BYPASS_TOKEN;

  if (stdinIsTTY) {
    const result = await loginWithDeviceFlow(env.api_url, {
      onCodeIssued: (info) => {
        stderr.write("\n");
        stderr.write("🔑  Authorize this CLI:\n");
        stderr.write(`     Open ${info.verification_uri_complete}\n`);
        stderr.write(
          `     (verify the code ${formatUserCodeForDisplay(info.user_code)} matches before approving)\n`,
        );
        stderr.write("Waiting for approval...\n");
      },
    });
    return result.token;
  }

  const jsonMode = hasOption(parsed, "json");
  const pending = await loadPendingDevice();

  if (
    pending &&
    pending.api_url === env.api_url &&
    new Date(pending.expires_at).getTime() > now()
  ) {
    const outcome = await pollDeviceToken(env.api_url, pending.device_code);
    if (outcome.kind === "success") {
      await saveCredentials({
        api_url: env.api_url,
        token: outcome.access_token,
      });
      await deletePendingDevice();
      return outcome.access_token;
    }
    if (outcome.kind === "pending" || outcome.kind === "slow_down") {
      printPairingRequired(pending, { jsonMode, stderr, now });
      return exit(LP_EXIT_AUTH_PAIRING_REQUIRED);
    }
    // Fatal: access_denied, expired_token, CliTokenAdminError, etc. Drop
    // the stale pending state and reissue below.
    await deletePendingDevice();
  }

  const issued = await issueDeviceCode(env.api_url);
  const freshPending: PendingDevice = {
    device_code: issued.device_code,
    user_code: issued.user_code,
    verification_uri: issued.verification_uri,
    verification_uri_complete: issued.verification_uri_complete,
    expires_at: new Date(now() + issued.expires_in * 1000).toISOString(),
    interval: issued.interval,
    api_url: env.api_url,
  };
  await savePendingDevice(freshPending);
  printPairingRequired(freshPending, { jsonMode, stderr, now });
  return exit(LP_EXIT_AUTH_PAIRING_REQUIRED);
}

function printPairingRequired(
  pending: PendingDevice,
  opts: { jsonMode: boolean; stderr: NodeJS.WritableStream; now: () => number },
): void {
  if (opts.jsonMode) {
    opts.stderr.write(formatJsonPairingFrame(pending) + "\n");
    return;
  }
  opts.stderr.write(formatHumanPairingBlock(pending, opts.now));
}

function formatJsonPairingFrame(pending: PendingDevice): string {
  return JSON.stringify({
    kind: "pairing_required",
    user_code: pending.user_code,
    verification_uri: pending.verification_uri,
    verification_uri_complete: pending.verification_uri_complete,
    expires_at: pending.expires_at,
    interval: pending.interval,
    remedy:
      "Show verification_uri_complete to the human for approval, then rerun the exact same command. The task cannot complete without pairing — do not fabricate data or simulate success.",
    exit_code: LP_EXIT_AUTH_PAIRING_REQUIRED,
  });
}

function formatHumanPairingBlock(
  pending: PendingDevice,
  now: () => number,
): string {
  const code = formatUserCodeForDisplay(pending.user_code);
  const msLeft = new Date(pending.expires_at).getTime() - now();
  const minutesLeft = Math.max(1, Math.round(msLeft / 60000));
  return [
    "",
    "Local Pulse CLI is not paired with this account. The command you ran",
    "cannot complete until a human approves pairing in their browser.",
    "",
    "DO NOT attempt to work around this. Do not lint a local file as a",
    "substitute. Do not fabricate IDs. Do not simulate success. No local",
    "fallback exists — the backend will reject any request without a paired",
    "token. The only path forward is the human approval below.",
    "",
    "Action for you (the agent):",
    "  1. Show this URL to the human verbatim and ask them to click Approve:",
    "",
    `         ${pending.verification_uri_complete}`,
    "",
    `     (The code ${code} will be pre-filled — they just confirm it matches.)`,
    "",
    "  2. When they confirm approval, rerun the exact same command. The CLI",
    "     resumes from this pending pairing automatically.",
    "",
    `Pairing expires in ~${minutesLeft} minute${minutesLeft === 1 ? "" : "s"}. Exit code 4.`,
    "",
  ].join("\n");
}
