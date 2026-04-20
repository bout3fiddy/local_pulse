// TTY: delegate to the blocking `loginWithDeviceFlow`. Non-TTY: split
// pairing across invocations — issue a code + persist it + exit 4 on
// first call, poll and either swap the token in or re-print the URL on
// rerun.

import { DEVICE_CODE, formatUserCodeForDisplay } from "@localpulse/api-contracts";

import { EXIT } from "../docs/flags";
import { CliApiError } from "./api-response";
import { hasOption, type parseArgv } from "./argv";
import type { ResolvedEnv } from "./config";
import { resolveToken, saveCredentials } from "./credentials";
import {
  issueDeviceCode,
  loginWithDeviceFlow,
  pollDeviceToken,
} from "./device-flow";
import { emitError } from "./emit";
import {
  deletePendingDevice,
  loadPendingDevice,
  savePendingDevice,
  type PendingDevice,
} from "./pending-device";

export const LOCAL_BYPASS_TOKEN = "local-auth-bypass-token";

export type EnsureAuthOptions = {
  now?: () => number;
  exit?: (code: number) => never;
  stdinIsTTY?: boolean;
  stdout?: NodeJS.WritableStream;
  stderr?: NodeJS.WritableStream;
};

export async function ensureAuthenticatedToken(
  env: ResolvedEnv,
  parsed: ReturnType<typeof parseArgv>,
  options?: EnsureAuthOptions,
): Promise<string> {
  const existingToken = await resolveToken();
  if (existingToken) return existingToken;
  if (env.auth_optional) return LOCAL_BYPASS_TOKEN;

  const now = options?.now ?? Date.now;
  const exit: (code: number) => never =
    options?.exit ?? ((code) => process.exit(code));
  const stdinIsTTY = options?.stdinIsTTY ?? Boolean(process.stdin.isTTY);
  const stdout = options?.stdout ?? process.stdout;
  const stderr = options?.stderr ?? process.stderr;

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
    if (outcome.kind === "pending") {
      printPairingRequired(pending, { jsonMode, stdout, stderr, now });
      return exit(EXIT.pairing);
    }
    if (outcome.kind === "slow_down") {
      // RFC 8628 § 3.5: bump the poll interval and persist it so the
      // agent's next rerun honors the server's backoff request.
      const bumped: PendingDevice = {
        ...pending,
        interval: Math.min(
          pending.interval + DEVICE_CODE.POLL_INTERVAL_SECONDS,
          DEVICE_CODE.MAX_POLL_BACKOFF_SECONDS,
        ),
      };
      await savePendingDevice(bumped);
      printPairingRequired(bumped, { jsonMode, stdout, stderr, now });
      return exit(EXIT.pairing);
    }
    if (outcome.kind === "denied" || outcome.kind === "expired") {
      // RFC 8628 terminal: drop the stale pending state and reissue a
      // fresh pairing below.
      await deletePendingDevice();
    } else {
      // Non-RFC backend failure (admin token limits, malformed response,
      // etc.). Reissuing would loop the operator through another approve
      // that the backend will reject the same way — surface the message
      // instead of silently reissuing.
      throw new CliApiError(outcome.message, { httpStatus: outcome.httpStatus });
    }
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
  printPairingRequired(freshPending, { jsonMode, stdout, stderr, now });
  return exit(EXIT.pairing);
}

const PAIRING_MESSAGE =
  "Local Pulse CLI is not paired with this account. A human must approve pairing in their browser before this command can complete.";

const PAIRING_REMEDY =
  "Show verification_uri_complete to the human for approval, then rerun the exact same command. The task cannot complete without pairing — do not fabricate data or simulate success.";

function printPairingRequired(
  pending: PendingDevice,
  opts: {
    jsonMode: boolean;
    stdout: NodeJS.WritableStream;
    stderr: NodeJS.WritableStream;
    now: () => number;
  },
): void {
  if (opts.jsonMode) {
    emitError(
      {
        ok: false,
        kind: "pairing_required",
        message: PAIRING_MESSAGE,
        remedy: PAIRING_REMEDY,
        exit_code: EXIT.pairing,
        user_code: pending.user_code,
        verification_uri: pending.verification_uri,
        verification_uri_complete: pending.verification_uri_complete,
        expires_at: pending.expires_at,
        interval: pending.interval,
      },
      { jsonOutput: true, stdout: opts.stdout, stderr: opts.stderr },
    );
    return;
  }
  opts.stderr.write(formatHumanPairingBlock(pending, opts.now));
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
