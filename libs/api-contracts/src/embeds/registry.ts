/**
 * Single source of truth for embed providers. Every per-platform
 * switch (frontend iframe, entity-sheet priority, CLI audit, Zod
 * validator, charter docs) derives from this registry.
 */

export type EmbedCategory = "music" | "social";

export type EmbedUrlShapeFailure =
  | "search_url"
  | "wrong_host"
  | "wrong_path"
  | "bad_id_format"
  | "unparseable"
  | "share_url_not_embeddable";

export type EmbedUrlShapeResult =
  | { ok: true }
  | { ok: false; reason: EmbedUrlShapeFailure };

export const DEFAULT_IFRAME_ALLOW =
  "autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture";

/**
 * Responsive iframe wrapper. Bandcamp's big-artwork layout is a square
 * album cover (aspect 1:1) + a fixed-height player strip — it scales with
 * container width rather than a fixed pixel height. The renderer uses
 * `padding-bottom: <ratio>` for the square and `padding-top: <pad>` for
 * the player strip.
 */
export interface ResponsiveEmbedWrapper {
  readonly aspectPaddingBottom: string;
  readonly paddingTopPx: number;
  readonly maxWidthPx?: number;
}

export interface EmbedIframeSpec {
  readonly height: number;
  readonly allow?: string;
  readonly responsiveWrapper?: ResponsiveEmbedWrapper;
}

export interface EmbedProvider<Id extends string = string> {
  readonly id: Id;
  readonly displayName: string;
  readonly category: EmbedCategory;
  /** 1 = preferred within category; resolves ties for single-slot renders. */
  readonly priorityInCategory: number;
  /** Canonical-URL shape for entity `links[].url`. */
  readonly canonicalShape: {
    validate: (parsed: URL) => EmbedUrlShapeResult;
    remedy: (reason: EmbedUrlShapeFailure) => string;
  };
  /**
   * Event-level iframe embed. Absent = entity-link-only provider
   * (e.g. Instagram).
   */
  readonly embed?: {
    /**
     * Turn a user-supplied URL into an iframe src. Returns null when the URL
     * is ours but not directly embeddable (e.g. Bandcamp share URL).
     */
    toEmbedUrl: (url: string) => string | null;
    iframe: EmbedIframeSpec;
    /** Override of canonical validation when used as event-embed. */
    validate?: (parsed: URL) => EmbedUrlShapeResult;
    /** Override of canonical remedy when used as event-embed. */
    remedy?: (reason: EmbedUrlShapeFailure) => string;
    /**
     * Render this provider on the entity sheet? Default true.
     * YouTube opts out because a 16:9 video dominates the sheet.
     */
    renderOnEntitySheet?: boolean;
    /** Optional entity-sheet height override. Default uses `iframe.height`. */
    entitySheetHeight?: number;
  };
  /** Liveness probe endpoint (oEmbed). Absent = skip probing. */
  readonly probe?: (url: string) => { url: string; method: "GET" | "HEAD" };
  /** One-line narrative shown on `/dev` under the priority list. */
  readonly charterBlurb: string;
  /** Placeholder / error hint for the CLI and editor. */
  readonly inputHint?: string;
}

// -- Shared helpers ----------------------------------------------------------

/** Drop the optional `www.` prefix so bare-host registry entries compare cleanly. */
function stripWww(host: string): string {
  return host.replace(/^www\./, "");
}

// -- Shared regex primitives -------------------------------------------------

const SPOTIFY_RESOURCE = /^\/(artist|album|track|playlist|episode|show)\/([A-Za-z0-9]+)\/?$/;
const YOUTUBE_VIDEO_ID = /^[\w-]{11}$/;
const YOUTUBE_CHANNEL_ID = /^UC[\w-]{22}$/;
const YOUTUBE_HANDLE = /^@[\w.-]{1,30}$/;
const SOUNDCLOUD_USER_OR_TRACK = /^\/[\w-]+(?:\/[\w-]+){0,2}\/?$/;
const BANDCAMP_CANONICAL_PATH = /^\/(track|album)\/[\w-]+\/?$/;
const INSTAGRAM_PATH = /^\/[\w.]{1,30}\/?$/;

const REMEDY_MESSAGES: Record<EmbedUrlShapeFailure, (name: string) => string> = {
  search_url: (name) =>
    `${name} search URLs don't render in the embed; paste the canonical artist/album/track URL instead.`,
  wrong_host: (name) => `This isn't a canonical ${name} URL (wrong host).`,
  wrong_path: (name) =>
    `This ${name} URL isn't in the form the embed renderer expects.`,
  bad_id_format: (name) =>
    `The ${name} ID in this URL doesn't match the expected format.`,
  share_url_not_embeddable: (name) =>
    `This ${name} URL isn't directly embeddable.`,
  unparseable: (name) => `Unparseable ${name} URL.`,
};

function defaultRemedy(name: string, reason: EmbedUrlShapeFailure): string {
  return REMEDY_MESSAGES[reason](name);
}

// -- Providers ---------------------------------------------------------------

const bandcamp: EmbedProvider<"bandcamp"> = {
  id: "bandcamp",
  displayName: "Bandcamp",
  category: "music",
  priorityInCategory: 1,
  canonicalShape: {
    validate(parsed) {
      if (!parsed.hostname.endsWith(".bandcamp.com")) {
        return { ok: false, reason: "wrong_host" };
      }
      if (!BANDCAMP_CANONICAL_PATH.test(parsed.pathname)) {
        return { ok: false, reason: "wrong_path" };
      }
      return { ok: true };
    },
    remedy: (reason) => defaultRemedy("Bandcamp", reason),
  },
  embed: {
    // Normalise to Bandcamp's big-artwork layout: square album cover +
    // 120px player strip. The responsive wrapper below sizes the iframe
    // accordingly. Accept both `bandcamp.com` and `www.bandcamp.com`
    // hosts — Bandcamp's Share / Embed panel sometimes surfaces the
    // www-prefixed form.
    toEmbedUrl(url) {
      const trimmed = url.trim();
      if (!/^https:\/\/(?:www\.)?bandcamp\.com\/EmbeddedPlayer\//i.test(trimmed)) {
        return null;
      }
      const match = trimmed.match(/\/(album|track)=(\d+)/i);
      if (!match) return null;
      const [, kind, id] = match;
      return `https://bandcamp.com/EmbeddedPlayer/${kind}=${id}/size=large/bgcol=ffffff/linkcol=333333/tracklist=false/transparent=true/`;
    },
    // Fallback height for consumers that don't render the responsive
    // wrapper (e.g. entity sheet). Event-page renderer uses the wrapper.
    iframe: {
      height: 470,
      responsiveWrapper: {
        aspectPaddingBottom: "100%",
        paddingTopPx: 120,
        maxWidthPx: 700,
      },
    },
    // Entity links store the canonical artist/album share URL
    // (`<artist>.bandcamp.com/album|track/...`), which is not directly
    // embeddable — the EmbeddedPlayer URL is event-level. Opt out so
    // `pickBestEmbed({ entitySheet: true })` falls through to Spotify /
    // SoundCloud instead of ranking Bandcamp first and silently
    // returning null.
    renderOnEntitySheet: false,
    validate(parsed) {
      // `www.bandcamp.com` would otherwise fail the exact-host check and
      // suffix-match `.bandcamp.com`, misclassifying a valid embed URL
      // as an artist share URL.
      const host = stripWww(parsed.hostname);
      if (host === "bandcamp.com") {
        if (!parsed.pathname.startsWith("/EmbeddedPlayer/")) {
          return { ok: false, reason: "wrong_path" };
        }
        if (!/\/(album|track)=\d+/i.test(parsed.pathname)) {
          return { ok: false, reason: "bad_id_format" };
        }
        return { ok: true };
      }
      if (host.endsWith(".bandcamp.com")) {
        return { ok: false, reason: "share_url_not_embeddable" };
      }
      return { ok: false, reason: "wrong_host" };
    },
    remedy(reason) {
      if (reason === "share_url_not_embeddable") {
        return "Bandcamp share URLs aren't embeddable as-is. Open the album/track page, click Share / Embed, copy the iframe src (looks like https://bandcamp.com/EmbeddedPlayer/album=12345/...), and paste that.";
      }
      return defaultRemedy("Bandcamp", reason);
    },
  },
  charterBlurb:
    "Preferred for DIY/indie/experimental artists whose primary distribution is Bandcamp. Requires the Share / Embed URL (bandcamp.com/EmbeddedPlayer/...), not the artist share link.",
  inputHint:
    "Paste the Bandcamp Share / Embed URL (bandcamp.com/EmbeddedPlayer/...), not the artist share link.",
  // Bandcamp doesn't expose oEmbed; HEAD on the canonical URL returns
  // 200 for live releases and 404 for removed/private ones — enough to
  // catch fabricated album IDs at the same gate as the other music
  // platforms. The probe handles both the EmbeddedPlayer event-level URL
  // and the artist share URL used in entity links.
  probe: (url) => ({ url, method: "HEAD" }),
};

const spotify: EmbedProvider<"spotify"> = {
  id: "spotify",
  displayName: "Spotify",
  category: "music",
  priorityInCategory: 2,
  canonicalShape: {
    validate(parsed) {
      if (parsed.hostname !== "open.spotify.com") {
        return { ok: false, reason: "wrong_host" };
      }
      const path = parsed.pathname.replace(/^\/intl-[a-z]{2}\//, "/");
      if (path.startsWith("/search")) return { ok: false, reason: "search_url" };
      const match = SPOTIFY_RESOURCE.exec(path);
      if (!match) return { ok: false, reason: "wrong_path" };
      if (match[2].length !== 22) return { ok: false, reason: "bad_id_format" };
      return { ok: true };
    },
    remedy(reason) {
      if (reason === "bad_id_format") {
        return "Spotify IDs must be exactly 22 base62 characters. Double-check the URL against the real artist/track page.";
      }
      return defaultRemedy("Spotify", reason);
    },
  },
  embed: {
    toEmbedUrl(url) {
      const match = url.match(
        /spotify\.com\/(?:embed\/)?(artist|track|album|playlist)\/([a-zA-Z0-9]+)/,
      );
      if (!match) return null;
      return `https://open.spotify.com/embed/${match[1]}/${match[2]}?utm_source=generator&theme=0`;
    },
    iframe: { height: 352 },
    entitySheetHeight: 152,
  },
  probe: (url) => ({
    url: `https://open.spotify.com/oembed?url=${encodeURIComponent(url)}`,
    method: "GET",
  }),
  charterBlurb:
    "The default when the headliner has active Spotify presence — recent releases or monthly listeners. Covers most artist embeds.",
};

const soundcloud: EmbedProvider<"soundcloud"> = {
  id: "soundcloud",
  displayName: "SoundCloud",
  category: "music",
  priorityInCategory: 3,
  canonicalShape: {
    validate(parsed) {
      if (stripWww(parsed.hostname) !== "soundcloud.com") {
        return { ok: false, reason: "wrong_host" };
      }
      if (parsed.pathname.startsWith("/search")) {
        return { ok: false, reason: "search_url" };
      }
      if (!SOUNDCLOUD_USER_OR_TRACK.test(parsed.pathname)) {
        return { ok: false, reason: "wrong_path" };
      }
      return { ok: true };
    },
    remedy: (reason) => defaultRemedy("SoundCloud", reason),
  },
  embed: {
    toEmbedUrl(url) {
      const embedMatch = url.match(/w\.soundcloud\.com\/player\/\?url=([^&]+)/);
      if (embedMatch) return url;
      const scMatch = url.match(
        /soundcloud\.com\/([a-zA-Z0-9_-]+(?:\/(?:sets\/)?[a-zA-Z0-9_-]+)?)/,
      );
      if (!scMatch) return null;
      return `https://w.soundcloud.com/player/?url=${encodeURIComponent(
        `https://soundcloud.com/${scMatch[1]}`,
      )}&color=%23704214&auto_play=false&hide_related=true&show_comments=false&show_user=true&show_reposts=false&show_teaser=false`;
    },
    iframe: { height: 166 },
  },
  probe: (url) => ({
    url: `https://soundcloud.com/oembed?format=json&url=${encodeURIComponent(url)}`,
    method: "GET",
  }),
  charterBlurb:
    "DJ/club acts, SoundCloud-primary artists, or when Spotify has no usable artist page.",
};

const youtube: EmbedProvider<"youtube"> = {
  id: "youtube",
  displayName: "YouTube",
  category: "music",
  priorityInCategory: 4,
  canonicalShape: {
    validate(parsed) {
      const host = stripWww(parsed.hostname);
      if (host === "youtu.be") {
        const id = parsed.pathname.replace(/^\//, "").replace(/\/$/, "");
        if (!YOUTUBE_VIDEO_ID.test(id)) return { ok: false, reason: "bad_id_format" };
        return { ok: true };
      }
      if (host !== "youtube.com" && host !== "music.youtube.com") {
        return { ok: false, reason: "wrong_host" };
      }
      if (parsed.pathname.startsWith("/results")) {
        return { ok: false, reason: "search_url" };
      }
      if (parsed.pathname === "/watch") {
        const v = parsed.searchParams.get("v") ?? "";
        if (!YOUTUBE_VIDEO_ID.test(v)) return { ok: false, reason: "bad_id_format" };
        return { ok: true };
      }
      if (parsed.pathname.startsWith("/embed/")) {
        const id = parsed.pathname.slice("/embed/".length).replace(/\/$/, "");
        if (!YOUTUBE_VIDEO_ID.test(id)) return { ok: false, reason: "bad_id_format" };
        return { ok: true };
      }
      if (parsed.pathname.startsWith("/channel/")) {
        const id = parsed.pathname.slice("/channel/".length).replace(/\/$/, "");
        if (!YOUTUBE_CHANNEL_ID.test(id)) return { ok: false, reason: "bad_id_format" };
        return { ok: true };
      }
      if (parsed.pathname.startsWith("/@")) {
        const handle = parsed.pathname.replace(/\/$/, "").split("/")[1] ?? "";
        if (!YOUTUBE_HANDLE.test(handle)) return { ok: false, reason: "bad_id_format" };
        return { ok: true };
      }
      if (parsed.pathname.startsWith("/user/")) {
        const handle = parsed.pathname.slice("/user/".length).replace(/\/$/, "");
        if (!/^[\w-]{1,50}$/.test(handle)) return { ok: false, reason: "bad_id_format" };
        return { ok: true };
      }
      return { ok: false, reason: "wrong_path" };
    },
    remedy(reason) {
      if (reason === "bad_id_format") {
        return "YouTube video IDs are 11 characters; channel IDs start with UC followed by 22 characters.";
      }
      return defaultRemedy("YouTube", reason);
    },
  },
  embed: {
    toEmbedUrl(url) {
      const watchMatch = url.match(
        /youtube\.com\/watch\?(?:[^&]*&)*v=([a-zA-Z0-9_-]{11})/,
      );
      if (watchMatch) return `https://www.youtube.com/embed/${watchMatch[1]}`;
      const shortMatch = url.match(/youtu\.be\/([a-zA-Z0-9_-]{11})/);
      if (shortMatch) return `https://www.youtube.com/embed/${shortMatch[1]}`;
      const embedMatch = url.match(/youtube\.com\/embed\/([a-zA-Z0-9_-]{11})/);
      if (embedMatch) return `https://www.youtube.com/embed/${embedMatch[1]}`;
      return null;
    },
    iframe: { height: 315 },
    // 16:9 video dominates the entity sheet — render YouTube on the event
    // page only.
    renderOnEntitySheet: false,
  },
  probe: (url) => ({
    url: `https://www.youtube.com/oembed?url=${encodeURIComponent(url)}&format=json`,
    method: "GET",
  }),
  charterBlurb:
    "Last resort for music embeds — use only when Bandcamp, Spotify, and SoundCloud all have no usable canonical page.",
};

const instagram: EmbedProvider<"instagram"> = {
  id: "instagram",
  displayName: "Instagram",
  category: "social",
  priorityInCategory: 1,
  canonicalShape: {
    validate(parsed) {
      const host = stripWww(parsed.hostname);
      if (host !== "instagram.com") return { ok: false, reason: "wrong_host" };
      if (parsed.pathname.startsWith("/explore")) {
        return { ok: false, reason: "search_url" };
      }
      if (!INSTAGRAM_PATH.test(parsed.pathname)) {
        return { ok: false, reason: "wrong_path" };
      }
      return { ok: true };
    },
    remedy: (reason) => defaultRemedy("Instagram", reason),
  },
  charterBlurb:
    "Entity link only — Instagram handles render as a social link on entity cards, not as an iframe.",
};

// -- Registry ----------------------------------------------------------------

export const EMBED_PROVIDERS = [bandcamp, spotify, soundcloud, youtube, instagram] as const;

export type RegisteredEmbedProvider = (typeof EMBED_PROVIDERS)[number];
export type KnownEmbedPlatform = RegisteredEmbedProvider["id"];

/** Tuple of platform ids usable as `embed_urls[].platform`. Narrow literal. */
export const EMBED_PLATFORMS = ["bandcamp", "spotify", "soundcloud", "youtube"] as const;
export type EmbedPlatform = (typeof EMBED_PLATFORMS)[number];

const PROVIDERS_BY_ID = new Map<KnownEmbedPlatform, RegisteredEmbedProvider>(
  EMBED_PROVIDERS.map((p) => [p.id, p]),
);

/** Music providers — used by the CLI's music-event audit rules. */
export const MUSIC_PROVIDER_IDS: ReadonlySet<KnownEmbedPlatform> = new Set(
  EMBED_PROVIDERS.filter((p) => p.category === "music").map((p) => p.id),
);

/**
 * Music platform IDs as an ordered tuple. Iteration order is the
 * registry's `priorityInCategory` (Bandcamp first, then Spotify,
 * SoundCloud, YouTube). Exposed for the CLI's per-provider coverage
 * audit, which iterates this list to compute populated/empty state.
 */
export const MUSIC_PLATFORMS = EMBED_PROVIDERS
  .filter((p) => p.category === "music")
  .sort((a, b) => a.priorityInCategory - b.priorityInCategory)
  .map((p) => p.id) as readonly KnownEmbedPlatform[];

// -- Lookups -----------------------------------------------------------------

export function getProvider(id: string): RegisteredEmbedProvider | null {
  return PROVIDERS_BY_ID.get(id as KnownEmbedPlatform) ?? null;
}

/**
 * A URL "belongs" to a provider when at least one of the provider's own
 * validators would classify it as anything other than `wrong_host`.
 * Routing on the provider's canonical rules (not a blanket `*.domain`
 * subdomain match) keeps detection consistent with `validateAsEntityLink`
 * / `validateAsEventEmbed` — a URL like `https://foo.spotify.com/...`
 * that the validator rejects as `wrong_host` must NOT detect as Spotify,
 * otherwise `resolveEmbed` would happily build an iframe src from it.
 */
function belongsToProvider(
  parsed: URL,
  provider: RegisteredEmbedProvider,
): boolean {
  const canonical = provider.canonicalShape.validate(parsed);
  if (canonical.ok || canonical.reason !== "wrong_host") return true;
  if (!provider.embed) return false;
  const embed = (provider.embed.validate ?? provider.canonicalShape.validate)(
    parsed,
  );
  return embed.ok || embed.reason !== "wrong_host";
}

/**
 * Detect which provider owns a URL by consulting the provider's own
 * canonical / embed validator (not a substring or subdomain match on
 * the URL). This matches what `validateAs*` later enforces, so callers
 * that successfully detect a provider can trust that validation won't
 * disagree on the host.
 */
export function detectEmbedProvider(url: string): RegisteredEmbedProvider | null {
  const trimmed = url.trim();
  if (!trimmed) return null;
  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return null;
  }
  // `validateAs*` calls `parseHttpsUrl`, which rejects non-https with
  // `wrong_host`. Mirror that here so `resolveEmbed` can't build an
  // iframe src from `ftp://open.spotify.com/...` etc. on edit/publish
  // paths that skip re-validation of embed URL shape.
  if (parsed.protocol !== "https:") return null;
  for (const p of EMBED_PROVIDERS) {
    if (belongsToProvider(parsed, p)) return p;
  }
  return null;
}

/** True if `type` names a provider shape-validated at the entity-link layer. */
export function isKnownEmbedLinkType(type: string): type is KnownEmbedPlatform {
  return PROVIDERS_BY_ID.has(type.trim().toLowerCase() as KnownEmbedPlatform);
}

// -- Validation --------------------------------------------------------------

function parseHttpsUrl(
  url: string,
):
  | { ok: true; url: URL }
  | { ok: false; result: EmbedUrlShapeResult } {
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return { ok: false, result: { ok: false, reason: "unparseable" } };
  }
  if (parsed.protocol !== "https:") {
    return { ok: false, result: { ok: false, reason: "wrong_host" } };
  }
  return { ok: true, url: parsed };
}

/** Validate a URL against the canonical (entity-link) shape for the given platform. */
export function validateAsEntityLink(
  url: string,
  platformId: string,
): EmbedUrlShapeResult {
  const provider = getProvider(platformId);
  if (!provider) return { ok: false, reason: "wrong_host" };
  const parsed = parseHttpsUrl(url);
  if (!parsed.ok) return parsed.result;
  return provider.canonicalShape.validate(parsed.url);
}

/**
 * Validate a URL as an event-level `embed_urls[]` entry. Falls back to the
 * canonical validator when the provider doesn't define an embed-specific
 * override. Bandcamp uses this to reject share URLs.
 */
export function validateAsEventEmbed(
  url: string,
  platformId: string,
): EmbedUrlShapeResult {
  const provider = getProvider(platformId);
  if (!provider?.embed) return { ok: false, reason: "wrong_host" };
  const parsed = parseHttpsUrl(url);
  if (!parsed.ok) return parsed.result;
  const validator = provider.embed.validate ?? provider.canonicalShape.validate;
  return validator(parsed.url);
}

/** Remedy message for a shape failure, scoped to where the URL appears. */
export function embedUrlShapeRemedyFor(
  platformId: string,
  reason: EmbedUrlShapeFailure,
  context: "entity_link" | "event_embed",
): string {
  const provider = getProvider(platformId);
  if (!provider) return defaultRemedy(platformId, reason);
  if (context === "event_embed" && provider.embed?.remedy) {
    return provider.embed.remedy(reason);
  }
  return provider.canonicalShape.remedy(reason);
}

// -- Resolve (frontend render) -----------------------------------------------

/** A provider guaranteed to have an `embed` block (the one `resolveEmbed` returns). */
export type EmbeddableProvider = RegisteredEmbedProvider & {
  id: EmbedPlatform;
  embed: NonNullable<RegisteredEmbedProvider["embed"]>;
};

export type ResolvedEmbed = {
  /** Original URL the user supplied (stored as-is). */
  url: string;
  /** Iframe src to render. */
  src: string;
  provider: EmbeddableProvider;
};

/**
 * Resolve a URL to `{ src, provider }` for iframe rendering. Returns null
 * when the URL is unknown or the provider can't derive an iframe src
 * (e.g. Bandcamp share URL).
 */
export function resolveEmbed(url: string): ResolvedEmbed | null {
  const provider = detectEmbedProvider(url);
  if (!provider?.embed) return null;
  const src = provider.embed.toEmbedUrl(url);
  if (!src) return null;
  return { url, src, provider: provider as EmbeddableProvider };
}

// -- Prose helpers -----------------------------------------------------------

function selectProviders(
  filter?: (p: RegisteredEmbedProvider) => boolean,
): readonly RegisteredEmbedProvider[] {
  return filter
    ? EMBED_PROVIDERS.filter(filter)
    : EMBED_PROVIDERS.filter((p) => Boolean(p.embed));
}

/**
 * Render a natural-language list of provider display names, e.g.
 *   describeProviders()                          → "Bandcamp, Spotify, SoundCloud, or YouTube"
 *   describeProviders({ conjunction: "and" })    → "…, and YouTube"
 */
export function describeProviders(
  opts: {
    filter?: (p: RegisteredEmbedProvider) => boolean;
    conjunction?: "or" | "and";
  } = {},
): string {
  const names = selectProviders(opts.filter).map((p) => p.displayName);
  if (names.length === 0) return "";
  const formatter = new Intl.ListFormat("en", {
    type: opts.conjunction === "and" ? "conjunction" : "disjunction",
  });
  return formatter.format(names);
}

/** Slash-joined provider list — for short inline copy. */
export function describeProvidersSlashed(
  filter?: (p: RegisteredEmbedProvider) => boolean,
): string {
  return selectProviders(filter).map((p) => p.displayName).join(" / ");
}

// -- Priority selection ------------------------------------------------------

export type PickBestEmbedOptions = {
  category?: EmbedCategory;
  /** Restrict to providers whose `embed.renderOnEntitySheet !== false`. */
  entitySheet?: boolean;
};

/**
 * Given a list of candidate URLs, return the one whose provider ranks
 * highest by `priorityInCategory`, filtered by the options. Ties broken
 * by registry order. Null when no URL resolves to an embeddable provider.
 */
export function pickBestEmbed(
  urls: readonly string[],
  opts: PickBestEmbedOptions = {},
): ResolvedEmbed | null {
  const resolved = urls
    .map((u) => resolveEmbed(u))
    .filter((r): r is ResolvedEmbed => r !== null)
    .filter((r) => (opts.category ? r.provider.category === opts.category : true))
    .filter((r) =>
      opts.entitySheet ? r.provider.embed?.renderOnEntitySheet !== false : true,
    );
  if (resolved.length === 0) return null;
  resolved.sort(
    (a, b) => a.provider.priorityInCategory - b.provider.priorityInCategory,
  );
  return resolved[0];
}

// -- Probing (CLI liveness) --------------------------------------------------

export function embedProbeEndpoint(
  url: string,
  platformId: string,
): { url: string; method: "GET" | "HEAD" } | null {
  const provider = getProvider(platformId);
  if (!provider?.probe) return null;
  return provider.probe(url);
}
