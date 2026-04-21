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

describe("probeEmbedUrlLiveness / bandcamp + instagram (no oEmbed)", () => {
  it("returns ok without making a request", async () => {
    const { fetchImpl, calls } = makeMockFetch(() => new Response("should not be called"));
    expect(
      await probeEmbedUrlLiveness(
        "https://artist.bandcamp.com/track/slug",
        "bandcamp",
        { fetchImpl },
      ),
    ).toEqual({ ok: true });
    expect(calls.length).toBe(0);
  });
});

describe("probeEmbedUrlLiveness / unreachable", () => {
  it("reports unreachable on network failure", async () => {
    const fetchImpl: typeof fetch = async () => {
      throw new Error("connect ECONNREFUSED");
    };
    const result = await probeEmbedUrlLiveness(
      "https://open.spotify.com/artist/3GrpEKnBurYtKgc6zfqGI2",
      "spotify",
      { fetchImpl },
    );
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toBe("unreachable");
  });

  it("classifies HTTP 429 (rate limited) as unreachable, not not_found", async () => {
    const { fetchImpl } = makeMockFetch(() => new Response("rate limited", { status: 429 }));
    const result = await probeEmbedUrlLiveness(
      "https://open.spotify.com/artist/3GrpEKnBurYtKgc6zfqGI2",
      "spotify",
      { fetchImpl },
    );
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.reason).toBe("unreachable");
  });

  it("classifies HTTP 5xx (upstream outage) as unreachable, not not_found", async () => {
    for (const status of [500, 502, 503, 504]) {
      const { fetchImpl } = makeMockFetch(() => new Response("", { status }));
      const result = await probeEmbedUrlLiveness(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "youtube",
        { fetchImpl },
      );
      expect(result.ok).toBe(false);
      if (!result.ok) expect(result.reason).toBe("unreachable");
    }
  });

  it("still classifies HTTP 4xx (except 429) as not_found", async () => {
    for (const status of [400, 401, 403, 404, 410, 451]) {
      const { fetchImpl } = makeMockFetch(() => new Response("", { status }));
      const result = await probeEmbedUrlLiveness(
        "https://open.spotify.com/artist/3GrpEKnBurYtKgc6zfqGI2",
        "spotify",
        { fetchImpl },
      );
      expect(result.ok).toBe(false);
      if (!result.ok) expect(result.reason).toBe("not_found");
    }
  });
});
