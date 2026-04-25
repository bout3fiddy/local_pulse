/**
 * `/api/users/*` router.
 *
 * Endpoints:
 *   GET  /api/users/me                      — joined profile + likes
 *   PUT  /api/users/profile                 — Zod-validated UPSERT
 *   POST /api/users/avatar                  — multipart → sharp → R2
 *   POST /api/users/onboarding/prompted     — flip the flag, echo ISO ts
 *
 * All handlers require auth; unauthenticated callers receive 401
 * shape via `authRequired`. No middleware registration touches
 * `createApp.ts` — consumers call `registerUserRoutes(app)` at boot.
 */

import type { Hono } from "hono";

import { AvatarResponseSchema, ProfilePatchSchema } from "@localpulse/api-contracts";
import { ZodError } from "zod";

import type { AppEnv } from "../app/createApp";
import { authRequired } from "../middleware/auth";
import { validateBody } from "../middleware/validate";
import { getPool } from "../db/pool";
import { getSettings } from "../config/env";
import {
  AvatarOwnershipError,
  buildMeResponse,
  markOnboardingPrompted,
  updateProfile,
  type AvatarSigner,
} from "../services/users/profile";
import {
  type AvatarStorageClient,
  uploadAvatar,
} from "../services/users/avatar";
import { ImageValidationError } from "../shared/image-validator";
import { parseMediaMultipart } from "../shared/multipart";
import { AuthErrorMessages } from "../shared/error-messages";
import { codedError, simpleError } from "../shared/error-responses";

const DISPLAY_NAME_MIN_LENGTH = 1;
const DISPLAY_NAME_MAX_LENGTH = 40;
const MIN_CITY_NAME_LENGTH = 2;
const MAX_CITY_NAME_LENGTH = 50;
const ONBOARDING_CITIES_MAX = 4;
const AVATAR_PATH_MAX_LENGTH = 256;
const AVATAR_UPLOAD_FILE_LIMIT_BYTES = 5 * 1024 * 1024;

/**
 * Normalize + de-dup the cities list. Throws a `ZodError`-compatible
 * value so `validateBody` isn't the only way to surface validation
 * failures.
 */
function normalizeCities(cities: readonly string[]): string[] {
  if (cities.length === 0) {
    throw new CityValidationError("At least one city is required");
  }
  if (cities.length > ONBOARDING_CITIES_MAX) {
    throw new CityValidationError(`Max ${ONBOARDING_CITIES_MAX} cities allowed`);
  }
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of cities) {
    const trimmed = raw.trim();
    if (trimmed.length === 0) {
      throw new CityValidationError("City cannot be empty");
    }
    if (trimmed.length < MIN_CITY_NAME_LENGTH) {
      throw new CityValidationError(
        `City name must be at least ${MIN_CITY_NAME_LENGTH} characters`,
      );
    }
    if (trimmed.length > MAX_CITY_NAME_LENGTH) {
      throw new CityValidationError(
        `City name must be at most ${MAX_CITY_NAME_LENGTH} characters`,
      );
    }
    const key = trimmed.toLocaleLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(trimmed);
  }
  return out;
}

class CityValidationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "CityValidationError";
  }
}

function validateDisplayName(raw: string | null | undefined): string | null | undefined {
  if (raw === undefined) return undefined;
  if (raw === null) return null;
  const trimmed = raw.trim();
  if (trimmed.length < DISPLAY_NAME_MIN_LENGTH) {
    throw new CityValidationError(
      `String should have at least ${DISPLAY_NAME_MIN_LENGTH} character`,
    );
  }
  if (trimmed.length > DISPLAY_NAME_MAX_LENGTH) {
    throw new CityValidationError(
      `String should have at most ${DISPLAY_NAME_MAX_LENGTH} characters`,
    );
  }
  return trimmed;
}

function validateAvatarPathLength(raw: string | null | undefined): string | null | undefined {
  if (raw === undefined || raw === null) return raw;
  if (raw.length > AVATAR_PATH_MAX_LENGTH) {
    throw new CityValidationError(
      `avatar_path must be at most ${AVATAR_PATH_MAX_LENGTH} characters`,
    );
  }
  return raw;
}

// Full ISO-8601 datetime with timezone: YYYY-MM-DDTHH:MM[:SS[.fff]](Z|±HH(:)MM).
// Every component captured so we can range-check before letting `new
// Date()` normalize anything. Catches:
//   - impossible calendar dates   (`2026-02-30T12:00:00Z` → March 2)
//   - time-field overflow         (`2026-02-28T24:00:00Z` → March 1)
//   - minute / second overflow    (`...T12:60:00Z` → next hour)
const ISO_DATETIME_WITH_TZ_RE =
  /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})$/;

function parseOnboardingPromptedAt(
  raw: string | null | undefined,
): Date | null | undefined {
  if (raw === undefined) return undefined;
  if (raw === null) return null;
  const match = ISO_DATETIME_WITH_TZ_RE.exec(raw);
  if (!match) {
    // Preserve the prior distinction between "not a datetime" and
    // "missing timezone" for clients that rely on the message text.
    if (!/[Zz]|[+-]\d{2}:?\d{2}$/.test(raw)) {
      throw new CityValidationError(
        "onboarding_prompted_at must include timezone info",
      );
    }
    throw new CityValidationError("onboarding_prompted_at must be a valid datetime");
  }
  const [, yStr, moStr, dStr, hStr, miStr, sStr] = match;
  const y = Number.parseInt(yStr, 10);
  const mo = Number.parseInt(moStr, 10);
  const d = Number.parseInt(dStr, 10);
  const h = Number.parseInt(hStr, 10);
  const mi = Number.parseInt(miStr, 10);
  const s = sStr === undefined ? 0 : Number.parseInt(sStr, 10);
  if (mo < 1 || mo > 12 || d < 1 || d > 31) {
    throw new CityValidationError("onboarding_prompted_at must be a valid datetime");
  }
  if (h > 23 || mi > 59 || s > 59) {
    // 24:00 / 24:00:00 is an ISO-8601 extension that semantically means
    // the start of the next day — accepting it would silently shift the
    // stored instant, so reject it outright.
    throw new CityValidationError("onboarding_prompted_at must be a valid datetime");
  }
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) {
    throw new CityValidationError("onboarding_prompted_at must be a valid datetime");
  }
  // Round-trip year/month/day against UTC to catch impossible calendar
  // dates. The time fields are already bounded above, so this is the
  // last gap where normalization could smuggle a different instant
  // through.
  const checkDate = new Date(Date.UTC(y, mo - 1, d));
  if (
    checkDate.getUTCFullYear() !== y ||
    checkDate.getUTCMonth() + 1 !== mo ||
    checkDate.getUTCDate() !== d
  ) {
    throw new CityValidationError("onboarding_prompted_at must be a valid datetime");
  }
  return parsed;
}

function buildAvatarSigner(storage: AvatarStorageClient): AvatarSigner {
  const settings = getSettings();
  return (key, ttl) =>
    storage.signedGetUrl({
      bucket: settings.media.avatarBucketName,
      key,
      ttlSeconds: ttl,
    });
}

export interface RegisterUserRoutesOptions {
  readonly storage: AvatarStorageClient;
  /**
   * Optional override for the pool accessor. Tests inject an in-memory fake;
   * production uses the default `getPool()`.
   */
  readonly poolAccessor?: () => ReturnType<typeof getPool>;
}

/**
 * Mount all `/api/users/*` routes on the provided Hono app. Callers own
 * the app factory, so this helper stays pure.
 */
export function registerUserRoutes(
  app: Hono<AppEnv>,
  options: RegisterUserRoutesOptions,
): Hono<AppEnv> {
  const { storage } = options;
  const pool = options.poolAccessor ?? getPool;
  const signer = buildAvatarSigner(storage);

  app.get("/api/users/me", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) {
      return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
    }
    try {
      const payload = await buildMeResponse(pool(), {
        userId: user.internalUserId,
        email: user.email,
        signer,
      });
      return c.json(payload, 200);
    } catch (err) {
      console.error("Failed to build /me response", err);
      return c.json(
        simpleError(
          "Could not load user profile (DB read failed). Retry safe in 30s.",
        ),
        500,
      );
    }
  });

  app.put(
    "/api/users/profile",
    authRequired(),
    validateBody(ProfilePatchSchema),
    async (c) => {
      const user = c.get("user");
      if (!user) {
        return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
      }
      const body = c.get("validatedBody") as import("zod").infer<
        typeof ProfilePatchSchema
      >;
      try {
        const displayName = validateDisplayName(body.display_name);
        const avatarPath = validateAvatarPathLength(body.avatar_path);
        const onboarding = parseOnboardingPromptedAt(body.onboarding_prompted_at);
        const cities = body.cities ? normalizeCities(body.cities) : null;
        const avatarExplicit = Object.prototype.hasOwnProperty.call(
          body,
          "avatar_path",
        );

        const payload = await updateProfile(pool(), {
          userId: user.internalUserId,
          email: user.email,
          displayName: displayName ?? null,
          cities,
          avatarPath: avatarPath ?? null,
          avatarExplicit,
          onboardingPromptedAt: onboarding ?? null,
          signer,
        });
        return c.json(payload, 200);
      } catch (err) {
        if (err instanceof AvatarOwnershipError) {
          return c.json(simpleError(err.message), 403);
        }
        if (err instanceof CityValidationError) {
          return c.json(simpleError(err.message), 422);
        }
        if (err instanceof ZodError) {
          return c.json(simpleError(err.issues[0]?.message ?? "Invalid input"), 422);
        }
        console.error("Failed to update profile", err);
        return c.json(
          simpleError(
            "Could not update user profile (DB write failed). Retry safe in 30s; the profile was not modified.",
          ),
          500,
        );
      }
    },
  );

  app.post("/api/users/avatar", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) {
      return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
    }

    const parsed = await parseMediaMultipart(c, {
      fileFields: ["file", "avatar"],
    });
    if (!parsed.ok) {
      return c.json(simpleError(parsed.detail), parsed.status);
    }
    const file = parsed.file;

    const bytes = new Uint8Array(await file.arrayBuffer());
    if (bytes.byteLength > AVATAR_UPLOAD_FILE_LIMIT_BYTES) {
      const mb = (bytes.byteLength / 1024 / 1024).toFixed(1);
      const maxMb = Math.floor(AVATAR_UPLOAD_FILE_LIMIT_BYTES / 1024 / 1024);
      return c.json(
        simpleError(`File too large (${mb}MB). Maximum: ${maxMb}MB.`),
        413,
      );
    }

    try {
      const result = await uploadAvatar({
        userId: user.internalUserId,
        fileBytes: bytes,
        storage,
      });
      const body = AvatarResponseSchema.parse({
        avatar_path: result.avatarPath,
        avatar_url: result.avatarUrl,
      });
      return c.json(body, 200);
    } catch (err) {
      if (err instanceof ImageValidationError) {
        // Map the 20 MB magic-byte guard to 413, unsupported MIME to 415.
        if (err.message.includes("too large")) {
          return c.json(simpleError(err.message), 413);
        }
        if (err.message.includes("not a valid image")) {
          return c.json(simpleError(err.message), 415);
        }
        return c.json(simpleError(err.message), 400);
      }
      if (err instanceof Error && err.message === "Avatar upload exceeds maximum size") {
        const mb = (bytes.byteLength / 1024 / 1024).toFixed(1);
        const maxMb = Math.floor(AVATAR_UPLOAD_FILE_LIMIT_BYTES / 1024 / 1024);
        return c.json(
          simpleError(`File too large (${mb}MB). Maximum: ${maxMb}MB.`),
          413,
        );
      }
      console.error("Failed to upload avatar", err);
      return c.json(
        simpleError(
          "Could not upload avatar (R2 PUT or DB write failed). Retry safe in 30s; if persistent, check the file size and type.",
        ),
        500,
      );
    }
  });

  app.post("/api/users/onboarding/prompted", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) {
      return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
    }
    try {
      const body = await markOnboardingPrompted(pool(), {
        userId: user.internalUserId,
        email: user.email,
      });
      return c.json(body, 200);
    } catch (err) {
      console.error("Failed to mark onboarding prompted", err);
      return c.json(
        simpleError(
          "Could not record onboarding-prompt timestamp (DB write failed). Retry safe in 30s; the prompt may show again on next load.",
        ),
        500,
      );
    }
  });

  return app;
}
