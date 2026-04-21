import { describe, expect, it } from "bun:test";

import {
  embedUrlShapeRemedy,
  isKnownEmbedLinkType,
  validateEmbedUrlShape,
} from "../src/drafts/embed-url-shapes";

describe("validateEmbedUrlShape / spotify", () => {
  it("accepts canonical artist URL", () => {
    expect(
      validateEmbedUrlShape("https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi", "spotify"),
    ).toEqual({ ok: true });
  });

  it("accepts album, track, playlist, episode, show paths", () => {
    for (const kind of ["album", "track", "playlist", "episode", "show"]) {
      expect(
        validateEmbedUrlShape(
          `https://open.spotify.com/${kind}/4tZwfgrHOc3mvqYlEYSvVi`,
          "spotify",
        ),
      ).toEqual({ ok: true });
    }
  });

  it("accepts URL with trailing query string (share link)", () => {
    expect(
      validateEmbedUrlShape(
        "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi?si=abc123",
        "spotify",
      ),
    ).toEqual({ ok: true });
  });

  it("accepts locale-prefixed URL (`/intl-nl/artist/...`)", () => {
    expect(
      validateEmbedUrlShape(
        "https://open.spotify.com/intl-nl/artist/4tZwfgrHOc3mvqYlEYSvVi",
        "spotify",
      ),
    ).toEqual({ ok: true });
  });

  it("rejects search URL", () => {
    expect(
      validateEmbedUrlShape("https://open.spotify.com/search/Alkerdeel", "spotify"),
    ).toEqual({ ok: false, reason: "search_url" });
  });

  it("rejects wrong host", () => {
    expect(
      validateEmbedUrlShape("https://spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi", "spotify"),
    ).toEqual({ ok: false, reason: "wrong_host" });
  });

  it("rejects bad ID length (21 chars)", () => {
    expect(
      validateEmbedUrlShape("https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvV", "spotify"),
    ).toEqual({ ok: false, reason: "bad_id_format" });
  });

  it("rejects bad ID length (23 chars)", () => {
    expect(
      validateEmbedUrlShape("https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVii", "spotify"),
    ).toEqual({ ok: false, reason: "bad_id_format" });
  });

  it("rejects wrong path segment", () => {
    expect(
      validateEmbedUrlShape("https://open.spotify.com/user/foo", "spotify"),
    ).toEqual({ ok: false, reason: "wrong_path" });
  });

  it("rejects non-https", () => {
    expect(
      validateEmbedUrlShape("http://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi", "spotify"),
    ).toEqual({ ok: false, reason: "wrong_host" });
  });
});

describe("validateEmbedUrlShape / youtube", () => {
  it("accepts watch URL", () => {
    expect(validateEmbedUrlShape("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "youtube")).toEqual(
      { ok: true },
    );
  });

  it("accepts youtube.com without www", () => {
    expect(validateEmbedUrlShape("https://youtube.com/watch?v=dQw4w9WgXcQ", "youtube")).toEqual({
      ok: true,
    });
  });

  it("accepts embed URL", () => {
    expect(validateEmbedUrlShape("https://www.youtube.com/embed/dQw4w9WgXcQ", "youtube")).toEqual({
      ok: true,
    });
  });

  it("accepts youtu.be short link", () => {
    expect(validateEmbedUrlShape("https://youtu.be/dQw4w9WgXcQ", "youtube")).toEqual({ ok: true });
  });

  it("accepts channel URL with UC prefix", () => {
    expect(
      validateEmbedUrlShape(
        "https://www.youtube.com/channel/UC38IQsAvIsxxjztdMZQtwHA",
        "youtube",
      ),
    ).toEqual({ ok: true });
  });

  it("accepts @handle URL", () => {
    expect(validateEmbedUrlShape("https://www.youtube.com/@paledusk_1797", "youtube")).toEqual({
      ok: true,
    });
  });

  it("rejects search URL", () => {
    expect(
      validateEmbedUrlShape("https://www.youtube.com/results?search_query=foo", "youtube"),
    ).toEqual({ ok: false, reason: "search_url" });
  });

  it("rejects 10-char video id", () => {
    expect(validateEmbedUrlShape("https://www.youtube.com/watch?v=dQw4w9WgXc", "youtube")).toEqual({
      ok: false,
      reason: "bad_id_format",
    });
  });

  it("rejects channel id without UC prefix", () => {
    expect(
      validateEmbedUrlShape(
        "https://www.youtube.com/channel/XX38IQsAvIsxxjztdMZQtwHA",
        "youtube",
      ),
    ).toEqual({ ok: false, reason: "bad_id_format" });
  });

  it("rejects unrelated host", () => {
    expect(validateEmbedUrlShape("https://vimeo.com/123", "youtube")).toEqual({
      ok: false,
      reason: "wrong_host",
    });
  });
});

describe("validateEmbedUrlShape / soundcloud", () => {
  it("accepts user URL", () => {
    expect(validateEmbedUrlShape("https://soundcloud.com/skrillex", "soundcloud")).toEqual({
      ok: true,
    });
  });

  it("accepts track URL", () => {
    expect(validateEmbedUrlShape("https://soundcloud.com/skrillex/bangarang", "soundcloud")).toEqual(
      { ok: true },
    );
  });

  it("accepts sets URL", () => {
    expect(
      validateEmbedUrlShape("https://soundcloud.com/skrillex/sets/my-playlist", "soundcloud"),
    ).toEqual({ ok: true });
  });

  it("rejects search URL", () => {
    expect(validateEmbedUrlShape("https://soundcloud.com/search?q=alkerdeel", "soundcloud")).toEqual(
      { ok: false, reason: "search_url" },
    );
  });

  it("rejects wrong host", () => {
    expect(validateEmbedUrlShape("https://mixcloud.com/skrillex", "soundcloud")).toEqual({
      ok: false,
      reason: "wrong_host",
    });
  });
});

describe("validateEmbedUrlShape / bandcamp", () => {
  it("accepts track URL", () => {
    expect(
      validateEmbedUrlShape("https://alkerdeel.bandcamp.com/track/some-track", "bandcamp"),
    ).toEqual({ ok: true });
  });

  it("accepts album URL", () => {
    expect(
      validateEmbedUrlShape("https://alkerdeel.bandcamp.com/album/some-album", "bandcamp"),
    ).toEqual({ ok: true });
  });

  it("rejects artist-root URL (no track/album segment)", () => {
    expect(validateEmbedUrlShape("https://alkerdeel.bandcamp.com", "bandcamp")).toEqual({
      ok: false,
      reason: "wrong_path",
    });
  });

  it("rejects wrong host", () => {
    expect(validateEmbedUrlShape("https://bandcamp.com/alkerdeel", "bandcamp")).toEqual({
      ok: false,
      reason: "wrong_host",
    });
  });
});

describe("validateEmbedUrlShape / instagram", () => {
  it("accepts handle URL", () => {
    expect(validateEmbedUrlShape("https://www.instagram.com/dehelling/", "instagram")).toEqual({
      ok: true,
    });
  });

  it("accepts without www", () => {
    expect(validateEmbedUrlShape("https://instagram.com/dehelling", "instagram")).toEqual({
      ok: true,
    });
  });

  it("rejects explore URL (search)", () => {
    expect(validateEmbedUrlShape("https://www.instagram.com/explore/tags/foo/", "instagram")).toEqual(
      { ok: false, reason: "search_url" },
    );
  });
});

describe("validateEmbedUrlShape / fabricated-id regression", () => {
  // Direct regressions for the Haiku-fabricated IDs seen in the orchestrator
  // run. Each ID is shape-valid but the underlying resource doesn't exist.
  // Shape validation alone cannot catch these (they're 22 base62 chars) —
  // URL liveness (Fix 2) does. Document the expected shape pass here so
  // future readers don't confuse "shape ok" with "resource exists".
  it("shape-accepts the fabricated Sum 41 ID (resource check lives in Fix 2)", () => {
    expect(
      validateEmbedUrlShape("https://open.spotify.com/artist/0e7UwJLbJqc4Gxl3fesAfX", "spotify"),
    ).toEqual({ ok: true });
  });
});

describe("validateEmbedUrlShape / unparseable", () => {
  it("rejects non-URL input", () => {
    expect(validateEmbedUrlShape("not a url", "spotify")).toEqual({
      ok: false,
      reason: "unparseable",
    });
  });
});

describe("isKnownEmbedLinkType", () => {
  it("recognizes platforms case-insensitively", () => {
    expect(isKnownEmbedLinkType("Spotify")).toBe(true);
    expect(isKnownEmbedLinkType("  youtube  ")).toBe(true);
    expect(isKnownEmbedLinkType("instagram")).toBe(true);
    expect(isKnownEmbedLinkType("bandcamp")).toBe(true);
    expect(isKnownEmbedLinkType("soundcloud")).toBe(true);
  });

  it("returns false for unknown types", () => {
    expect(isKnownEmbedLinkType("website")).toBe(false);
    expect(isKnownEmbedLinkType("tickets")).toBe(false);
    expect(isKnownEmbedLinkType("")).toBe(false);
  });
});

describe("embedUrlShapeRemedy", () => {
  it("returns specific copy for search URLs", () => {
    const msg = embedUrlShapeRemedy("spotify", "search_url");
    expect(msg).toContain("search URLs don't render");
  });

  it("mentions Spotify 22-char format on bad_id_format", () => {
    expect(embedUrlShapeRemedy("spotify", "bad_id_format")).toContain("22 base62");
  });
});
