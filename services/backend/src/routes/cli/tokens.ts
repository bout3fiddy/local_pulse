/**
 * `/api/cli/tokens` — JWT-authenticated admin surface for CLI tokens.
 *
 *   GET  /api/cli/tokens        — list active tokens for the signed-in user.
 *   POST /api/cli/tokens        — create a new token (returns plaintext once).
 *   DELETE /api/cli/tokens/:id  — revoke an existing token.
 *
 * Requires Bearer JWT (frontend `/dev` UI) — not CLI tokens, because the
 * admin surface rotates its own credentials and must survive the token
 * being revoked.
 */

import type { Hono } from "hono";
import { z, ZodError } from "zod";

import type { AppEnv } from "../../app/createApp";
import { getPool } from "../../db/pool";
import { authRequired, requireJwtUser } from "../../middleware/auth";
import { validateBody } from "../../middleware/validate";
import { codedError, simpleError } from "../../shared/error-responses";
import {
  CliTokenAdminError,
  createCliTokenForUser,
  listCliTokensForUser,
  revokeCliTokenForUser,
} from "../../services/cli/tokens";

const CreateCliTokenRequestSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1)
    .max(120)
    .default("Primary CLI Token"),
});

type ErrorResult = {
  status: number;
  body: ReturnType<typeof simpleError> | ReturnType<typeof codedError>;
};

function toErrorResponse(err: unknown): ErrorResult {
  if (err instanceof CliTokenAdminError) {
    return {
      status: err.status,
      body: err.errorCode
        ? codedError(err.message, err.errorCode)
        : simpleError(err.message),
    };
  }
  if (err instanceof ZodError) {
    return {
      status: 422,
      body: simpleError(err.issues[0]?.message ?? "Invalid request body"),
    };
  }
  return {
    status: 500,
    body: simpleError(
      "CLI-token management failed unexpectedly (see server logs). Retry safe in 30s; if persistent, this is an ops incident.",
    ),
  };
}

export function registerCliTokenRoutes(app: Hono<AppEnv>): void {
  app.get("/api/cli/tokens", authRequired(), async (c) => {
    const userOrResponse = requireJwtUser(c);
    if (userOrResponse instanceof Response) return userOrResponse;
    const user = userOrResponse;
    try {
      const tokens = await listCliTokensForUser(getPool(), user.internalUserId);
      return c.json({ tokens }, 200);
    } catch (err) {
      const { status, body } = toErrorResponse(err);
      return c.json(body, status as 400);
    }
  });

  app.post(
    "/api/cli/tokens",
    authRequired(),
    validateBody(CreateCliTokenRequestSchema),
    async (c) => {
      const userOrResponse = requireJwtUser(c);
      if (userOrResponse instanceof Response) return userOrResponse;
      const user = userOrResponse;
      const body = c.get("validatedBody") as z.infer<
        typeof CreateCliTokenRequestSchema
      >;
      try {
        const payload = await createCliTokenForUser(
          getPool(),
          user.internalUserId,
          { name: body.name },
        );
        return c.json(payload, 200);
      } catch (err) {
        const { status, body: errBody } = toErrorResponse(err);
        return c.json(errBody, status as 400);
      }
    },
  );

  app.delete("/api/cli/tokens/:token_id", authRequired(), async (c) => {
    const userOrResponse = requireJwtUser(c);
    if (userOrResponse instanceof Response) return userOrResponse;
    const user = userOrResponse;
    const tokenId = c.req.param("token_id");
    try {
      const result = await revokeCliTokenForUser(
        getPool(),
        user.internalUserId,
        tokenId,
      );
      return c.json(result, 200);
    } catch (err) {
      const { status, body } = toErrorResponse(err);
      return c.json(body, status as 400);
    }
  });
}
