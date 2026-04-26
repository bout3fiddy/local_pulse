/**
 * Reviewer feedback routes.
 *
 * - `authRequired` everywhere.
 * - `GET /api/reviewer/status` returns `{ is_reviewer }` without raising
 *   on non-allowed users.
 * - `POST /api/reviewer/feedback` validates the body via Zod and
 *   inserts a row into `reviewer_feedback`. Policy errors surface as
 *   403/503 via the shared allowlist helper.
 */

import type { Hono } from "hono";
import {
  ReviewerFeedbackSchema,
  type ReviewerFeedback,
  type ReviewerFeedbackResponse,
  type ReviewerStatus,
} from "@localpulse/api-contracts";

import type { AppEnv } from "../app/createApp";
import { getPool } from "../db/pool";
import { authRequired } from "../middleware/auth";
import { validateBody } from "../middleware/validate";
import { isReviewerAllowed, requireReviewer } from "../services/reviewer";
import { EmailAllowlistError } from "../shared/email-allowlist";
import { AuthErrorMessages } from "../shared/error-messages";
import { raiseHttpError, simpleError } from "../shared/error-responses";

interface FeedbackRow {
  readonly id: string;
  readonly created_at: Date | string;
}

function normalizeCreatedAt(value: Date | string): string {
  if (value instanceof Date) return value.toISOString();
  return value;
}

export function registerReviewerRoutes(app: Hono<AppEnv>): void {
  app.get("/api/reviewer/status", authRequired(), (c) => {
    const user = c.get("user");
    if (!user) {
      raiseHttpError(401, simpleError(AuthErrorMessages.TOKEN_MISSING_EMAIL));
    }
    const body: ReviewerStatus = {
      is_reviewer: isReviewerAllowed(user.email),
    };
    return c.json(body);
  });

  app.post(
    "/api/reviewer/feedback",
    authRequired(),
    validateBody(ReviewerFeedbackSchema),
    async (c) => {
      const user = c.get("user");
      if (!user) {
        raiseHttpError(401, simpleError(AuthErrorMessages.TOKEN_MISSING_EMAIL));
      }
      const payload = c.get("validatedBody") as ReviewerFeedback;

      try {
        requireReviewer(user.email);
      } catch (err) {
        if (err instanceof EmailAllowlistError) {
          raiseHttpError(err.statusCode, simpleError(err.message));
        }
        throw err;
      }

      const sql = getPool();
      const breadcrumbsJson = payload.breadcrumbs
        ? JSON.stringify(payload.breadcrumbs)
        : null;

      try {
        const rows = await sql<FeedbackRow[]>`
          INSERT INTO reviewer_feedback (
            user_id, user_email, page_url, element_selector,
            element_tag, element_text, click_x, click_y,
            viewport_width, viewport_height, comment, breadcrumbs,
            user_agent, screen_width, screen_height,
            device_pixel_ratio
          ) VALUES (
            ${user.internalUserId},
            ${user.email.toLowerCase()},
            ${payload.page_url},
            ${payload.element_selector},
            ${payload.element_tag},
            ${payload.element_text},
            ${payload.click_x},
            ${payload.click_y},
            ${payload.viewport_width},
            ${payload.viewport_height},
            ${payload.comment},
            ${breadcrumbsJson}::jsonb,
            ${payload.user_agent ?? null},
            ${payload.screen_width ?? null},
            ${payload.screen_height ?? null},
            ${payload.device_pixel_ratio ?? null}
          )
          RETURNING id, created_at
        `;
        const row = rows[0];
        if (!row) {
          raiseHttpError(500, simpleError(
            "Could not save reviewer feedback (DB write failed). Retry safe in 30s; the feedback was not persisted.",
          ));
        }
        const body: ReviewerFeedbackResponse = {
          id: String(row.id),
          created_at: normalizeCreatedAt(row.created_at),
        };
        return c.json(body);
      } catch (err) {
        if (err instanceof EmailAllowlistError) {
          raiseHttpError(err.statusCode, simpleError(err.message));
        }
        console.error("Failed to save reviewer feedback:", err);
        raiseHttpError(500, simpleError(
            "Could not save reviewer feedback (DB write failed). Retry safe in 30s; the feedback was not persisted.",
          ));
      }
    },
  );
}
