import { Show } from 'solid-js';
import type { UploadMediaType } from '@/components/UploadModal/types';

/**
 * `closing` drives a staged exit transition — CSS animates the
 * `*--closing` modifier before the caller unmounts the component.
 */
interface MediaLightboxProps {
  /** Resolved media URL; when `null`, the lightbox does not mount. */
  src: string | null;
  /** `'video'` renders a native video element with autoplay + controls. */
  mediaType?: UploadMediaType;
  /** When true, CSS applies the `*-closing` modifier for the exit animation. */
  closing?: boolean;
  /** Invoked when the user clicks the backdrop. */
  onClose: () => void;
  /** Fallback alt text for the image branch. */
  alt?: string;
}

export default function MediaLightbox(props: MediaLightboxProps) {
  const rootClass = () =>
    `image-lightbox${props.closing ? ' image-lightbox--closing' : ''}`;
  const mediaClass = () =>
    `image-lightbox-img${props.closing ? ' image-lightbox-img--closing' : ''}`;

  return (
    <Show when={props.src}>
      {(src) => (
        <div class={rootClass()} onClick={props.onClose}>
          <Show
            when={props.mediaType === 'video'}
            fallback={
              <img src={src()} alt={props.alt ?? ''} class={mediaClass()} />
            }
          >
            <video
              src={src()}
              class={mediaClass()}
              controls
              autoplay
              playsinline
              // Stop the backdrop-click handler so users can scrub the video
              // without dismissing the overlay.
              onClick={(e) => e.stopPropagation()}
            />
          </Show>
        </div>
      )}
    </Show>
  );
}
