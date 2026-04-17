/**
 * Profile service.
 *
 * Port of the profile-management slice of `user_routes.py`:
 *   - `buildMeResponse` — join identity + profile + like list + count.
 *   - `updateProfile` — UPSERT + optional city replace.
 *   - `validateAvatarPath` — IDOR guard mirroring Python.
 *
 * Kept transport-agnostic: takes a `PostgresClient` + args, returns plain
 * values. Route handlers own HTTP translation.
 */

import type { LikedPoster, UserProfile } from "@localpulse/api-contracts";

import type { PostgresClient } from "../../db/pool";
import {
  countUserLikes,
  fetchProfile,
  fetchUserLikeRows,
  type ProfileRow,
  updateUserCities,
  UNSET_AVATAR,
  upsertProfile,
  type AvatarInput,
} from "../../db/queries/profiles";
import { getSettings } from "../../config/env";
import { AVATAR_SIGNED_URL_TTL_SECONDS } from "../../shared/status-constants";

/** Matches Python `MAX_USER_LIKES`. */
export const MAX_USER_LIKES = 200;

export { AVATAR_SIGNED_URL_TTL_SECONDS };

export class AvatarOwnershipError extends Error {
  constructor() {
    super("Avatar path does not belong to the authenticated user");
    this.name = "AvatarOwnershipError";
  }
}

function parseJsonField<T = unknown>(raw: unknown): T | null {
  if (raw === null || raw === undefined) return null;
  if (typeof raw === "string") {
    try {
      return JSON.parse(raw) as T;
    } catch {
      return null;
    }
  }
  return raw as T;
}

function extractCities(profile: ProfileRow | null): string[] {
  const parsed = parseJsonField(profile?.cities);
  return Array.isArray(parsed) ? (parsed.filter((c) => typeof c === "string") as string[]) : [];
}

function iso(value: Date | string | null | undefined): string | null {
  if (value === null || value === undefined) return null;
  if (value instanceof Date) return value.toISOString();
  return String(value);
}

export interface ProfileMePayload {
  readonly id: string;
  readonly email: string;
  readonly display_name: string | null;
  readonly avatar_url: string | null;
  readonly avatar_path: string | null;
  readonly cities: string[];
  readonly onboarding_prompted_at: string | null;
}

function buildBasePayload(
  userId: string,
  email: string,
  profile: ProfileRow | null,
  avatarUrl: string | null,
  cities: string[],
): ProfileMePayload {
  return {
    id: userId,
    email,
    display_name: profile?.display_name ?? null,
    avatar_url: avatarUrl,
    avatar_path:
      typeof profile?.avatar_url === "string" ? profile.avatar_url : null,
    cities,
    onboarding_prompted_at: iso(profile?.onboarding_prompted_at ?? null),
  };
}

/**
 * Validate `avatar_path` is scoped to the user (mirrors Python's IDOR guard).
 * Returns the path unchanged on success; throws `AvatarOwnershipError` otherwise.
 */
export function validateAvatarPathOwnership(
  avatarPath: string | null | undefined,
  userId: string,
): string | null {
  if (avatarPath === null || avatarPath === undefined) return null;
  const settings = getSettings();
  const expectedPrefix = `${settings.media.avatarStoragePrefix}/${userId}/`;
  if (!avatarPath.startsWith(expectedPrefix)) {
    throw new AvatarOwnershipError();
  }
  return avatarPath;
}

function enrichLikes(rows: Array<{
  readonly poster_id: string;
  readonly search_blob: unknown;
  readonly liked_at: Date | string;
}>): LikedPoster[] {
  return rows.map((row) => {
    const blob = parseJsonField<Record<string, unknown>>(row.search_blob);
    const title = blob && typeof blob.title === "string" ? blob.title : null;
    const dt =
      blob && typeof blob.event_datetime === "string" ? blob.event_datetime : null;
    const location =
      blob && typeof blob.venue_address === "string" ? blob.venue_address : null;
    return {
      poster_id: String(row.poster_id),
      title,
      event_datetime: dt,
      location,
      liked_at: iso(row.liked_at) ?? "",
    };
  });
}

/**
 * Resolve `avatar_path` → `avatar_url` via the injected signer. Never throws;
 * logs + returns null when the signer fails so `/me` stays useful.
 */
export type AvatarSigner = (
  key: string,
  ttlSeconds: number,
) => Promise<string>;

async function safeSignAvatar(
  avatarPath: string | null,
  signer: AvatarSigner | null,
): Promise<string | null> {
  if (!avatarPath || !signer) return null;
  try {
    return await signer(avatarPath, AVATAR_SIGNED_URL_TTL_SECONDS);
  } catch {
    return null;
  }
}

export interface BuildMeArgs {
  readonly userId: string;
  readonly email: string;
  readonly signer?: AvatarSigner | null;
}

/**
 * Compose the `/api/users/me` response: profile + signed avatar + likes list.
 */
export async function buildMeResponse(
  sql: PostgresClient,
  args: BuildMeArgs,
): Promise<UserProfile> {
  const profile = await fetchProfile(sql, args.userId);
  const likeRows = await fetchUserLikeRows(sql, args.userId, MAX_USER_LIKES);
  const cities = extractCities(profile);
  const avatarPath =
    typeof profile?.avatar_url === "string" ? profile.avatar_url : null;
  const avatarUrl = await safeSignAvatar(avatarPath, args.signer ?? null);
  const base = buildBasePayload(args.userId, args.email, profile, avatarUrl, cities);
  const likes = enrichLikes(likeRows);
  return {
    ...base,
    likes_count: likes.length,
    likes,
  };
}

export interface UpdateProfileArgs {
  readonly userId: string;
  readonly email: string;
  readonly displayName?: string | null;
  readonly cities?: readonly string[] | null;
  readonly avatarPath?: string | null;
  readonly avatarExplicit: boolean;
  readonly onboardingPromptedAt?: Date | null;
  readonly signer?: AvatarSigner | null;
}

export interface UpdateProfileResponse {
  readonly display_name: string | null;
  readonly avatar_url: string | null;
  readonly avatar_path: string | null;
  readonly cities: string[];
  readonly onboarding_prompted_at: string | null;
}

/**
 * Apply a profile patch: UPSERT the row, optionally replace cities, then
 * return the echo body the Python route produces (display_name, avatar_url,
 * avatar_path, cities, onboarding_prompted_at).
 */
export async function updateProfile(
  sql: PostgresClient,
  args: UpdateProfileArgs,
): Promise<UpdateProfileResponse> {
  const validatedAvatarPath = validateAvatarPathOwnership(
    args.avatarPath ?? null,
    args.userId,
  );
  const clearAvatar = args.avatarExplicit && validatedAvatarPath === null;

  let avatar: AvatarInput;
  if (validatedAvatarPath !== null) {
    avatar = validatedAvatarPath;
  } else if (clearAvatar) {
    avatar = null;
  } else {
    avatar = UNSET_AVATAR;
  }

  const profile = await upsertProfile(sql, {
    userId: args.userId,
    email: args.email,
    displayName: args.displayName ?? null,
    avatar,
    onboardingPromptedAt: args.onboardingPromptedAt ?? null,
  });

  let responseCities: string[];
  if (args.cities !== undefined && args.cities !== null) {
    await updateUserCities(sql, args.userId, args.cities);
    responseCities = Array.from(args.cities);
  } else {
    responseCities = extractCities(profile);
  }

  const avatarPath =
    typeof profile.avatar_url === "string" ? profile.avatar_url : null;
  const avatarUrl = args.signer
    ? await safeSignAvatar(avatarPath, args.signer)
    : null;

  return {
    display_name: profile.display_name ?? null,
    avatar_url: avatarUrl,
    avatar_path: avatarPath,
    cities: responseCities,
    onboarding_prompted_at: iso(profile.onboarding_prompted_at),
  };
}

/**
 * Flip the onboarding-prompted flag to `now()` and return the resulting
 * timestamp (ISO string, null when it failed to persist).
 */
export async function markOnboardingPrompted(
  sql: PostgresClient,
  args: { userId: string; email: string },
): Promise<{ onboarding_prompted_at: string | null }> {
  const promptedAt = new Date();
  const profile = await upsertProfile(sql, {
    userId: args.userId,
    email: args.email,
    avatar: UNSET_AVATAR,
    onboardingPromptedAt: promptedAt,
  });
  return { onboarding_prompted_at: iso(profile.onboarding_prompted_at) };
}

/** Re-export so callers can count likes without touching queries directly. */
export { countUserLikes };
