import { createEffect, createSignal, onCleanup } from 'solid-js';

/**
 * Manages lightbox state: open/close with animated dismissal and Escape key.
 */
export function useLightbox() {
  const [lightboxSrc, setLightboxSrc] = createSignal<string | null>(null);
  const [lightboxClosing, setLightboxClosing] = createSignal(false);

  const openLightbox = (src: string) => setLightboxSrc(src);

  const closeLightbox = () => {
    setLightboxClosing(true);
    setTimeout(() => {
      setLightboxClosing(false);
      setLightboxSrc(null);
    }, 250);
  };

  createEffect(() => {
    if (!lightboxSrc()) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeLightbox();
    };
    document.addEventListener('keydown', onKey);
    onCleanup(() => document.removeEventListener('keydown', onKey));
  });

  return { lightboxSrc, lightboxClosing, openLightbox, closeLightbox };
}
