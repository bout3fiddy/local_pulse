/**
 * Resolve or map Hanko provider user ID to internal UUID. Single-roundtrip:
 * INSERT ... ON CONFLICT ... RETURNING covers both "already mapped" and
 * "first-time seen" cases. Concurrent inserts resolve via `ON CONFLICT
 * (provider_user_id) DO UPDATE ... RETURNING`.
 */

import { randomUUID } from "node:crypto";

import type { PostgresClient } from "../db/pool";
import { normalizeEmail } from "../shared/text-utils";

export async function resolveInternalUserId(
  sql: PostgresClient,
  providerUserId: string,
  email: string,
): Promise<string> {
  if (!providerUserId) {
    throw new Error("providerUserId must be non-empty");
  }
  const normalizedEmail =
    normalizeEmail(email) ?? email.toLowerCase().trim();
  const candidateId = randomUUID();

  const rows = await sql<{ legacy_user_id: string }[]>`
    INSERT INTO user_identity_map (provider_user_id, legacy_user_id, email)
    VALUES (${providerUserId}, ${candidateId}, ${normalizedEmail})
    ON CONFLICT (provider_user_id) DO UPDATE
    SET legacy_user_id = COALESCE(user_identity_map.legacy_user_id, EXCLUDED.legacy_user_id),
        email = EXCLUDED.email
    RETURNING legacy_user_id
  `;
  const id = rows[0]?.legacy_user_id;
  return id ? String(id) : candidateId;
}
