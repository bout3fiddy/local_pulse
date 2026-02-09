import type { EventSummary } from '@/types/event';
import { fetchEventDetailCached, prefetchEventDetail } from '@/lib/cache/eventDetails';
import { getNavigatorConnection, shouldPrefetch, type PrefetchConnectionInfo } from './network';
import { buildSpotifyEmbedUrl } from '@/lib/pulse-script/embeds';
import {
  DEFAULT_SPOTIFY_IFRAME_ALLOW,
  DEFAULT_SPOTIFY_IFRAME_TITLE,
  prewarmSpotifyEmbedIframe,
} from '@/lib/spotify/embedPrewarm';

interface EventHoverPrefetcherOptions {
  loadExpansionChunk: () => Promise<unknown>;
  isBrowser?: boolean;
  prefetchDetail?: (posterId: string) => Promise<void>;
  getConnection?: () => PrefetchConnectionInfo | null;
  shouldPrefetch?: (connection: PrefetchConnectionInfo | null) => boolean;
  enableSpotifyPrewarm?: boolean;
}

function shouldPrewarmSpotify(connection: PrefetchConnectionInfo | null): boolean {
  if (!shouldPrefetch(connection)) return false;
  // Spotify iframes are extremely heavy; only do this on clearly good connections.
  if (!connection?.effectiveType) return true;
  return connection.effectiveType === '4g';
}

function prewarmFirstSpotifyEmbed(compiledPulseScript: string | null): void {
  if (!compiledPulseScript) return;
  // buildSpotifyEmbedUrl expects a Spotify URL. compiledPulseScript is markdown; pull the first URL-like match.
  const match = compiledPulseScript.match(
    /(?:https?:\/\/)?(?:open\.)?spotify\.com\/(?:embed\/)?(?:artist|track|album|playlist)\/[a-zA-Z0-9]+/
  );
  const embedUrl = match ? buildSpotifyEmbedUrl(match[0]) : null;
  if (!embedUrl) return;

  prewarmSpotifyEmbedIframe(embedUrl, {
    allow: DEFAULT_SPOTIFY_IFRAME_ALLOW,
    title: DEFAULT_SPOTIFY_IFRAME_TITLE,
  });
}

export function createEventHoverPrefetcher(
  options: EventHoverPrefetcherOptions
): (event: EventSummary) => void {
  const prefetchedIds = new Set<string>();
  const spotifyPrewarmIds = new Set<string>();
  const MAX_SPOTIFY_PREWARMED = 3;
  let expansionChunkPrefetched = false;
  const isBrowser = options.isBrowser ?? typeof window !== 'undefined';
  const prefetchDetail = options.prefetchDetail ?? prefetchEventDetail;
  const getConnection = options.getConnection ?? getNavigatorConnection;
  const shouldPrefetchFn = options.shouldPrefetch ?? shouldPrefetch;

  return (event: EventSummary) => {
    if (!isBrowser) {
      return;
    }

    const connection = getConnection();
    if (!shouldPrefetchFn(connection)) {
      return;
    }

    if (!expansionChunkPrefetched) {
      expansionChunkPrefetched = true;
      void options.loadExpansionChunk().catch(() => {
        // Prefetch failures are non-critical and should not block user interactions.
      });
    }

    if (options.enableSpotifyPrewarm ?? true) {
      if (
        shouldPrewarmSpotify(connection) &&
        !spotifyPrewarmIds.has(event.poster_id) &&
        spotifyPrewarmIds.size < MAX_SPOTIFY_PREWARMED
      ) {
        spotifyPrewarmIds.add(event.poster_id);
        void fetchEventDetailCached(event.poster_id).then((detail) => {
          prewarmFirstSpotifyEmbed(detail?.poster?.compiled_pulse_script ?? null);
        });
      }
    }

    if (prefetchedIds.has(event.poster_id)) {
      return;
    }

    prefetchedIds.add(event.poster_id);
    void prefetchDetail(event.poster_id);
  };
}
