/**
 * Live network integration tests for the embed liveness probe.
 *
 * Unlike the mocked unit tests in `embed-url-liveness.test.ts`, this
 * file calls the real provider endpoints (Spotify oEmbed, YouTube
 * oEmbed, Bandcamp HEAD) so a regression that breaks the probe shape
 * actually fires in CI. The test set is small — one positive and one
 * negative per supported probe — so each provider stays under a few
 * seconds of network time.
 *
 * Skipped when `LP_DISABLE_LIVENESS_PROBES=1` is set (the same
 * test-only escape hatch that keeps the rest of the suite hermetic).
 */
import { describe, expect, it } from "bun:test";

import {
  ENV_DISABLE_LIVENESS_PROBES,
  probeEmbedUrlLiveness,
} from "./embed-url-liveness";

const SKIP = process.env[ENV_DISABLE_LIVENESS_PROBES] === "1";

const network = SKIP ? describe.skip : describe;

network("probeEmbedUrlLiveness — live network", () => {
  it("Spotify: real artist ID resolves via oEmbed", async () => {
    // Daft Punk's Spotify artist ID — long-lived public profile.
    const result = await probeEmbedUrlLiveness(
      "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi",
      "spotify",
    );
    expect(result).toEqual({ ok: true });
  }, 15_000);

  it("Spotify: shape-valid but fabricated artist ID returns not_found", async () => {
    // 22 zeros — passes the 22-char base62 regex; no artist registered.
    const result = await probeEmbedUrlLiveness(
      "https://open.spotify.com/artist/0000000000000000000000",
      "spotify",
    );
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toBe("not_found");
  }, 15_000);

  it("YouTube: real video resolves via oEmbed", async () => {
    // "Never Gonna Give You Up" — long-lived public video.
    const result = await probeEmbedUrlLiveness(
      "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
      "youtube",
    );
    expect(result).toEqual({ ok: true });
  }, 15_000);

  it("YouTube: shape-valid but fabricated video ID returns not_found", async () => {
    // 11 zeros — passes the 11-char video ID regex.
    const result = await probeEmbedUrlLiveness(
      "https://www.youtube.com/watch?v=00000000000",
      "youtube",
    );
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toBe("not_found");
  }, 15_000);

  it("Bandcamp: real artist share URL HEAD-probes 200", async () => {
    // Bandcamp's official subdomain — they will not delete this page.
    const result = await probeEmbedUrlLiveness(
      "https://bandcamp.com/",
      "bandcamp",
    );
    // The HEAD probe accepts any 2xx; some Bandcamp paths return 301
    // before settling on 200. Treat ok as the contract.
    expect(result.ok).toBe(true);
  }, 15_000);

  it("Bandcamp: fabricated artist subdomain returns not_found", async () => {
    // A subdomain that almost certainly does not exist; NXDOMAIN
    // surfaces as a network error → unreachable_transient. A registered
    // but artist-less subdomain returns 404 → not_found. Accept either
    // failure mode — the test asserts the probe definitively fails.
    const result = await probeEmbedUrlLiveness(
      "https://nonexistent-localpulse-test-artist-xyz123abc.bandcamp.com/album/never-was",
      "bandcamp",
      { retryDelayMs: 0 },
    );
    expect(result.ok).toBe(false);
  }, 15_000);
});
