import { Show } from "solid-js";

import {
  SPOTIFY_URL_RE,
  SOUNDCLOUD_URL_RE,
  YOUTUBE_URL_RE,
  buildSpotifyEmbedUrl,
  buildSoundCloudEmbedUrl,
  buildYouTubeEmbedUrl,
} from "@/pages/eventPageEmbeds";

/** Lightweight embed iframe for Spotify / SoundCloud / YouTube URLs. */
export default function EmbedIframe(props: { url: string }) {
  const embed = () => {
    if (SPOTIFY_URL_RE.test(props.url)) {
      const src = buildSpotifyEmbedUrl(props.url);
      return src ? { src, height: "352" } : null;
    }
    if (SOUNDCLOUD_URL_RE.test(props.url)) {
      const src = buildSoundCloudEmbedUrl(props.url);
      return src ? { src, height: "166" } : null;
    }
    if (YOUTUBE_URL_RE.test(props.url)) {
      const src = buildYouTubeEmbedUrl(props.url);
      return src ? { src, height: "315" } : null;
    }
    return null;
  };

  return (
    <Show when={embed()} keyed>
      {(e) => (
        <div class="event-page-embed">
          <iframe
            src={e.src}
            width="100%"
            height={e.height}
            allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
            loading="lazy"
            style="border-radius: 12px; border: 0;"
          />
        </div>
      )}
    </Show>
  );
}
