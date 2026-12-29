import { createEffect, on, onCleanup, onMount } from 'solid-js';
import { theme } from '@/lib/theme';
import { mountUtrechtCanvas } from './utrechtCanvas';

interface UtrechtHeroProps {
  /** True once the drawn title has scrolled away, or when there is no drawing to wait for. */
  onTitlePassed: (passed: boolean) => void;
}

/** Wordless canal cartoon that writes the name as you scroll, then runs dry into the catalog. */
export default function UtrechtHero(props: UtrechtHeroProps) {
  let runway!: HTMLDivElement;
  let viewport!: HTMLDivElement;
  let sheet!: HTMLDivElement;
  let canvas!: HTMLCanvasElement;

  onMount(() => {
    const drawing = mountUtrechtCanvas({
      runway,
      viewport,
      sheet,
      canvas,
      theme: theme(),
      onTitlePassed: (passed) => props.onTitlePassed(passed),
    });
    if (!drawing) {
      props.onTitlePassed(true);
      return;
    }
    createEffect(on(theme, drawing.setTheme));
    onCleanup(drawing.dispose);
  });

  return (
    <section class="utrecht-hero" aria-label="Welcome to Local Pulse">
      <div class="utrecht-hero-runway" ref={runway}>
        <div class="utrecht-hero-viewport" ref={viewport}>
          <p class="sr-only">
            Local Pulse. Discover your city's pulse. Sub-cultural events, workshops, communities and more.
          </p>
          <div class="utrecht-hero-sheet" ref={sheet}>
            <canvas
              class="utrecht-hero-canvas"
              ref={canvas}
              role="img"
              aria-label="Hand-drawn cartoon of a canal at dusk: a cyclist with a dog in the basket crosses a small bridge, a bass player wobbles down the steps to a glowing cellar door, a couple floats with joy, a dog runs happily to greet its owners who both stop to pet it before walking on together, and somebody in a yellow raincoat trudges along under a private raincloud, until they hurl their umbrella at it, take off the coat and pet the cat on the railing. On the water, a kayak tows three ducklings past a swan and two friends in a rowing boat."
            />
          </div>
        </div>
      </div>
      <div class="utrecht-hero-shore" aria-hidden="true" />
    </section>
  );
}
