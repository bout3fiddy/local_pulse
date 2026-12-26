import { Show, createMemo } from 'solid-js';
import type { PosterMedia } from '@localpulse/api-contracts';
import type { PosterImageSources } from '@/utils/imageSources';

interface PosterMediaSlideProps {
  readonly item: PosterMedia;
  readonly index: number;
  readonly fallbackUrl: string;
  readonly title: string;
  readonly eagerFirstMedia: boolean;
  readonly isCardSurface: boolean;
  readonly shouldRenderVideo: boolean;
  readonly buildSources: (sourceUrl: string, isPrimary: boolean, itemId: string) => PosterImageSources;
  readonly onFallbackError: (itemId: string) => void;
  readonly onImageClick?: (src: string) => void;
}

const loadingAttrs = (eager: boolean) =>
  ({
    loading: eager ? 'eager' : 'lazy',
    decoding: eager ? 'sync' : 'async',
    fetchpriority: eager ? 'high' : undefined,
  }) as const;

/**
 * One tile inside the horizontally-scrolling gallery track. Renders
 * either a still <img> or an upgraded <video>. Videos always have a
 * poster preview visible until the prefetch logic decides to upgrade.
 */
function PosterMediaSlide(props: PosterMediaSlideProps) {
  const eager = () => props.eagerFirstMedia && props.index === 0;

  const attrs = createMemo(() => loadingAttrs(eager()));

  if (props.item.media_type === 'video') {
    const previewUrl = () => props.item.preview_url ?? props.fallbackUrl;
    const videoUrl = () => props.item.media_url ?? '';
    const previewSources = createMemo(() =>
      props.buildSources(previewUrl(), props.item.is_primary, props.item.id),
    );
    return (
      <div class="poster-media-item ink-box">
        <Show
          when={props.shouldRenderVideo && videoUrl()}
          fallback={
            <img
              src={previewSources().src}
              srcSet={previewSources().srcSet}
              sizes={previewSources().sizes}
              alt={`${props.title} video preview`}
              class="poster-media-item-image"
              loading={attrs().loading}
              decoding={attrs().decoding}
              fetchpriority={attrs().fetchpriority}
              onError={() => props.onFallbackError(props.item.id)}
            />
          }
        >
          <video
            src={videoUrl()}
            poster={previewUrl()}
            class="poster-media-item-video"
            autoplay
            loop
            muted
            controls={!props.isCardSurface}
            preload="metadata"
            playsinline
          />
        </Show>
      </div>
    );
  }

  const sourceUrl = () => props.item.media_url ?? props.fallbackUrl;
  const sources = createMemo(() =>
    props.buildSources(sourceUrl(), props.item.is_primary, props.item.id),
  );
  return (
    <div class="poster-media-item ink-box">
      <img
        src={sources().src}
        srcSet={sources().srcSet}
        sizes={sources().sizes}
        alt={props.title}
        class="poster-media-item-image"
        style={props.onImageClick ? { cursor: 'zoom-in' } : undefined}
        loading={attrs().loading}
        decoding={attrs().decoding}
        fetchpriority={attrs().fetchpriority}
        onClick={() => props.onImageClick?.(sourceUrl())}
        onError={() => props.onFallbackError(props.item.id)}
      />
    </div>
  );
}

export default PosterMediaSlide;
