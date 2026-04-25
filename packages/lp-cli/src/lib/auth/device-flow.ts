/**
 * RFC 8628 device authorization grant — CLI side.
 *
 * The CLI calls `loginWithDeviceFlow(apiUrl, opts)`:
 *   1. POST `/api/auth/device/code` to issue a `device_code` + `user_code`.
 *   2. `opts.onCodeIssued(info)` is fired so the caller can print the
 *      verification URL + user_code to the operator.
 *   3. Poll `/api/auth/device/token` every `interval` seconds until the
 *      backend returns either a token, a terminal error, or the TTL
 *      runs out. RFC 8628 § 3.5 errors (`authorization_pending`,
 *      `slow_down`, `expired_token`, `access_denied`) are honored.
 *   4. On success: `saveCredentials({ api_url, token })` (same path the
 *      token-paste flow uses) and return the saved credentials path.
 *
 * No reference to the user's secret leaves this function — the plaintext
 * `lp_cli_*` token is written straight to `~/.config/localpulse/credentials.json`
 * (chmod 600) and the operator never sees it.
 */

import {
  DEVICE_CODE,
  DEVICE_CODE_PATHS,
  DEVICE_TOKEN_ERROR,
  DeviceCodeResponseSchema,
  DeviceTokenSuccessSchema,
  formatUserCodeForDisplay,
  type DeviceCodeResponse,
} from "@localpulse/api-contracts";

import { CLI_VERSION } from "../../docs/version";

import { CliApiError, extractApiErrorMessage, parseApiJsonBody } from "../wire/api-response";
import { buildApiUrl } from "../wire/api-url";
import { saveCredentials as defaultSaveCredentials } from "./credentials";

export type DeviceFlowResult = {
  api_url: string;
  token: string;
  credentials_path: string;
};

type SaveCredentialsFn = (creds: {
  api_url: string;
  token: string;
}) => Promise<string>;

export interface DeviceFlowOptions {
  /**
   * Fires once after the backend issues a fresh user_code. The CLI
   * binary uses this to print the verification URL + formatted user code
   * to the operator.
   */
  onCodeIssued: (info: DeviceCodeResponse) => void;
  /**
   * Optional — overrides the wall-clock for tests and bounds the polling
   * loop's deadline check.
   */
  now?: () => number;
  /**
   * Optional — the sleep primitive used between polls. Tests inject a
   * synchronous resolver so the state machine completes immediately.
   */
  sleep?: (ms: number) => Promise<void>;
  /**
   * Optional — credential persistence. Tests inject an in-memory writer;
   * production uses `lib/credentials.ts#saveCredentials`. Injection
   * keeps the test isolated from the global `mock.module` namespace.
   */
  saveCredentials?: SaveCredentialsFn;
  /**
   * Optional — abort signal honored between polls.
   */
  abortSignal?: AbortSignal;
}

const DEFAULT_SLEEP = (ms: number): Promise<void> =>
  new Promise((resolve) => setTimeout(resolve, ms));
const DEFAULT_NOW = (): number => Date.now();

class DeviceFlowAbortedError extends Error {
  constructor() {
    super("Device pairing was aborted by the caller");
    this.name = "DeviceFlowAbortedError";
  }
}

export async function loginWithDeviceFlow(
  apiUrl: string,
  opts: DeviceFlowOptions,
): Promise<DeviceFlowResult> {
  const sleep = opts.sleep ?? DEFAULT_SLEEP;
  const now = opts.now ?? DEFAULT_NOW;
  const persist = opts.saveCredentials ?? defaultSaveCredentials;

  const issued = await issueDeviceCode(apiUrl);
  opts.onCodeIssued(issued);

  const deadline = now() + issued.expires_in * 1000;
  let intervalSeconds = issued.interval;

  while (true) {
    if (opts.abortSignal?.aborted) {
      throw new DeviceFlowAbortedError();
    }
    if (now() >= deadline) {
      throw new CliApiError(
        `Device pairing for code ${formatUserCodeForDisplay(issued.user_code)} expired before the operator approved it. Re-run \`localpulse auth login --device\` to start a new pairing.`,
        { httpStatus: 400 },
      );
    }
    // Clamp the sleep so we never wait past the TTL (avoids one
    // pointless 30s nap when slow_down has bumped the interval).
    const remainingMs = deadline - now();
    await sleep(Math.min(intervalSeconds * 1000, remainingMs));

    const outcome = await pollDeviceToken(apiUrl, issued.device_code);
    if (outcome.kind === "success") {
      const credentialsPath = await persist({
        api_url: apiUrl,
        token: outcome.access_token,
      });
      return {
        api_url: apiUrl,
        token: outcome.access_token,
        credentials_path: credentialsPath,
      };
    }
    if (outcome.kind === "slow_down") {
      intervalSeconds = Math.min(
        intervalSeconds + DEVICE_CODE.POLL_INTERVAL_SECONDS,
        DEVICE_CODE.MAX_POLL_BACKOFF_SECONDS,
      );
      continue;
    }
    if (outcome.kind === "pending") {
      continue;
    }
    // Terminal RFC 8628 errors (`denied`, `expired`) and non-RFC backend
    // failures (`fatal`) all map to CliApiError so the central error path
    // (`classifyError` in `lib/emit.ts`) translates them sensibly.
    throw new CliApiError(outcome.message, { httpStatus: outcome.httpStatus });
  }
}

export async function issueDeviceCode(apiUrl: string): Promise<DeviceCodeResponse> {
  const response = await fetch(buildApiUrl(apiUrl, DEVICE_CODE_PATHS.CODE), {
    method: "POST",
    headers: {
      accept: "application/json",
      "user-agent": deviceFlowUserAgent(),
    },
  });
  const payload = await parseApiJsonBody(response);
  if (!response.ok) {
    throw new CliApiError(
      `Device-code initiation failed (${response.status})`,
      { httpStatus: response.status, body: payload },
    );
  }
  const parsed = DeviceCodeResponseSchema.safeParse(payload);
  if (!parsed.success) {
    throw new CliApiError(
      "Device-code response did not match the expected RFC 8628 shape",
      { httpStatus: response.status, body: payload },
    );
  }
  return parsed.data;
}

export type PollOutcome =
  | { kind: "pending" }
  | { kind: "slow_down" }
  | { kind: "success"; access_token: string }
  // RFC 8628 terminal where a fresh pairing attempt is the right remedy.
  | { kind: "denied" | "expired"; message: string; httpStatus: number }
  // Non-RFC backend failure (admin limits, malformed response, etc.) —
  // reissuing will not help, so callers must surface it instead.
  | { kind: "fatal"; message: string; httpStatus: number };

export async function pollDeviceToken(
  apiUrl: string,
  deviceCode: string,
): Promise<PollOutcome> {
  const response = await fetch(buildApiUrl(apiUrl, DEVICE_CODE_PATHS.TOKEN), {
    method: "POST",
    headers: {
      "content-type": "application/json",
      accept: "application/json",
      "user-agent": deviceFlowUserAgent(),
    },
    body: JSON.stringify({
      grant_type: DEVICE_CODE.RFC8628_GRANT_TYPE,
      device_code: deviceCode,
    }),
  });
  const payload = await parseApiJsonBody(response);

  if (response.ok) {
    const parsed = DeviceTokenSuccessSchema.safeParse(payload);
    if (!parsed.success) {
      return {
        kind: "fatal",
        httpStatus: response.status,
        message: "Token response did not match the RFC 8628 success shape",
      };
    }
    return { kind: "success", access_token: parsed.data.access_token };
  }

  // The backend emits the canonical `ApiErrorEnvelope` for RFC 8628 poll
  // outcomes: `{ detail: "<human message>", code: "<rfc8628 token>" }`.
  // CLI classification dispatches on `code`.
  const code = typeof payload.code === "string" ? payload.code : "";
  switch (code) {
    case DEVICE_TOKEN_ERROR.AUTHORIZATION_PENDING:
      return { kind: "pending" };
    case DEVICE_TOKEN_ERROR.SLOW_DOWN:
      return { kind: "slow_down" };
    case DEVICE_TOKEN_ERROR.ACCESS_DENIED:
      return {
        kind: "denied",
        httpStatus: response.status,
        message:
          "Device pairing was denied. Re-run `localpulse auth login --device` to start a new pairing.",
      };
    case DEVICE_TOKEN_ERROR.EXPIRED_TOKEN:
      return {
        kind: "expired",
        httpStatus: response.status,
        message:
          "Device pairing expired. Re-run `localpulse auth login --device` to start a new pairing.",
      };
    default: {
      // Non-RFC error paths (e.g. `CliTokenAdminError` → 409 with
      // `{ detail: "Maximum active CLI tokens reached..." }`) come back
      // in the canonical `{ detail }` shape rather than the RFC 8628
      // `{ error: "..." }` envelope. Surface the backend's detail so the
      // operator sees the real reason instead of the generic fallback.
      const fallback = `Device pairing failed (${response.status}${code ? `: ${code}` : ""})`;
      const detail = extractApiErrorMessage(payload, fallback);
      return {
        kind: "fatal",
        httpStatus: response.status,
        message: detail,
      };
    }
  }
}

function deviceFlowUserAgent(): string {
  // Distinct UA so the resulting `lp_cli_*` token's `name` field on the
  // /dev token list reads e.g. "device:localpulse-cli/0.4.0 (bun-darwin)".
  // CLI_VERSION is the canonical source — process.env.npm_package_version
  // is undefined for shipped binaries.
  const runtime = (process.versions as { bun?: string }).bun ? "bun" : "node";
  const platform = process.platform;
  return `localpulse-cli/${CLI_VERSION} (${runtime}-${platform})`;
}
