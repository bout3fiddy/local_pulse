/**
 * RFC 8628 device authorization grant — three routes powering
 * `localpulse auth login --device`.
 *
 *   POST /api/auth/device/code     — public; CLI initiates a pairing.
 *   POST /api/auth/device/token    — public; CLI polls until approved.
 *   POST /api/auth/device/approve  — Hanko JWT; SPA records human approval.
 *
 * All wire constants (paths, grant_type, response shapes) come from
 * `@localpulse/api-contracts`. Token minting at claim time goes through
 * the existing `services/cli/tokens.ts#createCliTokenForUser` so behavior
 * matches the button-mint flow on `/dev`.
 */

import type { Context, Hono } from "hono";

import {
  DEVICE_CODE,
  DEVICE_CODE_PATHS,
  DEVICE_TOKEN_ERROR,
  DeviceApproveRequestSchema,
  DeviceTokenRequestSchema,
  normalizeUserCode,
  type DeviceCodeResponse,
  type DeviceTokenSuccess,
} from "@localpulse/api-contracts";

import type { AppEnv } from "../app/createApp";
import { getSettings } from "../config/env";
import { getPool } from "../db/pool";
import { authRequired, requireJwtUser } from "../middleware/auth";
import { validateBody } from "../middleware/validate";
import { toAbsoluteUrl } from "../services/seo/url";
import {
  approveDeviceCode,
  DeviceCodeError,
  issueDeviceCode,
  pollDeviceToken,
  type CreateCliTokenFn,
} from "../services/auth/device-code";
import { CliTokenAdminError } from "../services/cli/tokens";
import { codedError, simpleError } from "../shared/error-responses";

/**
 * Human-readable detail strings for each RFC 8628 poll outcome. The
 * machine-readable token stays on `code`; `detail` is the message the
 * CLI falls back to when it cannot classify the `code`.
 */
const DEVICE_TOKEN_ERROR_DETAIL: Record<string, string> = {
  [DEVICE_TOKEN_ERROR.AUTHORIZATION_PENDING]:
    "Device pairing is pending operator approval — keep polling `/api/auth/device/token` per RFC 8628 (interval is in the original `device/code` response).",
  [DEVICE_TOKEN_ERROR.SLOW_DOWN]:
    "Polling too frequently — back off and retry after the interval bumps in the original `device/code` response (per RFC 8628).",
  [DEVICE_TOKEN_ERROR.ACCESS_DENIED]:
    "Device pairing was denied by the operator. Start a new pairing with `localpulse auth login --device`.",
  [DEVICE_TOKEN_ERROR.EXPIRED_TOKEN]:
    "Device pairing has expired (took longer than the issuance window). Start a new pairing with `localpulse auth login --device`.",
};

function deviceTokenError(code: string): ReturnType<typeof codedError> {
  const detail =
    DEVICE_TOKEN_ERROR_DETAIL[code] ??
    "Device pairing failed. Start a new pairing with `localpulse auth login --device`.";
  return codedError(detail, code);
}

function clientUserAgent(c: Context<AppEnv>): string | null {
  const ua = c.req.header("user-agent");
  return ua && ua.trim() ? ua.trim() : null;
}

export interface DeviceAuthRoutesOptions {
  /** Override the CLI-token minter (tests inject a stub). */
  readonly createCliToken?: CreateCliTokenFn;
}

export function registerDeviceAuthRoutes(
  app: Hono<AppEnv>,
  options: DeviceAuthRoutesOptions = {},
): void {
  // ─── POST /api/auth/device/code ───────────────────────────────────────
  app.post(DEVICE_CODE_PATHS.CODE, async (c) => {
    try {
      const issued = await issueDeviceCode(getPool(), {
        clientUserAgent: clientUserAgent(c),
      });
      const siteUrl = getSettings().services.siteUrl;
      const verificationUri = toAbsoluteUrl("/dev", siteUrl);
      const verificationUriComplete = toAbsoluteUrl(
        `/dev?user_code=${encodeURIComponent(issued.user_code)}`,
        siteUrl,
      );
      const body: DeviceCodeResponse = {
        device_code: issued.device_code,
        user_code: issued.user_code,
        verification_uri: verificationUri,
        verification_uri_complete: verificationUriComplete,
        expires_in: issued.expires_in,
        interval: issued.interval,
      };
      return c.json(body, 200);
    } catch (err) {
      return errorResponse(c, err);
    }
  });

  // ─── POST /api/auth/device/token ──────────────────────────────────────
  app.post(
    DEVICE_CODE_PATHS.TOKEN,
    validateBody(DeviceTokenRequestSchema),
    async (c) => {
      const body = c.get("validatedBody") as { device_code: string };
      try {
        const outcome = await pollDeviceToken(getPool(), body.device_code, {
          createCliToken: options.createCliToken,
        });
        switch (outcome.kind) {
          case "pending":
            return c.json(
              deviceTokenError(DEVICE_TOKEN_ERROR.AUTHORIZATION_PENDING),
              400,
            );
          case "slow_down":
            return c.json(
              deviceTokenError(DEVICE_TOKEN_ERROR.SLOW_DOWN),
              400,
            );
          case "denied":
            return c.json(
              deviceTokenError(DEVICE_TOKEN_ERROR.ACCESS_DENIED),
              400,
            );
          case "expired":
            return c.json(
              deviceTokenError(DEVICE_TOKEN_ERROR.EXPIRED_TOKEN),
              400,
            );
          case "success": {
            const success: DeviceTokenSuccess = {
              access_token: outcome.access_token,
              token_type: "bearer",
              scope: outcome.scope,
            };
            return c.json(success, 200);
          }
        }
      } catch (err) {
        return errorResponse(c, err);
      }
    },
  );

  // ─── POST /api/auth/device/approve ────────────────────────────────────
  app.post(
    DEVICE_CODE_PATHS.APPROVE,
    authRequired(),
    validateBody(DeviceApproveRequestSchema),
    async (c) => {
      const userOrResponse = requireJwtUser(c);
      if (userOrResponse instanceof Response) return userOrResponse;
      const user = userOrResponse;
      const body = c.get("validatedBody") as { user_code: string };
      const normalized = normalizeUserCode(body.user_code);
      if (normalized.length !== DEVICE_CODE.USER_CODE_LENGTH) {
        return c.json(
          simpleError(
            `\`user_code\` must be ${DEVICE_CODE.USER_CODE_LENGTH} characters after stripping dashes (got ${normalized.length}). Re-enter the code shown by the CLI.`,
          ),
          422,
        );
      }
      try {
        const result = await approveDeviceCode(getPool(), {
          userCode: normalized,
          userId: user.internalUserId,
        });
        return c.json({ ok: true as const, user_code: result.user_code }, 200);
      } catch (err) {
        return errorResponse(c, err);
      }
    },
  );
}

function errorResponse(c: Context<AppEnv>, err: unknown): Response {
  if (err instanceof DeviceCodeError) {
    return c.json(simpleError(err.message), err.status as 400);
  }
  // `pollDeviceToken` mints through `createCliTokenForUser`, which raises
  // `CliTokenAdminError` for caller-visible failures (unknown user, token
  // quota hit). Surface those with the same status + message instead of
  // collapsing them into an opaque 500.
  if (err instanceof CliTokenAdminError) {
    return c.json(simpleError(err.message), err.status as 400);
  }
  console.error("Unexpected device-auth error", err);
  return c.json(
    simpleError(
      "Device-auth flow failed unexpectedly (see server logs). Retry safe in 30s; if persistent, this is an ops incident.",
    ),
    500,
  );
}
