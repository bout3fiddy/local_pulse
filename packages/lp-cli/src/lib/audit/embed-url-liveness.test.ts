import { describe, expect, it } from "bun:test";

import { probeEmbedUrlLiveness } from "./embed-url-liveness";

type MockCall = { input: RequestInfo | URL; init: RequestInit | undefined };

function makeMockFetch(handler: (url: string) => Response): {
  fetchImpl: typeof fetch;
  calls: MockCall[];
} {
  const calls: MockCall[] = [];
  const fetchImpl: typeof fetch = async (input, init) => {
    calls.push({ input, init });
    const url = typeof input === "string" ? input : input.toString();
    return handler(url);
  };
  return { fetchImpl, calls };
}

describe("probeEmbedUrlLiveness / spotify", () => {
  it("returns ok when oEmbed returns real payload", async () => {
    const { fetchImpl } = makeMockFetch(
      () =>
        new Response(
          JSON.stringify({
            html: '<iframe title="Spotify Embed: Alkerdeel" src="..."></iframe>',
          }),
          { status: 200 },
        ),
    );
    expect(
      await probeEmbedUrlLiveness(
        "https://open.spotify.com/artist/3GrpEKnBurYtKgc6zfqGI2",
        "spotify",
        { fetchImpl },
      ),
    ).toEqual({ ok: true });
  });

  it("returns not_found when oEmbed body is empty (fabricated ID)", async () => {
    const { fetchImpl } = makeMockFetch(() => new Response("", { status: 200 }));
    expect(
      await probeEmbedUrlLiveness(
        "https://open.spotify.com/artist/0e7UwJLbJqc4Gxl3fesAfX",
        "spotify",
        { fetchImpl },
      ),
    ).toEqual({ ok: false, reason: "not_found", detail: "empty oEmbed body" });
  });

  it("returns not_found on HTTP 404", async () => {
    const { fetchImpl } = makeMockFetch(() => new Response("Not Found", { status: 404 }));
    const result = await probeEmbedUrlLiveness(
      "https://open.spotify.com/artist/0000000000000000000000",
      "spotify",
      { fetchImpl },
    );
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toBe("not_found");
  });
});

describe("probeEmbedUrlLiveness / youtube + soundcloud", () => {
  it("returns ok when oEmbed is a real video", async () => {
    const { fetchImpl } = makeMockFetch(
      () =>
        new Response(
          JSON.stringify({ title: "Never Gonna Give You Up", type: "video" }),
          { status: 200 },
        ),
    );
    expect(
      await probeEmbedUrlLiveness("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "youtube", {
        fetchImpl,
      }),
    ).toEqual({ ok: true });
  });

  it("returns not_found on YouTube 404", async () => {
    const { fetchImpl } = makeMockFetch(() => new Response("Not Found", { status: 404 }));
    const result = await probeEmbedUrlLiveness(
      "https://www.youtube.com/watch?v=aaaaaaaaaaa",
      "youtube",
      { fetchImpl },
    );
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toBe("not_found");
  });
});

describe("probeEmbedUrlLiveness / bandcamp + instagram", () => {
  it("HEAD-probes bandcamp share URLs and returns ok on 200", async () => {
    const { fetchImpl, calls } = makeMockFetch(() => new Response("", { status: 200 }));
    expect(
      await probeEmbedUrlLiveness(
        "https://artist.bandcamp.com/track/slug",
        "bandcamp",
        { fetchImpl },
      ),
    ).toEqual({ ok: true });
    expect(calls.length).toBe(1);
    expect(calls[0]?.init?.method).toBe("HEAD");
  });

  it("returns not_found on bandcamp 404", async () => {
    const { fetchImpl } = makeMockFetch(() => new Response("", { status: 404 }));
    const result = await probeEmbedUrlLiveness(
      "https://artist.bandcamp.com/album/missing",
      "bandcamp",
      { fetchImpl },
    );
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toBe("not_found");
  });

  it("instagram has no probe — returns ok without a request", async () => {
    const { fetchImpl, calls } = makeMockFetch(() => new Response("should not be called"));
    expect(
      await probeEmbedUrlLiveness(
        "https://www.instagram.com/handle",
        "instagram",
        { fetchImpl },
      ),
    ).toEqual({ ok: true });
    expect(calls.length).toBe(0);
  });
});

describe("probeEmbedUrlLiveness / transient with retry", () => {
  it("returns unreachable_transient on network failure after retry", async () => {
    let attempts = 0;
    const fetchImpl: typeof fetch = async () => {
      attempts += 1;
      throw new Error("connect ECONNREFUSED");
    };
    const result = await probeEmbedUrlLiveness(
      "https://open.spotify.com/artist/3GrpEKnBurYtKgc6zfqGI2",
      "spotify",
      { fetchImpl, retryDelayMs: 0 },
    );
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toBe("unreachable_transient");
    // One initial attempt + one retry.
    expect(attempts).toBe(2);
  });

  it("classifies HTTP 429 (rate limited) as unreachable_transient", async () => {
    const { fetchImpl, calls } = makeMockFetch(() => new Response("rate limited", { status: 429 }));
    const result = await probeEmbedUrlLiveness(
      "https://open.spotify.com/artist/3GrpEKnBurYtKgc6zfqGI2",
      "spotify",
      { fetchImpl, retryDelayMs: 0 },
    );
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toBe("unreachable_transient");
    expect(calls.length).toBe(2);
  });

  it("classifies HTTP 5xx as unreachable_transient", async () => {
    for (const status of [500, 502, 503, 504]) {
      const { fetchImpl } = makeMockFetch(() => new Response("", { status }));
      const result = await probeEmbedUrlLiveness(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "youtube",
        { fetchImpl, retryDelayMs: 0 },
      );
      expect(result.ok).toBe(false);
      if (!result.ok) expect(result.reason).toBe("unreachable_transient");
    }
  });

  it("succeeds on retry when the second attempt returns 200", async () => {
    let attempts = 0;
    const fetchImpl: typeof fetch = async () => {
      attempts += 1;
      if (attempts === 1) return new Response("", { status: 503 });
      return new Response(
        JSON.stringify({ html: '<iframe title="..."></iframe>' }),
        { status: 200 },
      );
    };
    const result = await probeEmbedUrlLiveness(
      "https://open.spotify.com/artist/3GrpEKnBurYtKgc6zfqGI2",
      "spotify",
      { fetchImpl, retryDelayMs: 0 },
    );
    expect(result.ok).toBe(true);
    expect(attempts).toBe(2);
  });

  it("still classifies HTTP 4xx (except 429) as not_found without retrying", async () => {
    for (const status of [400, 401, 403, 404, 410, 451]) {
      const { fetchImpl, calls } = makeMockFetch(() => new Response("", { status }));
      const result = await probeEmbedUrlLiveness(
        "https://open.spotify.com/artist/3GrpEKnBurYtKgc6zfqGI2",
        "spotify",
        { fetchImpl, retryDelayMs: 0 },
      );
      expect(result.ok).toBe(false);
      if (!result.ok) expect(result.reason).toBe("not_found");
      expect(calls.length).toBe(1);
    }
  });
});
