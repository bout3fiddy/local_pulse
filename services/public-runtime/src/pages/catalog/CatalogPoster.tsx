import { Show, createEffect, createSignal, on } from 'solid-js';

interface CatalogPosterProps {
  src: string | null | undefined;
  class: string;
  onSize?: (width: number, height: number) => void;
}

/**
 * Poster image for catalog rows. Decorative, because the event title always sits
 * beside it. A missing or failed image leaves a plain block, not a broken icon.
 */
export default function CatalogPoster(props: CatalogPosterProps) {
  const [failed, setFailed] = createSignal(false);
  createEffect(on(() => props.src, () => setFailed(false), { defer: true }));

  return (
    <Show
      when={!failed() && props.src}
      fallback={<div class="catalog-poster-placeholder" />}
    >
      {(src) => (
        <img
          src={src()}
          alt=""
          class={props.class}
          loading="lazy"
          onError={() => setFailed(true)}
          onLoad={(e) =>
            props.onSize?.(e.currentTarget.naturalWidth, e.currentTarget.naturalHeight)
          }
        />
      )}
    </Show>
  );
}
