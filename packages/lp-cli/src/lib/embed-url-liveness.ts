/**
 * Liveness probes for embed URLs — hits each platform's oEmbed endpoint
 * to verify the URL resolves to a real resource. Shape validation
 * ({@link validateEmbedUrlShape}) catches malformed URLs at schema-parse
 * time; liveness catches the harder case of well-shaped URLs with
 * fabricated IDs (e.g. a 22-char Spotify artist ID that isn't registered).
 */
import { type KnownEmbedPlatform } from "@localpulse/api-contracts";

export type LivenessVerdict =
  | { ok: true }
  | { ok: false; reason: "not_found" | "unreachable"; detail?: string };

const DEFAULT_TIMEOUT_MS = 3000;

/**
 * Probe a single URL against its platform's oEmbed endpoint.
 * Returns `{ ok: true }` when the resource exists.
 * Returns `{ ok: false, reason: "not_found" }` when the provider
 * definitively says the URL doesn't exist (404 or empty oEmbed body
 * on a 200 — Spotify does the latter for unknown artist IDs).
 * Returns `{ ok: false, reason: "unreachable" }` on network / timeout
 * errors — callers SHOULD treat these as warnings, not blocking, so
 * offline use of the CLI doesn't wedge on a transient failure.
 */
export async function probeEmbedUrlLiveness(
  url: string,
  platform: KnownEmbedPlatform,
  options: { timeoutMs?: number; fetchImpl?: typeof fetch } = {},
): Promise<LivenessVerdict> {
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const fetchImpl = options.fetchImpl ?? globalThis.fetch;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const endpoint = buildProbeEndpoint(url, platform);
    if (endpoint === null) {
      // Platform we don't probe (bandcamp/instagram without reliable oEmbed)
      // — assume live; shape check is the only guard.
      return { ok: true };
    }
    const response = await fetchImpl(endpoint.url, {
      method: endpoint.method,
      signal: controller.signal,
      headers: { "User-Agent": "localpulse-cli/link-check" },
    });
    if (!response.ok) {
      return { ok: false, reason: "not_found", detail: `HTTP ${response.status}` };
    }
    if (endpoint.method === "HEAD") return { ok: true };
    // Spotify returns 200 with an empty body for fabricated artist IDs.
    // YouTube and SoundCloud return 401/404 directly, which the ok check
    // above already caught.
    const body = await response.text();
    if (body.trim().length === 0) {
      return { ok: false, reason: "not_found", detail: "empty oEmbed body" };
    }
    // Heuristic sanity check: real oEmbed replies include an iframe or a
    // "title" key. If neither is present, treat as not found.
    if (!body.includes("iframe") && !body.includes("\"title\"")) {
      return { ok: false, reason: "not_found", detail: "no oEmbed payload" };
    }
    return { ok: true };
  } catch (err) {
    const detail = err instanceof Error ? err.message : String(err);
    return { ok: false, reason: "unreachable", detail };
  } finally {
    clearTimeout(timer);
  }
}

function buildProbeEndpoint(
  url: string,
  platform: KnownEmbedPlatform,
): { url: string; method: "GET" | "HEAD" } | null {
  switch (platform) {
    case "spotify":
      return {
        url: `https://open.spotify.com/oembed?url=${encodeURIComponent(url)}`,
        method: "GET",
      };
    case "youtube":
      return {
        url: `https://www.youtube.com/oembed?url=${encodeURIComponent(url)}&format=json`,
        method: "GET",
      };
    case "soundcloud":
      return {
        url: `https://soundcloud.com/oembed?format=json&url=${encodeURIComponent(url)}`,
        method: "GET",
      };
    case "bandcamp":
    case "instagram":
      // No reliable oEmbed for these two — skip probing. Shape check
      // is the only defense.
      return null;
  }
}
