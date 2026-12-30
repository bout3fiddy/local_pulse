/**
 * Drop tagged responses from Cloudflare's edge cache.
 *
 * Tags rather than "purge everything", so poster images and hashed assets
 * stay cached through a publish or a deploy.
 */

import type { EdgeTag } from "../../config/constants";
import { getSettings, type Settings } from "../../config/env";

const PURGE_TIMEOUT_MS = 10_000;

export type PurgeOutcome =
  | { status: "purged" }
  | { status: "not_configured" }
  | { status: "failed"; reason: string };

export function isEdgePurgeConfigured(settings: Settings): boolean {
  return Boolean(settings.edgeCache.zoneId && settings.edgeCache.apiToken);
}

/** Never throws: a failed purge must not fail the publish or boot behind it. */
export async function purgeEdgeTags(
  tags: readonly EdgeTag[],
  fetchImpl: typeof fetch = fetch,
): Promise<PurgeOutcome> {
  const settings = getSettings();
  if (!isEdgePurgeConfigured(settings)) return { status: "not_configured" };
  const { zoneId, apiToken } = settings.edgeCache;
  try {
    const res = await fetchImpl(
      `https://api.cloudflare.com/client/v4/zones/${zoneId}/purge_cache`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${apiToken}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ tags }),
        signal: AbortSignal.timeout(PURGE_TIMEOUT_MS),
      },
    );
    if (res.ok) return { status: "purged" };
    const detail = (await res.text()).slice(0, 300);
    return { status: "failed", reason: `HTTP ${res.status} ${detail}` };
  } catch (err) {
    return {
      status: "failed",
      reason: err instanceof Error ? err.message : String(err),
    };
  }
}
