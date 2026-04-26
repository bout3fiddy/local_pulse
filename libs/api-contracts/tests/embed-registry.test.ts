import { describe, expect, it } from "bun:test";

import {
  DEFAULT_IFRAME_ALLOW,
  describeProviders,
  describeProvidersSlashed,
  detectEmbedProvider,
  embedProbeEndpoint,
  embedUrlShapeRemedyFor,
  EMBED_PLATFORMS,
  EMBED_PROVIDERS,
  getProvider,
  isKnownEmbedLinkType,
  MUSIC_PROVIDER_IDS,
  pickBestEmbed,
  resolveEmbed,
  validateAsEntityLink,
  validateAsEventEmbed,
} from "../src/embeds/registry";

// ---------------------------------------------------------------------------
// Registry shape
// ---------------------------------------------------------------------------

describe("EMBED_PLATFORMS / EMBED_PROVIDERS", () => {
  it("tuple and registry agree on event-embed providers", () => {
    for (const id of EMBED_PLATFORMS) {
      const p = getProvider(id);
      expect(p).not.toBeNull();
      expect(p?.embed).toBeDefined();
    }
  });

  it("includes Bandcamp as a music provider with priority 1", () => {
    const bandcamp = getProvider("bandcamp");
    expect(bandcamp?.category).toBe("music");
    expect(bandcamp?.priorityInCategory).toBe(1);
  });

  it("music providers are registered in priority order Bandcamp < Spotify < SoundCloud < YouTube", () => {
    const musicIds = [...EMBED_PROVIDERS]
      .filter((p) => p.category === "music")
      .sort((a, b) => a.priorityInCategory - b.priorityInCategory)
      .map((p) => p.id);
    expect(musicIds).toEqual(["bandcamp", "spotify", "soundcloud", "youtube"]);
  });

  it("MUSIC_PROVIDER_IDS contains exactly the 4 music providers", () => {
    expect([...MUSIC_PROVIDER_IDS].sort()).toEqual(
      ["bandcamp", "soundcloud", "spotify", "youtube"],
    );
  });

  it("DEFAULT_IFRAME_ALLOW carries the standard media permissions", () => {
    for (const perm of ["autoplay", "encrypted-media", "fullscreen", "picture-in-picture"]) {
      expect(DEFAULT_IFRAME_ALLOW).toContain(perm);
    }
  });
});

// ---------------------------------------------------------------------------
// detectEmbedProvider
// ---------------------------------------------------------------------------

describe("detectEmbedProvider", () => {
  it("matches Bandcamp share URLs", () => {
    expect(detectEmbedProvider("https://alkerdeel.bandcamp.com/album/x")?.id).toBe(
      "bandcamp",
    );
  });

  it("matches Bandcamp EmbeddedPlayer URLs", () => {
    expect(
      detectEmbedProvider("https://bandcamp.com/EmbeddedPlayer/album=12345/")?.id,
    ).toBe("bandcamp");
  });

  it("matches Spotify, SoundCloud, YouTube, Instagram", () => {
    expect(detectEmbedProvider("https://open.spotify.com/artist/x")?.id).toBe("spotify");
    expect(detectEmbedProvider("https://soundcloud.com/foo")?.id).toBe("soundcloud");
    expect(detectEmbedProvider("https://youtu.be/dQw4w9WgXcQ")?.id).toBe("youtube");
    expect(detectEmbedProvider("https://www.instagram.com/foo/")?.id).toBe("instagram");
  });

  it("returns null for unknown URLs and empties", () => {
    expect(detectEmbedProvider("https://vimeo.com/1")).toBeNull();
    expect(detectEmbedProvider("")).toBeNull();
    expect(detectEmbedProvider("   ")).toBeNull();
  });

  // Regression: a substring check against the full URL misclassified
  // typo-squatted and attacker-controlled hosts as supported providers,
  // which then flowed into resolveEmbed / schema validation.
  it("does not misclassify typo-squatted or attacker-controlled hosts", () => {
    expect(detectEmbedProvider("https://notspotify.com/artist/x")).toBeNull();
    expect(detectEmbedProvider("https://notsoundcloud.com/foo")).toBeNull();
    expect(detectEmbedProvider("https://bandcamp.com.attacker.com/")).toBeNull();
    expect(detectEmbedProvider("https://youtube.com.evil.com/")).toBeNull();
  });

  // Regression: detection used to accept any subdomain of a provider
  // (e.g. `foo.spotify.com`), but the validators only accept each
  // provider's canonical host (e.g. `open.spotify.com`). That gap let
  // `resolveEmbed` build an iframe src from URLs the schema later
  // rejects as `wrong_host`. Detection now consults the provider's own
  // canonical / embed validator, so it agrees with `validateAs*`.
  it("rejects non-canonical subdomains for host-anchored providers", () => {
    expect(detectEmbedProvider("https://foo.spotify.com/artist/x")).toBeNull();
    expect(detectEmbedProvider("https://random.soundcloud.com/track")).toBeNull();
    expect(detectEmbedProvider("https://pictures.instagram.com/foo/")).toBeNull();
  });

  it("still accepts Bandcamp artist subdomains as share URLs", () => {
    // Bandcamp's canonical validator explicitly allows `<artist>.bandcamp.com`.
    expect(
      detectEmbedProvider("https://artist.bandcamp.com/album/foo")?.id,
    ).toBe("bandcamp");
  });

  it("returns null for unparseable input", () => {
    expect(detectEmbedProvider("not a url")).toBeNull();
  });

  // Regression: the validators use `parseHttpsUrl` which rejects
  // non-https with `wrong_host`. Detection must match so `resolveEmbed`
  // can't build an iframe src from an `ftp://` / `ws://` / `http://`
  // URL that would fail schema validation.
  it("rejects non-https schemes so detection matches validation", () => {
    expect(
      detectEmbedProvider(
        "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi",
      )?.id,
    ).toBe("spotify");
    expect(
      detectEmbedProvider(
        "ftp://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi",
      ),
    ).toBeNull();
    expect(
      detectEmbedProvider(
        "http://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi",
      ),
    ).toBeNull();
    expect(
      detectEmbedProvider("ws://open.spotify.com/artist/abc"),
    ).toBeNull();
  });
});

// ---------------------------------------------------------------------------
// validateAsEntityLink — ported from the deleted embed-url-shapes.test.ts
// ---------------------------------------------------------------------------

describe("validateAsEntityLink / spotify", () => {
  it("accepts canonical artist URL", () => {
    expect(
      validateAsEntityLink("https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi", "spotify"),
    ).toEqual({ ok: true });
  });

  it("accepts album, track, playlist, episode, show paths", () => {
    for (const kind of ["album", "track", "playlist", "episode", "show"]) {
      expect(
        validateAsEntityLink(
          `https://open.spotify.com/${kind}/4tZwfgrHOc3mvqYlEYSvVi`,
          "spotify",
        ),
      ).toEqual({ ok: true });
    }
  });

  it("accepts URL with trailing query string (share link)", () => {
    expect(
      validateAsEntityLink(
        "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi?si=abc123",
        "spotify",
      ),
    ).toEqual({ ok: true });
  });

  it("accepts locale-prefixed URL (`/intl-nl/artist/...`)", () => {
    expect(
      validateAsEntityLink(
        "https://open.spotify.com/intl-nl/artist/4tZwfgrHOc3mvqYlEYSvVi",
        "spotify",
      ),
    ).toEqual({ ok: true });
  });

  it("rejects search URL", () => {
    expect(
      validateAsEntityLink("https://open.spotify.com/search/Alkerdeel", "spotify"),
    ).toEqual({ ok: false, reason: "search_url" });
  });

  it("rejects wrong host", () => {
    expect(
      validateAsEntityLink("https://spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi", "spotify"),
    ).toEqual({ ok: false, reason: "wrong_host" });
  });

  it("rejects bad ID length (21 chars)", () => {
    expect(
      validateAsEntityLink("https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvV", "spotify"),
    ).toEqual({ ok: false, reason: "bad_id_format" });
  });

  it("rejects bad ID length (23 chars)", () => {
    expect(
      validateAsEntityLink("https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVii", "spotify"),
    ).toEqual({ ok: false, reason: "bad_id_format" });
  });

  it("rejects wrong path segment", () => {
    expect(
      validateAsEntityLink("https://open.spotify.com/user/foo", "spotify"),
    ).toEqual({ ok: false, reason: "wrong_path" });
  });

  it("rejects non-https", () => {
    expect(
      validateAsEntityLink("http://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi", "spotify"),
    ).toEqual({ ok: false, reason: "wrong_host" });
  });

  it("shape-accepts the fabricated Sum 41 ID (resource check is a separate layer)", () => {
    expect(
      validateAsEntityLink("https://open.spotify.com/artist/0e7UwJLbJqc4Gxl3fesAfX", "spotify"),
    ).toEqual({ ok: true });
  });
});

describe("validateAsEntityLink / youtube", () => {
  it("accepts watch URL", () => {
    expect(validateAsEntityLink("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "youtube")).toEqual(
      { ok: true },
    );
  });

  it("accepts youtube.com without www", () => {
    expect(validateAsEntityLink("https://youtube.com/watch?v=dQw4w9WgXcQ", "youtube")).toEqual({
      ok: true,
    });
  });

  it("accepts embed URL", () => {
    expect(validateAsEntityLink("https://www.youtube.com/embed/dQw4w9WgXcQ", "youtube")).toEqual({
      ok: true,
    });
  });

  it("accepts youtu.be short link", () => {
    expect(validateAsEntityLink("https://youtu.be/dQw4w9WgXcQ", "youtube")).toEqual({ ok: true });
  });

  it("accepts channel URL with UC prefix", () => {
    expect(
      validateAsEntityLink(
        "https://www.youtube.com/channel/UC38IQsAvIsxxjztdMZQtwHA",
        "youtube",
      ),
    ).toEqual({ ok: true });
  });

  it("accepts @handle URL", () => {
    expect(validateAsEntityLink("https://www.youtube.com/@paledusk_1797", "youtube")).toEqual({
      ok: true,
    });
  });

  it("rejects search URL", () => {
    expect(
      validateAsEntityLink("https://www.youtube.com/results?search_query=foo", "youtube"),
    ).toEqual({ ok: false, reason: "search_url" });
  });

  it("rejects 10-char video id", () => {
    expect(validateAsEntityLink("https://www.youtube.com/watch?v=dQw4w9WgXc", "youtube")).toEqual({
      ok: false,
      reason: "bad_id_format",
    });
  });

  it("rejects channel id without UC prefix", () => {
    expect(
      validateAsEntityLink(
        "https://www.youtube.com/channel/XX38IQsAvIsxxjztdMZQtwHA",
        "youtube",
      ),
    ).toEqual({ ok: false, reason: "bad_id_format" });
  });

  it("rejects unrelated host", () => {
    expect(validateAsEntityLink("https://vimeo.com/123", "youtube")).toEqual({
      ok: false,
      reason: "wrong_host",
    });
  });
});

describe("validateAsEntityLink / soundcloud", () => {
  it("accepts user URL", () => {
    expect(validateAsEntityLink("https://soundcloud.com/skrillex", "soundcloud")).toEqual({
      ok: true,
    });
  });

  it("accepts track URL", () => {
    expect(validateAsEntityLink("https://soundcloud.com/skrillex/bangarang", "soundcloud")).toEqual(
      { ok: true },
    );
  });

  it("accepts sets URL", () => {
    expect(
      validateAsEntityLink("https://soundcloud.com/skrillex/sets/my-playlist", "soundcloud"),
    ).toEqual({ ok: true });
  });

  it("rejects search URL", () => {
    expect(validateAsEntityLink("https://soundcloud.com/search?q=alkerdeel", "soundcloud")).toEqual(
      { ok: false, reason: "search_url" },
    );
  });

  it("rejects wrong host", () => {
    expect(validateAsEntityLink("https://mixcloud.com/skrillex", "soundcloud")).toEqual({
      ok: false,
      reason: "wrong_host",
    });
  });
});

describe("validateAsEntityLink / bandcamp", () => {
  it("accepts track URL", () => {
    expect(
      validateAsEntityLink("https://alkerdeel.bandcamp.com/track/some-track", "bandcamp"),
    ).toEqual({ ok: true });
  });

  it("accepts album URL", () => {
    expect(
      validateAsEntityLink("https://alkerdeel.bandcamp.com/album/some-album", "bandcamp"),
    ).toEqual({ ok: true });
  });

  it("rejects artist-root URL (no track/album segment)", () => {
    expect(validateAsEntityLink("https://alkerdeel.bandcamp.com", "bandcamp")).toEqual({
      ok: false,
      reason: "wrong_path",
    });
  });

  it("rejects the apex host (share URLs require subdomain)", () => {
    expect(validateAsEntityLink("https://bandcamp.com/alkerdeel", "bandcamp")).toEqual({
      ok: false,
      reason: "wrong_host",
    });
  });
});

describe("validateAsEntityLink / instagram", () => {
  it("accepts handle URL", () => {
    expect(validateAsEntityLink("https://www.instagram.com/dehelling/", "instagram")).toEqual({
      ok: true,
    });
  });

  it("accepts without www", () => {
    expect(validateAsEntityLink("https://instagram.com/dehelling", "instagram")).toEqual({
      ok: true,
    });
  });

  it("rejects explore URL (search)", () => {
    expect(validateAsEntityLink("https://www.instagram.com/explore/tags/foo/", "instagram")).toEqual(
      { ok: false, reason: "search_url" },
    );
  });
});

describe("validateAsEntityLink / unparseable", () => {
  it("rejects non-URL input", () => {
    expect(validateAsEntityLink("not a url", "spotify")).toEqual({
      ok: false,
      reason: "unparseable",
    });
  });
});

// ---------------------------------------------------------------------------
// validateAsEventEmbed — distinct from entity-link for Bandcamp
// ---------------------------------------------------------------------------

describe("validateAsEventEmbed / bandcamp", () => {
  it("accepts EmbeddedPlayer URLs", () => {
    expect(
      validateAsEventEmbed(
        "https://bandcamp.com/EmbeddedPlayer/album=12345/size=large/",
        "bandcamp",
      ),
    ).toEqual({ ok: true });
  });

  it("rejects share URLs with a distinct share_url_not_embeddable reason", () => {
    expect(
      validateAsEventEmbed("https://alkerdeel.bandcamp.com/album/xyz", "bandcamp"),
    ).toEqual({ ok: false, reason: "share_url_not_embeddable" });
  });

  // Regression: the validator used to reject `www.bandcamp.com`
  // EmbeddedPlayer URLs with a misleading share_url_not_embeddable
  // message because `hostname === "bandcamp.com"` failed and
  // `.bandcamp.com` suffix-matched.
  it("accepts www-prefixed EmbeddedPlayer URLs", () => {
    expect(
      validateAsEventEmbed(
        "https://www.bandcamp.com/EmbeddedPlayer/album=12345/size=large/",
        "bandcamp",
      ),
    ).toEqual({ ok: true });
  });

  it("rejects non-bandcamp hosts as wrong_host", () => {
    expect(
      validateAsEventEmbed("https://example.com/embed/album=1", "bandcamp"),
    ).toEqual({ ok: false, reason: "wrong_host" });
  });

  it("share_url_not_embeddable remedy names Share / Embed", () => {
    const msg = embedUrlShapeRemedyFor("bandcamp", "share_url_not_embeddable", "event_embed");
    expect(msg).toMatch(/Share ?\/ ?Embed/i);
    expect(msg).toMatch(/EmbeddedPlayer/);
  });

  it("entity-link remedy for bandcamp does NOT mention Share / Embed", () => {
    const msg = embedUrlShapeRemedyFor("bandcamp", "wrong_host", "entity_link");
    expect(msg).not.toMatch(/EmbeddedPlayer/);
  });
});

describe("validateAsEventEmbed / non-bandcamp providers share canonical validator", () => {
  it("Spotify event-embed = Spotify entity-link (both accept share URLs)", () => {
    const url = "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi";
    expect(validateAsEntityLink(url, "spotify")).toEqual({ ok: true });
    expect(validateAsEventEmbed(url, "spotify")).toEqual({ ok: true });
  });
});

describe("validateAsEventEmbed / Instagram is entity-link-only", () => {
  it("rejects Instagram URLs as event embed (no embed block)", () => {
    expect(
      validateAsEventEmbed("https://www.instagram.com/foo/", "instagram"),
    ).toEqual({ ok: false, reason: "wrong_host" });
  });
});

// ---------------------------------------------------------------------------
// resolveEmbed
// ---------------------------------------------------------------------------

describe("resolveEmbed", () => {
  it("returns iframe src for Bandcamp EmbeddedPlayer URL with big-artwork responsive wrapper", () => {
    const r = resolveEmbed("https://bandcamp.com/EmbeddedPlayer/album=1/size=large/");
    expect(r?.provider.id).toBe("bandcamp");
    expect(r?.src).toContain("bandcamp.com/EmbeddedPlayer");
    expect(r?.provider.embed?.iframe.height).toBe(470);
    const wrapper = r?.provider.embed?.iframe.responsiveWrapper;
    expect(wrapper?.aspectPaddingBottom).toBe("100%");
    expect(wrapper?.paddingTopPx).toBe(120);
    expect(wrapper?.maxWidthPx).toBe(700);
  });

  it("normalises Bandcamp embed URL to the canonical big-artwork layout", () => {
    const r = resolveEmbed(
      "https://bandcamp.com/EmbeddedPlayer/album=1/size=small/artwork=big/tracklist=true/",
    );
    expect(r?.src).not.toContain("artwork=");
    expect(r?.src).toContain("tracklist=false");
    expect(r?.src).toContain("size=large");
    expect(r?.src).toContain("linkcol=333333");
    expect(r?.src).toContain("transparent=true");
    expect(r?.src).toContain("album=1");
  });

  // Regression: `toEmbedUrl` regex required a bare `bandcamp.com` host
  // and silently returned null on the www-prefixed form even though the
  // payload was a valid EmbeddedPlayer URL.
  it("normalises www-prefixed Bandcamp EmbeddedPlayer URLs", () => {
    const r = resolveEmbed(
      "https://www.bandcamp.com/EmbeddedPlayer/album=777/size=small/",
    );
    expect(r?.provider.id).toBe("bandcamp");
    expect(r?.src).toContain("album=777");
    expect(r?.src).toContain("size=large");
  });

  it("returns null for Bandcamp share URL (not directly embeddable)", () => {
    expect(resolveEmbed("https://alkerdeel.bandcamp.com/album/xyz")).toBeNull();
  });

  it("returns null for Instagram (entity-link-only, no embed block)", () => {
    expect(resolveEmbed("https://www.instagram.com/foo/")).toBeNull();
  });

  it("returns Spotify iframe src in open.spotify.com/embed form", () => {
    const r = resolveEmbed("https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi");
    expect(r?.src).toContain("open.spotify.com/embed/artist/");
    expect(r?.provider.embed?.iframe.height).toBe(352);
  });

  it("returns YouTube iframe src from youtu.be short link", () => {
    const r = resolveEmbed("https://youtu.be/dQw4w9WgXcQ");
    expect(r?.src).toBe("https://www.youtube.com/embed/dQw4w9WgXcQ");
    expect(r?.provider.embed?.iframe.height).toBe(315);
  });
});

// ---------------------------------------------------------------------------
// pickBestEmbed
// ---------------------------------------------------------------------------

describe("pickBestEmbed", () => {
  it("prefers Bandcamp over Spotify when both are present", () => {
    const best = pickBestEmbed(
      [
        "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi",
        "https://bandcamp.com/EmbeddedPlayer/album=1/",
      ],
      { category: "music" },
    );
    expect(best?.provider.id).toBe("bandcamp");
  });

  it("falls through to Spotify when only Spotify + YouTube are present", () => {
    const best = pickBestEmbed(
      [
        "https://youtu.be/dQw4w9WgXcQ",
        "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi",
      ],
      { category: "music" },
    );
    expect(best?.provider.id).toBe("spotify");
  });

  it("returns null when no URL resolves to an embeddable provider", () => {
    expect(pickBestEmbed(["https://vimeo.com/1"])).toBeNull();
    expect(pickBestEmbed(["https://alkerdeel.bandcamp.com/album/xyz"])).toBeNull();
  });

  it("entitySheet filter excludes YouTube", () => {
    const best = pickBestEmbed(
      [
        "https://youtu.be/dQw4w9WgXcQ",
        "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi",
      ],
      { category: "music", entitySheet: true },
    );
    expect(best?.provider.id).toBe("spotify");
  });

  it("entitySheet filter returns null when only YouTube is present", () => {
    const best = pickBestEmbed(
      ["https://youtu.be/dQw4w9WgXcQ"],
      { category: "music", entitySheet: true },
    );
    expect(best).toBeNull();
  });

  // Regression: entity links store canonical share URLs (not
  // EmbeddedPlayer URLs), so Bandcamp can't deliver an entity-sheet
  // iframe. Ranking it first would silently produce null and ignore the
  // other providers on the sheet. Opt Bandcamp out of `{entitySheet:
  // true}` so Spotify / SoundCloud win on entity sheets.
  it("entitySheet filter excludes Bandcamp so Spotify still renders", () => {
    const best = pickBestEmbed(
      [
        "https://alkerdeel.bandcamp.com/album/xyz",
        "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi",
      ],
      { category: "music", entitySheet: true },
    );
    expect(best?.provider.id).toBe("spotify");
  });

  // At the event level (no entitySheet filter), Bandcamp still wins
  // when the user supplies its EmbeddedPlayer URL — the priority-1
  // ranking is preserved where the URL is actually embeddable.
  it("event-level pickBestEmbed still prefers Bandcamp EmbeddedPlayer", () => {
    const best = pickBestEmbed(
      [
        "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi",
        "https://bandcamp.com/EmbeddedPlayer/album=1/",
      ],
      { category: "music" },
    );
    expect(best?.provider.id).toBe("bandcamp");
  });
});

// ---------------------------------------------------------------------------
// Prose helpers
// ---------------------------------------------------------------------------

describe("describeProviders", () => {
  it("lists event-embed providers by default", () => {
    expect(describeProviders()).toBe("Bandcamp, Spotify, SoundCloud, or YouTube");
  });

  it("supports 'and' conjunction", () => {
    expect(describeProviders({ conjunction: "and" })).toBe(
      "Bandcamp, Spotify, SoundCloud, and YouTube",
    );
  });

  it("filter narrows the list", () => {
    expect(describeProviders({ filter: (p) => p.id === "bandcamp" })).toBe("Bandcamp");
  });

  it("slashed form for compact inline copy", () => {
    expect(describeProvidersSlashed()).toBe("Bandcamp / Spotify / SoundCloud / YouTube");
  });
});

// ---------------------------------------------------------------------------
// Type guards + probes
// ---------------------------------------------------------------------------

describe("isKnownEmbedLinkType", () => {
  it("recognizes every registered provider case-insensitively", () => {
    for (const p of EMBED_PROVIDERS) {
      expect(isKnownEmbedLinkType(p.id)).toBe(true);
      expect(isKnownEmbedLinkType(`  ${p.id.toUpperCase()}  `)).toBe(true);
    }
  });

  it("returns false for unregistered types", () => {
    expect(isKnownEmbedLinkType("website")).toBe(false);
    expect(isKnownEmbedLinkType("tickets")).toBe(false);
    expect(isKnownEmbedLinkType("")).toBe(false);
  });
});

describe("embedProbeEndpoint", () => {
  it("returns Spotify oEmbed endpoint", () => {
    const e = embedProbeEndpoint("https://open.spotify.com/artist/x", "spotify");
    expect(e?.url).toContain("open.spotify.com/oembed");
    expect(e?.method).toBe("GET");
  });

  it("returns a HEAD probe for Bandcamp (canonical-URL liveness)", () => {
    const e = embedProbeEndpoint(
      "https://bandcamp.com/EmbeddedPlayer/album=1/",
      "bandcamp",
    );
    expect(e?.method).toBe("HEAD");
    expect(e?.url).toContain("bandcamp.com");
  });

  it("returns null for Instagram (no probe)", () => {
    expect(
      embedProbeEndpoint("https://www.instagram.com/foo/", "instagram"),
    ).toBeNull();
  });
});
