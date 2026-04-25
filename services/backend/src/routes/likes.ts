/**
 * Event-like routes.
 *
 * - `GET  /api/events/{posterId}/like`   (auth-optional)
 * - `POST /api/events/{posterId}/like`   (auth-required, toggle)
 * - `POST /api/events/likes/batch`       (auth-optional)
 *
 * All handlers delegate to `services/likes.ts` which fronts raw SQL in
 * `db/queries/likes.ts`.
 */

import type { Hono } from "hono";
import {
  LikeBatchRequestSchema,
  type LikeBatchRequest,
  type LikeBatchResponse,
  type LikeStatus,
} from "@localpulse/api-contracts";

import type { AppEnv } from "../app/createApp";
import { getPool } from "../db/pool";
import { authOptional, authRequired } from "../middleware/auth";
import { validateBody } from "../middleware/validate";
import {
  getLikeStatus,
  getLikeStatusBatch,
  toggleLike,
} from "../services/likes";
import { AuthErrorMessages } from "../shared/error-messages";
import { raiseHttpError, simpleError } from "../shared/error-responses";

export function registerLikeRoutes(app: Hono<AppEnv>): void {
  // Auth-optional status read.
  app.get("/api/events/:posterId/like", authOptional(), async (c) => {
    const posterId = c.req.param("posterId");
    const user = c.get("user");
    const sql = getPool();
    const status: LikeStatus = await getLikeStatus(
      sql,
      user?.internalUserId ?? null,
      posterId,
    );
    return c.json(status);
  });

  // Auth-required toggle. Idempotent under concurrent double-POST: the SQL
  // CTE ensures exactly one row change per invocation.
  app.post("/api/events/:posterId/like", authRequired(), async (c) => {
    const posterId = c.req.param("posterId");
    const user = c.get("user");
    if (!user) {
      raiseHttpError(401, simpleError(AuthErrorMessages.TOKEN_MISSING_EMAIL));
    }
    const sql = getPool();
    const status: LikeStatus = await toggleLike(
      sql,
      user.internalUserId,
      posterId,
    );
    return c.json(status);
  });

  // Auth-optional batch read. Returns `{ items: [...] }` per contract.
  app.post(
    "/api/events/likes/batch",
    authOptional(),
    validateBody(LikeBatchRequestSchema),
    async (c) => {
      const payload = c.get("validatedBody") as LikeBatchRequest;
      const user = c.get("user");
      const sql = getPool();
      const items = await getLikeStatusBatch(
        sql,
        user?.internalUserId ?? null,
        payload.poster_ids,
      );
      const body: LikeBatchResponse = { items };
      return c.json(body);
    },
  );
}
