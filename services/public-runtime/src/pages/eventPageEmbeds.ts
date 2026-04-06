import type { EventDetail } from "@/types/event";

export const SPOTIFY_URL_RE = /https?:\/\/(?:open\.)?spotify\.com\/(?:embed\/)?(?:artist|track|album|playlist)\/[a-zA-Z0-9]+/;
export const SOUNDCLOUD_URL_RE = /https?:\/\/(?:w\.|www\.)?soundcloud\.com\/[^\s]+/;
export const YOUTUBE_URL_RE = /https?:\/\/(?:www\.)?(?:youtube\.com\/(?:watch|embed\/)|youtu\.be\/)/;

/** Build Spotify embed URL from an open.spotify.com URL. */
export function buildSpotifyEmbedUrl(url: string): string | null {
  const match = url.match(/spotify\.com\/(?:embed\/)?(artist|track|album|playlist)\/([a-zA-Z0-9]+)/);
  if (!match) return null;
  return `https://open.spotify.com/embed/${match[1]}/${match[2]}?utm_source=generator&theme=0`;
}

/** Build SoundCloud embed URL. */
export function buildSoundCloudEmbedUrl(url: string): string | null {
  // Already an embed URL
  const embedMatch = url.match(/w\.soundcloud\.com\/player\/\?url=([^&]+)/);
  if (embedMatch) return url;
  // Regular soundcloud URL
  const scMatch = url.match(/soundcloud\.com\/([a-zA-Z0-9_-]+(?:\/(?:sets\/)?[a-zA-Z0-9_-]+)?)/);
  if (!scMatch) return null;
  return `https://w.soundcloud.com/player/?url=${encodeURIComponent(`https://soundcloud.com/${scMatch[1]}`)}&color=%23704214&auto_play=false&hide_related=true&show_comments=false&show_user=true&show_reposts=false&show_teaser=false`;
}

/** Build YouTube embed URL from a youtube.com or youtu.be URL. */
export function buildYouTubeEmbedUrl(url: string): string | null {
  const watchMatch = url.match(/youtube\.com\/watch\?(?:[^&]*&)*v=([a-zA-Z0-9_-]{11})/);
  if (watchMatch) return `https://www.youtube.com/embed/${watchMatch[1]}`;
  const shortMatch = url.match(/youtu\.be\/([a-zA-Z0-9_-]{11})/);
  if (shortMatch) return `https://www.youtube.com/embed/${shortMatch[1]}`;
  const embedMatch = url.match(/youtube\.com\/embed\/([a-zA-Z0-9_-]{11})/);
  if (embedMatch) return `https://www.youtube.com/embed/${embedMatch[1]}`;
  return null;
}

/**
 * Extract the canonical (non-embed) Spotify URL from an embed or regular URL.
 * Returns e.g. "https://open.spotify.com/artist/abc123" or null.
 */
export function extractSpotifyCanonicalUrl(url: string): string | null {
  const m = url.match(
    /spotify\.com\/(?:embed\/)?(artist|track|album|playlist)\/([a-zA-Z0-9]+)/,
  );
  return m ? `https://open.spotify.com/${m[1]}/${m[2]}` : null;
}

/** Detect platform from a raw URL. */
export function detectEmbedPlatform(url: string): "spotify" | "soundcloud" | "youtube" | null {
  if (SPOTIFY_URL_RE.test(url)) return "spotify";
  if (SOUNDCLOUD_URL_RE.test(url)) return "soundcloud";
  if (YOUTUBE_URL_RE.test(url)) return "youtube";
  return null;
}

/** Validate a raw URL and return normalized `{ url, platform }` or null. */
export function resolveToEmbedUrl(rawUrl: string): { url: string; platform: string } | null {
  const platform = detectEmbedPlatform(rawUrl);
  if (!platform) return null;
  const builder = platform === "spotify" ? buildSpotifyEmbedUrl
    : platform === "soundcloud" ? buildSoundCloudEmbedUrl
    : buildYouTubeEmbedUrl;
  return builder(rawUrl) ? { url: rawUrl, platform } : null;
}

/** Check whether a URL is embeddable by any supported platform. */
function isEmbeddable(url: string): boolean {
  return !!(
    buildSpotifyEmbedUrl(url) ||
    buildSoundCloudEmbedUrl(url) ||
    buildYouTubeEmbedUrl(url)
  );
}

/**
 * Extract a single headline embed URL for the event page about section.
 * Entity sheets handle per-performer embeds independently.
 */
export function extractEmbedUrls(detail: EventDetail): string[] {
  // 1. Prefer event-level embed tagged as headliner
  if (detail.event.embed_urls) {
    const headliner = detail.event.embed_urls.find(
      (e) => e.url && e.context === "headliner" && isEmbeddable(e.url),
    );
    if (headliner) return [headliner.url];
  }

  // 2. Fall back to first embeddable event-level embed (any context)
  if (detail.event.embed_urls) {
    const first = detail.event.embed_urls.find(
      (e) => e.url && isEmbeddable(e.url),
    );
    if (first) return [first.url];
    // embed_urls is explicitly set (even if empty) — respect it as the
    // event-level embed state and do not fall back to performer data.
    return [];
  }

  // 3. Fall back to first performer with Spotify (all performers checked first)
  const performers = detail.performers ?? [];
  for (const performer of performers) {
    const spotify = performer.spotify;
    if (spotify) {
      if (spotify.url && buildSpotifyEmbedUrl(spotify.url)) return [spotify.url];
      if (spotify.spotify_id) {
        return [`https://open.spotify.com/artist/${spotify.spotify_id}`];
      }
    }
  }

  // 4. Fall back to first performer with embeddable SoundCloud
  for (const performer of performers) {
    const sc = performer.soundcloud;
    if (sc?.url && buildSoundCloudEmbedUrl(sc.url)) return [sc.url];
  }

  return [];
}

/* ---------------------------------------------------------------------------
 * Spotify content probe — detect whether a Spotify artist has playable tracks
 * using the iframe API. No Spotify API key required.
 * ---------------------------------------------------------------------------*/

let iframeApiReady: Promise<SpotifyIFrameAPI> | null = null;

interface SpotifyIFrameAPI {
  createController(
    el: HTMLElement,
    opts: { uri: string; width: number; height: number },
    cb: (ctrl: SpotifyEmbedController) => void,
  ): void;
}

interface SpotifyEmbedController {
  addListener(event: string, cb: (e?: { data: Record<string, unknown> }) => void): void;
  togglePlay(): void;
  destroy(): void;
}

function ensureSpotifyIframeApi(): Promise<SpotifyIFrameAPI> {
  if (iframeApiReady) return iframeApiReady;
  iframeApiReady = new Promise<SpotifyIFrameAPI>((resolve, reject) => {
    (window as unknown as Record<string, unknown>).onSpotifyIframeApiReady = resolve;
    const script = document.createElement("script");
    script.src = "https://open.spotify.com/embed/iframe-api/v1";
    script.onerror = () => reject(new Error("Failed to load Spotify iframe API"));
    document.head.appendChild(script);
    setTimeout(() => reject(new Error("Spotify iframe API load timeout")), 5000);
  });
  return iframeApiReady;
}

const probeCache = new Map<string, boolean>();

/**
 * Probe whether a Spotify artist URI has playable tracks.
 * Creates a hidden embed, calls togglePlay(), and checks for a playback_update event.
 * Returns true if tracks exist, false otherwise. Results are cached per URI.
 */
export async function probeSpotifyContent(spotifyUri: string): Promise<boolean> {
  const cached = probeCache.get(spotifyUri);
  if (cached !== undefined) return cached;

  try {
    const api = await ensureSpotifyIframeApi();
    const result = await new Promise<boolean>((resolve) => {
      const el = document.createElement("div");
      el.style.cssText = "position:absolute;width:0;height:0;overflow:hidden;pointer-events:none";
      document.body.appendChild(el);

      let done = false;
      const finish = (val: boolean) => {
        if (done) return;
        done = true;
        try { ctrl.destroy(); } catch { /* ignore */ }
        el.remove();
        resolve(val);
      };

      let ctrl: SpotifyEmbedController;
      api.createController(el, { uri: spotifyUri, width: 1, height: 1 }, (c) => {
        ctrl = c;
        ctrl.addListener("ready", () => ctrl.togglePlay());
        ctrl.addListener("playback_update", () => finish(true));
        setTimeout(() => finish(false), 500);
      });
    });

    probeCache.set(spotifyUri, result);
    return result;
  } catch {
    return true; // if probe fails, don't hide the embed
  }
}

type EmbedEntry = { url: string; platform: string; context?: string };

/**
 * Build the embed_urls payload for a save, merging user-visible draft entries
 * with hidden event.embed_urls entries the user doesn't manage directly.
 *
 * When the visible list is empty the user explicitly deleted all displayed
 * embeds — honour that by returning an empty array rather than silently
 * re-adding hidden per-performer entries that would surface on reload.
 */
export function mergeEmbedsForSave(
  visible: EmbedEntry[],
  eventEmbeds: EmbedEntry[],
  displayedUrls: string[],
): EmbedEntry[] {
  if (!visible.length) return [];
  if (!eventEmbeds.length) return visible;
  const displayedSet = new Set(displayedUrls);
  const hidden = eventEmbeds.filter((e) => !displayedSet.has(e.url));
  return [...visible, ...hidden];
}
