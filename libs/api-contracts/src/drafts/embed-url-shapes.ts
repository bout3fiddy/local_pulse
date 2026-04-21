/**
 * Canonical-URL shape validation for embed_urls[] and entities[].links[].
 *
 * Haiku agents invented 22-char base62 Spotify IDs, pasted search URLs
 * (`open.spotify.com/search/...`) as placeholders, and stuffed `watch?v=`
 * slugs with wrong lengths. This module enforces canonical shapes *before*
 * anything hits the network (Fix 1 in the data-integrity plan). Live
 * URL-existence probing is a separate layer (see the CLI audit's
 * `auditEmbedUrlLiveness`).
 *
 * `validateEmbedUrlShape` is deliberately forgiving of query strings and
 * trailing slashes (share links copy with `?si=...`) but strict on path
 * and ID format so invented IDs fail here.
 */
export type KnownEmbedPlatform =
  | "spotify"
  | "soundcloud"
  | "youtube"
  | "bandcamp"
  | "instagram";

export type EmbedUrlShapeFailure =
  | "search_url"
  | "wrong_host"
  | "wrong_path"
  | "bad_id_format"
  | "unparseable";

export type EmbedUrlShapeResult =
  | { ok: true }
  | { ok: false; reason: EmbedUrlShapeFailure };

// Spotify: canonical `/{artist|album|track|playlist|episode|show}/<22 base62>`.
// Reject `/search/`, `/user/...` without a trailing resource, and anything
// with an ID that isn't exactly 22 base62 chars.
const SPOTIFY_RESOURCE = /^\/(artist|album|track|playlist|episode|show)\/([A-Za-z0-9]+)\/?$/;

// YouTube: `/watch?v=<11>`, `/embed/<11>`, `/channel/UC<22>`, or `/@handle`.
// youtu.be short links: `/<11>`.
const YOUTUBE_VIDEO_ID = /^[\w-]{11}$/;
const YOUTUBE_CHANNEL_ID = /^UC[\w-]{22}$/;
const YOUTUBE_HANDLE = /^@[\w.-]{1,30}$/;

// SoundCloud: `/user` or `/user/track-slug` or `/user/sets/playlist`.
// Must not be a search URL.
const SOUNDCLOUD_USER_OR_TRACK = /^\/[\w-]+(?:\/[\w-]+){0,2}\/?$/;

// Bandcamp: `https://<artist>.bandcamp.com/(track|album)/<slug>`.
const BANDCAMP_PATH = /^\/(track|album)\/[\w-]+\/?$/;

// Instagram: `/<handle>` (letters, digits, dot, underscore).
const INSTAGRAM_PATH = /^\/[\w.]{1,30}\/?$/;

/** True if `type` (on an entity link) is a platform we shape-validate. */
export function isKnownEmbedLinkType(type: string): type is KnownEmbedPlatform {
  const t = type.trim().toLowerCase();
  return (
    t === "spotify" ||
    t === "soundcloud" ||
    t === "youtube" ||
    t === "bandcamp" ||
    t === "instagram"
  );
}

/**
 * Shape-validate `url` against the canonical pattern for `platform`.
 *
 * Returns `{ ok: false, reason: 'search_url' }` specifically when the URL
 * is a provider search page — callers can surface a distinct remedy
 * ("paste the canonical artist/album/track URL, not a search result").
 */
export function validateEmbedUrlShape(
  url: string,
  platform: KnownEmbedPlatform,
): EmbedUrlShapeResult {
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return { ok: false, reason: "unparseable" };
  }
  if (parsed.protocol !== "https:") return { ok: false, reason: "wrong_host" };

  switch (platform) {
    case "spotify":
      return validateSpotify(parsed);
    case "youtube":
      return validateYoutube(parsed);
    case "soundcloud":
      return validateSoundcloud(parsed);
    case "bandcamp":
      return validateBandcamp(parsed);
    case "instagram":
      return validateInstagram(parsed);
  }
}

function validateSpotify(parsed: URL): EmbedUrlShapeResult {
  if (parsed.hostname !== "open.spotify.com") return { ok: false, reason: "wrong_host" };
  // Strip locale prefix (`/intl-nl/artist/...`) if present.
  const path = parsed.pathname.replace(/^\/intl-[a-z]{2}\//, "/");
  if (path.startsWith("/search")) return { ok: false, reason: "search_url" };
  const match = SPOTIFY_RESOURCE.exec(path);
  if (!match) return { ok: false, reason: "wrong_path" };
  const id = match[2];
  // Spotify IDs are exactly 22 base62 chars.
  if (id.length !== 22) return { ok: false, reason: "bad_id_format" };
  return { ok: true };
}

function validateYoutube(parsed: URL): EmbedUrlShapeResult {
  const host = parsed.hostname.replace(/^www\./, "");
  if (host === "youtu.be") {
    const id = parsed.pathname.replace(/^\//, "").replace(/\/$/, "");
    if (!YOUTUBE_VIDEO_ID.test(id)) return { ok: false, reason: "bad_id_format" };
    return { ok: true };
  }
  if (host !== "youtube.com" && host !== "music.youtube.com") {
    return { ok: false, reason: "wrong_host" };
  }
  if (parsed.pathname.startsWith("/results")) return { ok: false, reason: "search_url" };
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
  // Legacy /user/<handle> channel pages.
  if (parsed.pathname.startsWith("/user/")) {
    const handle = parsed.pathname.slice("/user/".length).replace(/\/$/, "");
    if (!/^[\w-]{1,50}$/.test(handle)) return { ok: false, reason: "bad_id_format" };
    return { ok: true };
  }
  return { ok: false, reason: "wrong_path" };
}

function validateSoundcloud(parsed: URL): EmbedUrlShapeResult {
  if (parsed.hostname.replace(/^www\./, "") !== "soundcloud.com") {
    return { ok: false, reason: "wrong_host" };
  }
  if (parsed.pathname.startsWith("/search")) return { ok: false, reason: "search_url" };
  if (!SOUNDCLOUD_USER_OR_TRACK.test(parsed.pathname)) {
    return { ok: false, reason: "wrong_path" };
  }
  return { ok: true };
}

function validateBandcamp(parsed: URL): EmbedUrlShapeResult {
  if (!parsed.hostname.endsWith(".bandcamp.com")) {
    return { ok: false, reason: "wrong_host" };
  }
  if (!BANDCAMP_PATH.test(parsed.pathname)) {
    return { ok: false, reason: "wrong_path" };
  }
  return { ok: true };
}

function validateInstagram(parsed: URL): EmbedUrlShapeResult {
  const host = parsed.hostname.replace(/^www\./, "");
  if (host !== "instagram.com") return { ok: false, reason: "wrong_host" };
  if (parsed.pathname.startsWith("/explore")) return { ok: false, reason: "search_url" };
  if (!INSTAGRAM_PATH.test(parsed.pathname)) {
    return { ok: false, reason: "wrong_path" };
  }
  return { ok: true };
}

/** Human-readable remedy for a shape failure. Used by CLI audit copy. */
export function embedUrlShapeRemedy(
  platform: KnownEmbedPlatform,
  reason: EmbedUrlShapeFailure,
): string {
  if (reason === "search_url") {
    return `${platform} search URLs don't render in the embed; paste the canonical artist/album/track URL instead.`;
  }
  if (reason === "wrong_host") {
    return `This isn't a canonical ${platform} URL (wrong host).`;
  }
  if (reason === "wrong_path") {
    return `This ${platform} URL isn't in the form the embed renderer expects.`;
  }
  if (reason === "bad_id_format") {
    if (platform === "spotify") {
      return "Spotify IDs must be exactly 22 base62 characters. Double-check the URL against the real artist/track page.";
    }
    if (platform === "youtube") {
      return "YouTube video IDs are 11 characters; channel IDs start with UC followed by 22 characters.";
    }
    return `The ${platform} ID in this URL doesn't match the expected format.`;
  }
  return `Unparseable URL.`;
}
