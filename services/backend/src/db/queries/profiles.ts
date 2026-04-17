/**
 * Raw SQL for user_profiles.
 *
 * Port of `public_runtime/repositories/profile_repository.py`. The upsert
 * mirrors Python's `_UNSET` sentinel so callers can distinguish:
 *   - avatar omitted entirely (keep existing),
 *   - avatar explicitly null (clear it),
 *   - avatar set to a path (replace it).
 *
 * Query text is preserved (modulo parameter placeholders) so Python <=> TS
 * golden-row comparisons stay meaningful.
 */

import type { PostgresClient } from "../pool";

/** Sentinel used to distinguish "omit" from "explicit null". */
export const UNSET_AVATAR: unique symbol = Symbol("UNSET_AVATAR");
export type AvatarInput = string | null | typeof UNSET_AVATAR;

export interface ProfileRow {
  readonly id: string;
  readonly email: string | null;
  readonly display_name: string | null;
  readonly avatar_url: string | null;
  readonly cities: unknown;
  readonly onboarding_prompted_at: Date | string | null;
  readonly updated_at: Date | string | null;
}

/**
 * Fetch the raw `user_profiles` row; null when missing.
 */
export async function fetchProfile(
  sql: PostgresClient,
  userId: string,
): Promise<ProfileRow | null> {
  const rows = await sql<ProfileRow[]>`
    SELECT * FROM user_profiles
    WHERE id = ${userId}
    LIMIT 1
  `;
  return rows.length > 0 ? rows[0]! : null;
}

/**
 * Count likes for a user. Matches Python `LikeService.get_user_likes` when
 * only the `len()` is needed.
 */
export async function countUserLikes(
  sql: PostgresClient,
  userId: string,
): Promise<number> {
  const rows = await sql<{ count: string | number }[]>`
    SELECT COUNT(*)::text AS count
    FROM event_likes
    WHERE user_id = ${userId}
  `;
  const raw = rows[0]?.count ?? 0;
  const n = typeof raw === "string" ? Number.parseInt(raw, 10) : raw;
  return Number.isFinite(n) ? Number(n) : 0;
}

/** Replace the `cities` preference as a jsonb array. */
export async function updateUserCities(
  sql: PostgresClient,
  userId: string,
  cities: readonly string[],
): Promise<void> {
  const payload = JSON.stringify(cities);
  await sql`
    UPDATE user_profiles
    SET cities = ${payload}::jsonb,
        updated_at = now()
    WHERE id = ${userId}
  `;
}

export interface UpsertProfileArgs {
  readonly userId: string;
  readonly email: string;
  readonly displayName?: string | null;
  readonly avatar: AvatarInput;
  readonly onboardingPromptedAt?: Date | null;
}

/**
 * UPSERT into `user_profiles`, mirroring Python's two query shapes: one
 * that touches `avatar_url` and one that preserves it. Returns the full row.
 */
export async function upsertProfile(
  sql: PostgresClient,
  args: UpsertProfileArgs,
): Promise<ProfileRow> {
  const {
    userId,
    email,
    displayName = null,
    avatar,
    onboardingPromptedAt = null,
  } = args;

  if (avatar === UNSET_AVATAR) {
    const rows = await sql<ProfileRow[]>`
      INSERT INTO user_profiles (
        id, email, display_name, onboarding_prompted_at, updated_at
      )
      VALUES (
        ${userId}, ${email}, ${displayName}, ${onboardingPromptedAt}, now()
      )
      ON CONFLICT (id) DO UPDATE SET
        email = ${email},
        display_name = COALESCE(${displayName}, user_profiles.display_name),
        onboarding_prompted_at = COALESCE(
          ${onboardingPromptedAt}, user_profiles.onboarding_prompted_at
        ),
        updated_at = now()
      RETURNING *
    `;
    if (rows.length === 0) {
      throw new Error("upsert_profile returned no row");
    }
    return rows[0]!;
  }

  // avatar is null (clear) or a string (set)
  const rows = await sql<ProfileRow[]>`
    INSERT INTO user_profiles (
      id, email, display_name, avatar_url, onboarding_prompted_at, updated_at
    )
    VALUES (
      ${userId}, ${email}, ${displayName}, ${avatar}, ${onboardingPromptedAt}, now()
    )
    ON CONFLICT (id) DO UPDATE SET
      email = ${email},
      display_name = COALESCE(${displayName}, user_profiles.display_name),
      avatar_url = ${avatar},
      onboarding_prompted_at = COALESCE(
        ${onboardingPromptedAt}, user_profiles.onboarding_prompted_at
      ),
      updated_at = now()
    RETURNING *
  `;
  if (rows.length === 0) {
    throw new Error("upsert_profile returned no row");
  }
  return rows[0]!;
}

/**
 * Rows returned by the `/me` likes join (title + datetime from `search_blob`).
 */
export interface UserLikeRow {
  readonly poster_id: string;
  readonly search_blob: unknown;
  readonly liked_at: Date | string;
}

/** Fetch `event_likes` joined with `posters.search_blob`, newest first. */
export async function fetchUserLikeRows(
  sql: PostgresClient,
  userId: string,
  limit: number,
): Promise<UserLikeRow[]> {
  return sql<UserLikeRow[]>`
    SELECT
      p.poster_id,
      p.search_blob,
      el.created_at AS liked_at
    FROM event_likes el
    JOIN posters p ON el.poster_id = p.poster_id
    WHERE el.user_id = ${userId}
    ORDER BY el.created_at DESC
    LIMIT ${limit}
  `;
}
