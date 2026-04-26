/**
 * Liveness probes for embed URLs — verifies each URL resolves to a real
 * resource at the platform's oEmbed endpoint (Spotify / SoundCloud /
 * YouTube) or via HEAD on the canonical URL (Bandcamp). Catches
 * well-shaped URLs with fabricated IDs (e.g. a 22-char Spotify artist
 * ID that isn't registered).
 *
 * Transient failures (timeout, 429, 5xx) get one retry with backoff;
 * if still unreachable, the verdict is `{ok: false, reason:
 * "unreachable_transient"}`. Callers (the audit pipeline) treat that
 * as a blocking finding under the no-warn-only contract.
 */
import {
  embedProbeEndpoint,
  type KnownEmbedPlatform,
} from "@localpulse/api-contracts";

export type LivenessVerdict =
  | { ok: true }
  | {
      ok: false;
      // `not_found` = provider definitively says this URL is not a real
      // resource (404, empty oEmbed body, no payload). Always blocks.
      // `unreachable_transient` = timeout / 429 / 5xx after one retry.
      // Blocks too — agents that reward-hack the soft tier got too clever.
      reason: "not_found" | "unreachable_transient";
      detail?: string;
    };

/** All thresholds live as exported constants so tuning is a code change,
 * not a WP edit. */
export const EMBED_PROBE_TIMEOUT_MS = 5000;
export const EMBED_PROBE_RETRY_DELAY_MS = 1000;
export const EMBED_PROBE_RETRY_COUNT = 1;
/** For `is_music_event: true`, at least this many populated music
 * platforms are required across `embed_urls[]` and `entities[].links[]`. */
export const MUSIC_EVENT_MIN_PLATFORMS = 1;

/** Env-var name for the test-only probe-skip backdoor. Centralised so a
 * rename touches one file, not four. The CLI test suite sets this to
 * `"1"` on every `runCli` spawn; the live-network integration test
 * file (`embed-url-liveness.network.test.ts`) reads it to decide
 * whether to skip. Users do not see this — there is no flag and no
 * help-text mention. */
export const ENV_DISABLE_LIVENESS_PROBES = "LP_DISABLE_LIVENESS_PROBES";

/**
 * Probe a single URL against its platform's verification endpoint.
 *
 * Returns `{ ok: true }` when the resource exists. Returns
 * `{ ok: false, reason: "not_found" }` when the provider definitively
 * says the URL doesn't resolve (404, empty oEmbed body — Spotify does
 * the latter for fabricated IDs). Returns
 * `{ ok: false, reason: "unreachable_transient" }` on timeout / 429 /
 * 5xx after one retry with backoff. Both failure verdicts block under
 * the audit's no-warn-only contract.
 */
export async function probeEmbedUrlLiveness(
  url: string,
  platform: KnownEmbedPlatform,
  options: {
    timeoutMs?: number;
    retryDelayMs?: number;
    retryCount?: number;
    fetchImpl?: typeof fetch;
  } = {},
): Promise<LivenessVerdict> {
  const timeoutMs = options.timeoutMs ?? EMBED_PROBE_TIMEOUT_MS;
  const retryDelayMs = options.retryDelayMs ?? EMBED_PROBE_RETRY_DELAY_MS;
  const retryCount = options.retryCount ?? EMBED_PROBE_RETRY_COUNT;
  const fetchImpl = options.fetchImpl ?? globalThis.fetch;

  const endpoint = embedProbeEndpoint(url, platform);
  if (endpoint === null) {
    // Platform without a probe endpoint (e.g. Instagram). Shape
    // validation is the only guard.
    return { ok: true };
  }

  let lastTransient: LivenessVerdict & { ok: false } = {
    ok: false,
    reason: "unreachable_transient",
  };
  for (let attempt = 0; attempt <= retryCount; attempt += 1) {
    if (attempt > 0) {
      await new Promise((resolve) => setTimeout(resolve, retryDelayMs));
    }
    const verdict = await probeOnce(endpoint, timeoutMs, fetchImpl);
    if (verdict.ok) return verdict;
    if (verdict.reason === "not_found") return verdict;
    lastTransient = verdict;
  }
  return lastTransient;
}

async function probeOnce(
  endpoint: { url: string; method: "GET" | "HEAD" },
  timeoutMs: number,
  fetchImpl: typeof fetch,
): Promise<LivenessVerdict> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetchImpl(endpoint.url, {
      method: endpoint.method,
      signal: controller.signal,
      headers: { "User-Agent": "localpulse-cli/link-check" },
    });
    if (!response.ok) {
      if (isTransientHttpStatus(response.status)) {
        return {
          ok: false,
          reason: "unreachable_transient",
          detail: `HTTP ${response.status}`,
        };
      }
      return { ok: false, reason: "not_found", detail: `HTTP ${response.status}` };
    }
    if (endpoint.method === "HEAD") return { ok: true };
    // Spotify returns 200 with an empty body for fabricated artist IDs.
    // YouTube and SoundCloud return 401/404 directly, caught above.
    const body = await response.text();
    if (body.trim().length === 0) {
      return { ok: false, reason: "not_found", detail: "empty oEmbed body" };
    }
    // Real oEmbed replies include an iframe or a "title" key.
    if (!body.includes("iframe") && !body.includes("\"title\"")) {
      return { ok: false, reason: "not_found", detail: "no oEmbed payload" };
    }
    return { ok: true };
  } catch (err) {
    const detail = err instanceof Error ? err.message : String(err);
    return { ok: false, reason: "unreachable_transient", detail };
  } finally {
    clearTimeout(timer);
  }
}

/** 429 (rate limit) and 5xx (upstream outage) are transient — the URL
 * may well be valid and the endpoint is flapping. 4xx (except 429) is
 * a definitive not-found: YouTube returns 401 for unknown IDs, Spotify
 * returns 404, SoundCloud returns 404/401. */
function isTransientHttpStatus(status: number): boolean {
  return status === 429 || status >= 500;
}
