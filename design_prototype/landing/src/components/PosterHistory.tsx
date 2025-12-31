import { createEffect, createSignal, For, onCleanup, Show } from 'solid-js';
import { handleImageError } from '../utils/imageFallback';

interface HistoricPoster {
  designer: string;
  title: string;
  year: string;
  description: string;
  imageUrl: string;
  sourceUrl: string;
}

const ROTATE_INTERVAL_MS = 6000;
const FADE_DURATION_MS = 450;

const historicPosters: HistoricPoster[] = [
  {
    designer: 'Josef Müller-Brockmann',
    title: 'Musica Viva',
    year: '1959',
    description:
      'Swiss International Style pioneer. His Tonhalle concert posters refined the grid system and a rational, typographic voice that still defines modern design.',
    imageUrl:
      'https://upload.wikimedia.org/wikipedia/commons/1/10/Musica_Viva._M%C3%BCller-Brockmann.jpg',
    sourceUrl:
      'https://commons.wikimedia.org/wiki/File:Musica_Viva._M%C3%BCller-Brockmann.jpg',
  },
  {
    designer: 'Paula Scher',
    title: 'The Public Theater (identity)',
    year: '1994',
    description:
      'A typographic street-level reboot for New York’s Public Theater. Scher’s aggressive scale, condensed type, and urban energy reshaped 90s poster language.',
    imageUrl:
      'https://upload.wikimedia.org/wikipedia/commons/thumb/3/3d/The_Public_Theater_logo.svg/800px-The_Public_Theater_logo.svg.png',
    sourceUrl: 'https://commons.wikimedia.org/wiki/File:The_Public_Theater_logo.svg',
  },
  {
    designer: 'Saul Bass',
    title: 'Anatomy of a Murder',
    year: '1959',
    description:
      'Bass turned film promotion into graphic reduction: a cut-paper body, blunt geometry, and spare type. A blueprint for modern motion-picture identity.',
    imageUrl: 'https://upload.wikimedia.org/wikipedia/commons/2/2f/AnatomyMurder2.jpg',
    sourceUrl: 'https://commons.wikimedia.org/wiki/File:AnatomyMurder2.jpg',
  },
  {
    designer: 'Reid Miles',
    title: 'Horace Silver and the Jazz Messengers',
    year: '1956',
    description:
      'As Blue Note’s visual architect, Miles fused crisp photography with daring typography. His covers brought Bauhaus restraint to jazz’s kinetic modernism.',
    imageUrl:
      'https://upload.wikimedia.org/wikipedia/commons/c/c0/Horace_Silver_and_the_Jazz_Messengers.jpg',
    sourceUrl:
      'https://commons.wikimedia.org/wiki/File:Horace_Silver_and_the_Jazz_Messengers.jpg',
  },
  {
    designer: 'Wes Wilson',
    title: 'Jefferson Airplane — Fillmore Auditorium',
    year: '1966',
    description:
      'A psychedelic signal flare: warped letterforms and vibrating color. Wilson’s Fillmore posters defined the counterculture’s visual rhythm and readability tests.',
    imageUrl:
      'https://upload.wikimedia.org/wikipedia/commons/0/01/Jefferson_airplane_fillmore_poster_1966.jpg',
    sourceUrl:
      'https://commons.wikimedia.org/wiki/File:Jefferson_airplane_fillmore_poster_1966.jpg',
  },
];

export default function PosterHistory() {
  const [currentIndex, setCurrentIndex] = createSignal(0);
  const [nextIndex, setNextIndex] = createSignal<number | null>(null);
  const [isTransitioning, setIsTransitioning] = createSignal(false);
  const [isPaused, setIsPaused] = createSignal(false);

  createEffect(() => {
    let timeoutId: number | undefined;

    const intervalId = window.setInterval(() => {
      if (isPaused() || isTransitioning()) return;

      const upcomingIndex = (currentIndex() + 1) % historicPosters.length;
      setNextIndex(upcomingIndex);
      setIsTransitioning(true);

      timeoutId = window.setTimeout(() => {
        setCurrentIndex(upcomingIndex);
        setNextIndex(null);
        setIsTransitioning(false);
      }, FADE_DURATION_MS);
    }, ROTATE_INTERVAL_MS);

    onCleanup(() => {
      window.clearInterval(intervalId);
      if (timeoutId !== undefined) window.clearTimeout(timeoutId);
    });
  });

  const isVisibleIndex = (index: number) => index === currentIndex() || index === nextIndex();

  return (
    <aside class="w-full max-w-[520px]">
      <div
        class="bg-bg-card/60 border-2 border-border overflow-hidden shadow-[4px_4px_0_0_#000]"
        onMouseEnter={() => setIsPaused(true)}
        onMouseLeave={() => setIsPaused(false)}
      >
        <div class="flex items-center justify-between px-4 py-3 border-b border-border bg-bg-subtle/60">
          <div class="flex items-center gap-2 text-xs font-mono text-text-muted">
            <span class="inline-block w-2 h-2 rounded-full bg-accent" />
            <span>HISTORIC_POSTERS</span>
            <span class="opacity-60">ROTATING_ARCHIVE</span>
          </div>
          <div class="text-xs font-mono text-text-muted">
            <span class="text-accent">{String(currentIndex() + 1).padStart(2, '0')}</span>
            <span class="opacity-60">/</span>
            <span>{String(historicPosters.length).padStart(2, '0')}</span>
          </div>
        </div>

        <div class="relative aspect-[3/4] bg-bg overflow-hidden">
          <For each={historicPosters}>
            {(poster, i) => (
              <Show when={isVisibleIndex(i())}>
                <a
                  href={poster.sourceUrl}
                  target="_blank"
                  rel="noreferrer"
                  class="absolute inset-0 block"
                  aria-label={`Open source: ${poster.designer} — ${poster.title}`}
                  classList={{ 'pointer-events-none': i() === currentIndex() && isTransitioning() }}
                >
                  <img
                    src={poster.imageUrl}
                    alt={`${poster.designer} — ${poster.title} (${poster.year})`}
                    loading="lazy"
                    class="w-full h-full object-cover transition-opacity"
                    style={{ 'transition-duration': `${FADE_DURATION_MS}ms` }}
                    classList={{
                      'opacity-100':
                        i() === currentIndex() ? !isTransitioning() : isTransitioning() && i() === nextIndex(),
                      'opacity-0':
                        i() === currentIndex() ? isTransitioning() : !isTransitioning() && i() === nextIndex(),
                    }}
                    onError={handleImageError}
                  />

                  <div class="absolute inset-0 bg-gradient-to-t from-bg-card/90 via-bg-card/30 to-bg-card/20" />

                  <div class="absolute bottom-0 left-0 right-0 p-4">
                    <div class="flex items-start justify-between gap-3">
                      <div>
                        <div class="text-xs font-mono text-text-muted mb-1">
                          <span class="text-accent">{poster.year}</span>
                          <span class="opacity-60"> · </span>
                          <span>{poster.designer}</span>
                        </div>
                        <h3 class="text-lg sm:text-xl font-bold text-text-light leading-snug">
                          {poster.title}
                        </h3>
                      </div>

                      <div class="shrink-0">
                        <span class="inline-flex items-center gap-2 px-2.5 py-1 border border-border bg-bg/60 text-xs font-mono text-text-muted">
                          <span
                            class="inline-block w-1.5 h-1.5 rounded-full bg-accent"
                            classList={{ 'animate-pulse': !isPaused() }}
                          />
                          {isPaused() ? 'PAUSED' : 'LIVE'}
                        </span>
                      </div>
                    </div>

                    <p class="mt-3 text-sm text-white/85 leading-relaxed">{poster.description}</p>

                    <div class="mt-4 flex items-center justify-between gap-3">
                      <div class="text-xs font-mono text-text-muted">
                        <span class="opacity-60">source:</span> <span class="hover:text-accent">external</span>
                      </div>
                      <div class="text-xs font-mono text-accent hover:text-accent-hover transition-colors">
                        View →
                      </div>
                    </div>
                  </div>

                  <div class="absolute top-4 left-4 right-4">
                    <div class="border border-accent/40 bg-bg/40 backdrop-blur-sm px-3 py-2">
                      <div class="flex items-center justify-between text-[11px] font-mono text-text-muted">
                        <span class="uppercase tracking-wide">Archive Note</span>
                        <span class="opacity-60">{ROTATE_INTERVAL_MS / 1000}s</span>
                      </div>
                    </div>
                  </div>
                </a>
              </Show>
            )}
          </For>
        </div>

        <div class="px-4 py-3 border-t border-border bg-bg-subtle/40">
          <div class="flex items-center justify-between gap-3">
            <div class="text-xs font-mono text-text-muted">
              <span class="opacity-60">tip:</span> hover to pause
            </div>
            <div class="flex items-center gap-1.5">
              <For each={historicPosters}>
                {(_, i) => (
                  <span
                    class="w-2 h-2 rounded-full border border-border"
                    classList={{ 'bg-accent border-accent': i() === currentIndex() }}
                  />
                )}
              </For>
            </div>
          </div>
        </div>
      </div>
    </aside>
  );
}
